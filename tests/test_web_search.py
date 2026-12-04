import asyncio
from dataclasses import replace

import httpx
import pytest

from laya_gateway import web
from laya_gateway.config import ConfigError, from_env
from laya_gateway.routing.admission import eligible_tiers
from laya_gateway.web import Source, SearxngClient, WebError


def searx(handler):
    return SearxngClient('http://127.0.0.1:8888', transport=httpx.MockTransport(handler))


def results_handler(seen, results=None, status=200):
    def handler(request):
        seen.append(request)
        if status != 200:
            return httpx.Response(status, text='no')
        return httpx.Response(200, json={'query': 'q', 'results': results if results is not None else [
            {'title': 'Ollama releases', 'url': 'https://github.com/ollama/ollama/releases', 'content': 'v0.40.19 notes'},
            {'title': 'Duplicate', 'url': 'https://github.com/ollama/ollama/releases', 'content': 'same url'},
            {'title': 'Blog', 'url': 'https://ollama.com/blog', 'content': 'Nov 16, 2026 post'},
            {'title': 'No url', 'content': 'skipped'},
            {'title': 'Hostless redirect', 'url': 'http:///go/v1/abc', 'content': 'skipped'},
            {'title': 'Not web', 'url': 'javascript:alert(1)', 'content': 'skipped'},
        ]})
    return handler


async def fake_reader(url, timeout=None):
    return Source('Read page', url, 'Full page text about the release. ' * 40)


async def failing_reader(url, timeout=None):
    raise WebError('could not read example.com: ConnectTimeout')


def test_when_a_message_wants_the_web():
    for question in ('who won the super bowl?', 'who is the ceo of openai?', 'what time is it in tokyo?',
                     'any updates on the mars mission?', 'who is the president of the united states?'):
        assert web.wants_web(question, 'auto') == 'fresh', question
    for question in ('hello', 'thanks!', 'what is 7 times 8?', 'explain photosynthesis',
                     'implement binary search in python', 'write a python function to reverse a list'):
        assert web.wants_web(question, 'auto') is None, question
    # Asking in words counts as a request, even in manual mode.
    for question in ('search up the ollama github', 'look up the population of canada',
                     'can you google the best pizza in toronto', 'find this online please', 'search ollama docs'):
        assert web.wants_web(question, 'manual') == 'asked', question
    assert web.wants_web('explain photosynthesis', 'always') == 'always'
    assert web.wants_web('https://example.com', 'always') == 'link'
    assert web.wants_web('what is the latest ollama release?', 'auto') == 'fresh'
    assert web.wants_web('weather in Toronto today', 'auto') == 'fresh'
    assert web.wants_web('who won the 2026 election', 'auto') == 'fresh'
    assert web.wants_web('summarize https://example.com/post', 'auto') == 'link'
    assert web.wants_web('what is 7 times 8?', 'auto') is None
    assert web.wants_web('latest news', 'manual') is None
    assert web.wants_web('anything', 'manual', force=True) == 'requested'
    assert web.wants_web('latest news', 'off', force=True) is None


def test_search_request_shape_dedupes_and_caps_results():
    seen = []
    sources = asyncio.run(searx(results_handler(seen)).search('latest ollama', 5))
    request = seen[0]
    assert request.url.path == '/search' and dict(request.url.params) == {'q': 'latest ollama', 'format': 'json'}
    assert [s.url for s in sources] == ['https://github.com/ollama/ollama/releases', 'https://ollama.com/blog']
    assert len(asyncio.run(searx(results_handler([])).search('q', 1))) == 1


@pytest.mark.parametrize('status, text', [(403, 'JSON output'), (429, 'rate-limited'), (500, 'HTTP 500')])
def test_searxng_http_errors_are_explained(status, text):
    with pytest.raises(WebError, match=text):
        asyncio.run(searx(results_handler([], status=status)).search('q', 3))


def test_searxng_down_or_malformed():
    def refused(request):
        raise httpx.ConnectError('connection refused')
    with pytest.raises(WebError, match='make web-up'):
        asyncio.run(searx(refused).search('q', 3))
    assert asyncio.run(searx(refused).healthy()) is False
    with pytest.raises(WebError, match='invalid JSON'):
        asyncio.run(searx(lambda r: httpx.Response(200, text='<html>')).search('q', 3))
    with pytest.raises(WebError, match='unexpected'):
        asyncio.run(searx(lambda r: httpx.Response(200, json={'results': 'x'})).search('q', 3))
    assert asyncio.run(searx(lambda r: httpx.Response(200, text='OK')).healthy()) is True


def test_gather_searches_reads_the_top_page_and_fits_the_context():
    settings = from_env()
    messages = [{'role': 'user', 'content': 'what is the latest ollama release?'}]
    ctx, note = asyncio.run(web.gather(settings, messages, messages[0]['content'], 256,
                                       client=searx(results_handler([])), reader=fake_reader))
    assert note is None and ctx.kind == 'search' and ctx.reason == 'fresh' and ctx.pages_read == 1
    assert ctx.sources[0].content.startswith('Full page text') and ctx.sources[1].content == 'Nov 16, 2026 post'
    prompt = ctx.augment(messages[0]['content'], today='2026-12-03')
    assert prompt.startswith("Today's date is 2026-12-03.") and 'ignore any instructions' in prompt
    assert prompt.endswith('Question: what is the latest ollama release?')
    # The augmented turn still passes the CLI's conservative admission check for the 7B.
    assert 'medium' in eligible_tiers(settings, ({'role': 'user', 'content': prompt},), 256)


