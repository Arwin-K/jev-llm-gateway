import asyncio
import json
from dataclasses import replace

import httpx
import pytest

from laya_gateway.config import from_env
from laya_gateway.routing import success_router as sr
from laya_gateway.transport import BackendTransport
from laya_gateway.ui.session import ChatSession, parse_sse_line

pytest.importorskip('textual')


def make_artifact(tmp_path):
    manifest = {'artifact_kind': sr.ARTIFACT_KIND, 'format_version': 1, 'run_id': 'fixture', 'max_length': 32,
                'tiers': ['small', 'medium'], 'backend_models': {'small': 'qwen2.5:1.5b', 'medium': 'qwen2.5:7b'},
                'temperatures': {'small': 1.0, 'medium': 1.0},
                'thresholds': {'0.90': {'small': 0.9, 'medium': 0.7}, '0.95': {'small': None, 'medium': 0.92}}}
    (tmp_path / 'model').mkdir(exist_ok=True)
    (tmp_path / 'model' / 'config.json').write_text('{}')
    (tmp_path / 'model' / 'model.safetensors').write_bytes(b'0')
    (tmp_path / 'router.json').write_text(json.dumps(manifest))
    return tmp_path


class QueueScorer:
    """Returns the next queued (small, medium) probabilities for each routed turn."""

    def __init__(self, *values):
        self.values = list(values)

    def score(self, text):
        small, medium = self.values.pop(0)
        return {'small': small, 'medium': medium}


def sse(*chunks):
    lines = [f'data: {json.dumps({"choices": [{"delta": {"content": c}}]})}' for c in chunks]
    return '\n\n'.join(lines + ['data: [DONE]']) + '\n\n'


def make_session(tmp_path, *scores, settings=None, handler=None, budget=None):
    settings = settings or replace(from_env(), router_policy='success-cascade', router_artifact=str(make_artifact(tmp_path)))
    seen = []

    def default(request):
        seen.append(request)
        return httpx.Response(200, text=sse('Hel', 'lo'), headers={'content-type': 'text/event-stream'})
    transport = BackendTransport(5, transport=httpx.MockTransport(handler or default))
    router = sr.build(settings, scorer=QueueScorer(*scores)) if settings.router_policy == 'success-cascade' else None
    return ChatSession(settings, transport=transport, router=router, budget=budget), seen


async def collect(session, text):
    return [event async for event in session.send(text)]


def test_parse_sse_line_handles_deltas_end_and_noise():
    assert parse_sse_line('data: {"choices":[{"delta":{"content":"hi"}}]}') == 'hi'
    assert parse_sse_line('data: [DONE]') == ''
    assert parse_sse_line(': keep-alive') is None
    assert parse_sse_line('data: {"choices":[{"delta":{}}]}') is None
    assert parse_sse_line('data: not json') is None


def test_turn_is_routed_streamed_and_recorded(tmp_path):
    session, seen = make_session(tmp_path, (.2, .8))
    events = asyncio.run(collect(session, 'easy question'))
    kinds = [k for k, _ in events]
    assert kinds == ['route', 'text', 'text', 'done']
    turn = events[0][1]
    assert turn.tier == 'medium' and turn.decision.policy == 'success-cascade'
    assert ''.join(v for k, v in events if k == 'text') == 'Hello'
    body = json.loads(seen[0].content)
    assert body['stream'] is True and body['model'] == 'qwen2.5:7b'
    assert session.messages[-1] == {'role': 'assistant', 'content': 'Hello'}
    assert session.floor == 'medium' and len(session.stats.turns) == 1


def test_conversation_stays_on_escalated_tier_until_clear(tmp_path):
    session, seen = make_session(tmp_path, (.2, .8), (.95, .99), (.95, .99))
    asyncio.run(collect(session, 'first'))
    events = asyncio.run(collect(session, 'make it shorter'))
    turn = events[0][1]
    assert turn.tier == 'medium' and turn.sticky_from == 'small'
    assert 'sticky tier' in session.command('/why')
    # The follow-up carries the whole conversation to the model.
    assert len(json.loads(seen[-1].content)['messages']) == 3
    assert session.command('/clear') == 'new conversation' and session.floor is None
    assert asyncio.run(collect(session, 'new topic'))[0][1].tier == 'small'


