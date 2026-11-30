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