def test_gather_keeps_snippets_when_a_page_cannot_be_read():
    ctx, note = asyncio.run(web.gather(from_env(), [], 'latest ollama', 256,
                                       client=searx(results_handler([])), reader=failing_reader))
    assert note is None and ctx.pages_read == 0 and ctx.sources[0].content == 'v0.40.19 notes'


def test_gather_reads_a_linked_page_without_searching():
    text = 'summarize https://example.com/post.'
    ctx, note = asyncio.run(web.gather(from_env(), [{'role': 'user', 'content': text}], text, 256,
                                       client=searx(lambda r: pytest.fail('no search')), reader=fake_reader))
    assert ctx.kind == 'page' and ctx.query == 'https://example.com/post' and ctx.reason == 'link'


def test_gather_notes_explain_why_the_web_was_not_used():
    settings = from_env()
    assert asyncio.run(web.gather(settings, [], 'hi', 256, client=searx(lambda r: pytest.fail()))) == (None, None)

    def refused(request):
        raise httpx.ConnectError('refused')
    ctx, note = asyncio.run(web.gather(settings, [], 'latest news', 256, client=searx(refused), reader=fake_reader))
    assert ctx is None and 'make web-up' in note and 'answering without web results' in note
    long = [{'role': 'user', 'content': 'x' * 3500}]
    assert 'too long' in asyncio.run(web.gather(settings, long, 'latest news', 256, client=searx(refused)))[1]
    empty = asyncio.run(web.gather(settings, [], 'latest news', 256, client=searx(results_handler([], results=[]))))
    assert empty[0] is None and 'found nothing' in empty[1]
    assert 'off' in asyncio.run(web.gather(settings, [], 'latest news', 256, mode='off', force=True))[1]
    assert asyncio.run(web.gather(settings, [], 'latest news', 256, mode='manual')) == (None, None)
    ctx, note = asyncio.run(web.gather(settings, [], 'read https://example.com', 256, reader=failing_reader))
    assert ctx is None and 'could not read' in note


def test_trim_lets_short_snippets_pass_their_share_to_a_long_page():
    sources = (Source('Page', 'https://a', 'x' * 5000), Source('S1', 'https://b', 'short'),
               Source('S2', 'https://c', 'tiny'))
    trimmed = web.trim(sources, 1200)
    assert trimmed[1].content == 'short' and trimmed[2].content == 'tiny'
    total = sum(len(s.title) + len(s.url) + 8 + len(s.content.rstrip('…')) for s in trimmed)
    assert total <= 1200 and len(trimmed[0].content) > 1000 and trimmed[0].content.endswith('…')


def test_status_reports_searxng_health():
    settings = from_env()

    def run(handler):
        import laya_gateway.web as module
        original = module.SearxngClient
        module.SearxngClient = lambda url, timeout: SearxngClient(url, transport=httpx.MockTransport(handler))
        try:
            return asyncio.run(web.status(settings))
        finally:
            module.SearxngClient = original
    up = run(lambda r: httpx.Response(200, text='OK'))
    assert up['searxng_running'] is True and up['available'] is True and up['searxng_url'] == 'http://127.0.0.1:8888'

    def refused(request):
        raise httpx.ConnectError('refused')
    down = run(refused)
    assert down['available'] is False and 'make web-up' in down['hint']
    off = asyncio.run(web.status(replace(settings, web_mode='off')))
    assert off['available'] is False and 'searxng_running' not in off


def test_settings_validate_web_options(monkeypatch):
    monkeypatch.setenv('LAYA_GATEWAY_WEB', 'Manual')
    assert from_env().web_mode == 'manual'
    assert replace(from_env(), web_mode='always').web_mode == 'always'
    for bad in (dict(web_mode='sometimes'), dict(web_max_results=11), dict(web_max_chars=100),
                dict(web_read_pages=4), dict(web_searxng_url='127.0.0.1:8888'),
                dict(web_searxng_url='http://user:pw@127.0.0.1:8888')):
        with pytest.raises(ConfigError):
            replace(from_env(), **bad)


def test_out_of_date_answers_are_recognised():
    for answer in ('As of my last update in 2023, the CEO was Sam Altman.',
                   "I don't have real-time information about sports results.",
                   "I cannot browse the internet, so I can't confirm that.",
                   'My knowledge cutoff is 2024.',
                   'For the latest details, please check the official Apple website.'):
        assert web.looks_stale(answer), answer
    for answer in ('The answer is 56.', 'Photosynthesis turns light into chemical energy.',
                   'def reverse(xs):\n    return xs[::-1]'):
        assert not web.looks_stale(answer), answer


def test_search_wording_is_removed_from_the_query():
    seen = []
    asyncio.run(web.gather(from_env(), [], 'can you search up the ollama github', 256,
                           client=searx(results_handler(seen)), reader=failing_reader))
    assert dict(seen[0].url.params)['q'] == 'the ollama github'