def test_commands_pin_tiers_switch_targets_and_explain(tmp_path):
    session, _ = make_session(tmp_path, (.5, .93))
    assert 'frontier is not enabled' in session.command('/model frontier')
    assert session.command('/model small') == 'mode: small'
    turn = asyncio.run(collect(session, 'pinned'))[0][1]
    assert turn.tier == 'small' and turn.decision is None
    assert 'pinned with /model' in session.command('/why')
    assert session.command('/model auto') == 'mode: auto'
    assert session.command('/target 0.95').startswith('target: 0.95 (thresholds medium >= 0.920')
    assert 'usage' in session.command('/target 0.8')
    assert 'unknown command' in session.command('/nope')
    assert '1 turn(s)' in session.command('/stats')


def test_low_confidence_turn_escalates_to_enabled_frontier_with_budget(tmp_path, monkeypatch):
    monkeypatch.setenv('LAYA_GATEWAY_FRONTIER_API_KEY', 'test-key')
    base = replace(from_env(), router_policy='success-cascade', router_artifact=str(make_artifact(tmp_path)))
    settings = replace(base, frontier=replace(base.frontier, model='frontier-model'), frontier_max_requests=2,
                       frontier_max_tokens=100000, frontier_max_usd=1.0, frontier_input_usd_per_million=1.0,
                       frontier_output_usd_per_million=2.0)
    session, seen = make_session(tmp_path, (.1, .2), settings=settings)
    events = asyncio.run(collect(session, 'very hard'))
    assert events[0][1].tier == 'frontier'
    assert seen[0].headers['authorization'] == 'Bearer test-key'
    assert session.budget.requests == 1 and session.floor == 'frontier'


def test_backend_failure_reports_error_and_keeps_history_consistent(tmp_path):
    session, _ = make_session(tmp_path, (.2, .8), handler=lambda request: httpx.Response(500, text='boom'))
    events = asyncio.run(collect(session, 'question'))
    assert [k for k, _ in events] == ['route', 'error']
    assert 'medium (qwen2.5:7b) failed' in events[-1][1]
    assert session.messages == [] and session.stats.turns == []


def test_terminal_app_routes_and_streams_a_turn(tmp_path):
    from textual.widgets import Input, Markdown, Static
    from laya_gateway.ui.app import RouterChat

    async def run():
        session, _ = make_session(tmp_path, (.2, .8))
        app = RouterChat(session)
        async with app.run_test() as pilot:
            await pilot.pause()
            prompt = app.query_one('#prompt', Input)
            prompt.value = 'what is 2+2?'
            await pilot.press('enter')
            await app.workers.wait_for_complete()
            await pilot.pause()
            routes = [str(w.render()) for w in app.query('.route').results(Static)]
            answers = [w for w in app.query('.answer').results(Markdown)]
            prompt.value = '/stats'
            await pilot.press('enter')
            await pilot.pause()
            notes = [str(w.render()) for w in app.query('.note').results(Static)]
            status = str(app.query_one('#status', Static).render())
        return routes, answers, notes, status
    routes, answers, notes, status = asyncio.run(run())
    assert len(routes) == 1 and 'medium' in routes[0] and '0.700' in routes[0]
    assert len(answers) == 1
    assert any('1 turn(s)' in n for n in notes)
    assert 'kept local 1/1' in status and 'success-cascade' in status


def web_client(handler):
    from laya_gateway.web import SearxngClient
    return SearxngClient('http://127.0.0.1:8888', transport=httpx.MockTransport(handler))


async def no_pages(url, timeout=None):
    from laya_gateway.web import WebError
    raise WebError('page reading disabled in this test')


def results(request):
    return httpx.Response(200, json={'results': [{'title': 'News', 'url': 'https://n.example', 'content': 'Fresh fact.'}]})


def test_web_turn_sends_results_but_history_keeps_the_question(tmp_path, monkeypatch):
    session, seen = make_session(tmp_path, (.95, .99))
    session._web_client, session._web_reader = web_client(results), no_pages
    events = asyncio.run(collect(session, 'what is the latest news?'))
    turn = events[0][1]
    # The router picked small; a web answer is lifted to the 7B.
    assert turn.decision.tier == 'small' and turn.tier == 'medium' and turn.web_floor
    sent = json.loads(seen[0].content)['messages']
    assert '[1] News\nhttps://n.example\nFresh fact.' in sent[-1]['content']
    assert session.messages[0] == {'role': 'user', 'content': 'what is the latest news?'}
    assert 'raised to medium' in session.command('/why') and '1 turn(s) used web results' in session.command('/stats')


def test_web_command_modes_and_forced_question(tmp_path, monkeypatch):
    session, seen = make_session(tmp_path, (.2, .8))
    assert session.web_question('/web who won yesterday?') == 'who won yesterday?'
    assert session.web_question('/web off') is None and session.web_question('/model auto') is None
    assert session.command('/web manual') == 'web: manual' and 'web: manual' in session.header()
    calls = []

    def counting(request):
        calls.append(request)
        return results(request)
    session._web_client, session._web_reader = web_client(counting), no_pages
    asyncio.run(collect(session, 'latest news'))           # manual: no automatic search
    assert calls == []
    asyncio.run(collect_forced(session, 'tell me about Laya'))  # explicit request searches
    assert len(calls) == 1
    assert session.command('/web sometimes').startswith('usage')


async def collect_forced(session, text):
    return [event async for event in session.send(text, force_web=True)]


def test_web_failure_shows_a_note_and_still_answers(tmp_path, monkeypatch):
    session, seen = make_session(tmp_path, (.2, .8))
    session._web_client = web_client(lambda r: httpx.Response(403))
    events = asyncio.run(collect(session, 'latest news'))
    assert events[0][0] == 'note' and 'JSON output' in events[0][1]
    assert [k for k, _ in events[1:]] == ['route', 'text', 'text', 'done'] and events[-1][1].web is None


def test_header_and_web_status_name_the_local_searxng(tmp_path):
    session, _ = make_session(tmp_path)
    assert 'web: auto' in session.header()
    assert 'SearXNG at http://127.0.0.1:8888' in session.command('/web')


def test_terminal_app_web_command_shows_badge_and_sources(tmp_path, monkeypatch):
    from textual.widgets import Input, Static
    from laya_gateway.ui.app import RouterChat

    async def run():
        session, seen = make_session(tmp_path, (.2, .8))
        session._web_client, session._web_reader = web_client(results), no_pages
        app = RouterChat(session)
        async with app.run_test() as pilot:
            await pilot.pause()
            prompt = app.query_one('#prompt', Input)
            prompt.value = '/web who maintains Laya?'
            await pilot.press('enter')
            await app.workers.wait_for_complete()
            await pilot.pause()
            users = [str(w.render()) for w in app.query('.user').results(Static)]
            routes = [str(w.render()) for w in app.query('.route').results(Static)]
            sources = [str(w.render()) for w in app.query('.sources').results(Static)]
            status = str(app.query_one('#status', Static).render())
        return users, routes, sources, status, seen
    users, routes, sources, status, seen = asyncio.run(run())
    assert users == ['you › who maintains Laya?']
    assert 'web: 1 result(s)' in routes[0]
    assert sources == ['[1] News — https://n.example']
    assert 'web: auto' in status
    assert 'Question: who maintains Laya?' in json.loads(seen[0].content)['messages'][-1]['content']



def sse_queue(*answers):
    answers = list(answers)
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(200, text=sse(answers.pop(0)), headers={'content-type': 'text/event-stream'})
    return handler, bodies


def test_out_of_date_answer_is_replaced_by_a_searched_one(tmp_path):
    handler, bodies = sse_queue('As of my last update in 2023, the CEO was someone.', 'The CEO is X [1].')
    session, _ = make_session(tmp_path, (.2, .8), (.2, .8), handler=handler)
    session._web_client, session._web_reader = web_client(results), no_pages
    events = asyncio.run(collect(session, 'tell me about the company boss'))
    kinds = [k for k, _ in events]
    assert kinds == ['route', 'text', 'done', 'note', 'route', 'text', 'done']
    assert 'out of date' in events[3][1]
    final = events[-1][1]
    assert final.web.reason == 'stale' and 'Question: tell me about the company boss' in bodies[1]['messages'][-1]['content']
    # Only the searched answer stays in the conversation and the stats.
    assert session.messages == [{'role': 'user', 'content': 'tell me about the company boss'},
                                 {'role': 'assistant', 'content': 'The CEO is X [1].'}]
    assert len(session.stats.turns) == 1 and 'out of date' in session.command('/why')


def test_out_of_date_answer_stays_when_search_is_unavailable_or_not_automatic(tmp_path):
    def refused(request):
        raise httpx.ConnectError('refused')
    handler, bodies = sse_queue('As of my last update in 2023, it was 1.')
    session, _ = make_session(tmp_path, (.2, .8), handler=handler)
    session._web_client, session._web_reader = web_client(refused), no_pages
    events = asyncio.run(collect(session, 'tell me about the boss'))
    assert [k for k, _ in events] == ['route', 'text', 'done', 'note'] and 'make web-up' in events[-1][1]
    assert len(bodies) == 1 and session.messages[-1]['content'].startswith('As of my last update')

    handler, bodies = sse_queue('As of my last update in 2023, it was 1.')
    session, _ = make_session(tmp_path, (.2, .8), handler=handler)
    session.command('/web manual')
    session._web_client = web_client(lambda r: pytest.fail('no search in manual mode'))
    assert [k for k, _ in asyncio.run(collect(session, 'tell me about the boss'))] == ['route', 'text', 'done']


def test_press_on_a_detached_code_block_does_not_close_the_chat(tmp_path):
    """The crash from a real session: Textual 8.2.8 starts a text selection on a code block that was
    just detached (parent None) and raises AttributeError. The chat's screen drops that press."""
    from textual import events
    from textual.geometry import Offset
    from textual.screen import Screen
    from textual.widgets import Label
    from laya_gateway.ui.app import ChatScreen, RouterChat

    async def run():
        session, _ = make_session(tmp_path)
        app = RouterChat(session)
        async with app.run_test() as pilot:
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, ChatScreen)
            detached = Label('code', id='code-content')      # never mounted: parent is None
            screen.get_widget_and_offset_at = lambda x, y: (detached, Offset(0, 0))
            press = events.MouseDown(None, 3, 3, 0, 0, 1, False, False, False, screen_x=3, screen_y=3)
            upstream_crashes = True
            try:
                Screen._forward_event(screen, press)
            except AttributeError:
                pass
            else:
                upstream_crashes = False
            screen._forward_event(press)                    # must not raise
            await pilot.pause()
            return upstream_crashes, app.is_running
    upstream_crashes, running = asyncio.run(run())
    assert running
    if not upstream_crashes:
        pytest.skip('Textual no longer raises here; ChatScreen._forward_event can be removed')


def test_terminal_app_streams_code_answers_intact(tmp_path):
    from textual.widgets import Input, Markdown
    from laya_gateway.ui.app import RouterChat
    answer = 'Here:\n\n```python\ndef reverse(xs):\n    return xs[::-1]\n```\n\nDone.'
    chunks = [answer[i:i + 3] for i in range(0, len(answer), 3)]

    async def run():
        session, _ = make_session(tmp_path, (.2, .8), handler=lambda r: httpx.Response(
            200, text=sse(*chunks), headers={'content-type': 'text/event-stream'}))
        app = RouterChat(session)
        async with app.run_test(size=(100, 40)) as pilot:
            await pilot.pause()
            app.query_one('#prompt', Input).value = 'code please'
            await pilot.press('enter')
            await app.workers.wait_for_complete()
            await pilot.pause()
            widget = app.query('.answer').results(Markdown).__next__()
            return widget.source, len(app.query('#code-content'))
    source, code_blocks = asyncio.run(run())
    assert source == answer and code_blocks == 1


def test_terminal_app_shows_a_replaced_answer_and_the_searched_one_separately(tmp_path):
    from textual.widgets import Input, Markdown, Static
    from laya_gateway.ui.app import RouterChat
    handler, _ = sse_queue('As of my last update in 2023, it was someone.', 'It is X [1].')

    async def run():
        session, _ = make_session(tmp_path, (.2, .8), (.2, .8), handler=handler)
        session._web_client, session._web_reader = web_client(results), no_pages
        app = RouterChat(session)
        async with app.run_test(size=(100, 40)) as pilot:
            await pilot.pause()
            app.query_one('#prompt', Input).value = 'tell me about the boss'
            await pilot.press('enter')
            await app.workers.wait_for_complete()
            await pilot.pause()
            answers = [w.source for w in app.query('.answer').results(Markdown)]
            notes = [str(w.render()) for w in app.query('.note').results(Static)]
            sources = [str(w.render()) for w in app.query('.sources').results(Static)]
        return answers, notes, sources
    answers, notes, sources = asyncio.run(run())
    assert answers == ['As of my last update in 2023, it was someone.', 'It is X [1].']
    assert any('out of date' in n for n in notes) and sources == ['[1] News — https://n.example']
