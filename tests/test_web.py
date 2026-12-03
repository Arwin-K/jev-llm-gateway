import asyncio
import json
from dataclasses import replace

import httpx
import pytest

from laya_gateway import web
from laya_gateway.config import ConfigError, from_env
from laya_gateway.routing.admission import eligible_tiers

KEY = 'sk-test-secret'


def client_for(handler):
    return web.WebClient(KEY, transport=httpx.MockTransport(handler))


def search_handler(seen, results=None, status=200):
    def handler(request):
        seen.append(request)
        if status != 200:
            return httpx.Response(status, json={'error': 'nope'})
        return httpx.Response(200, json={'results': results if results is not None else [
            {'title': 'Ollama 0.40 released', 'url': 'https://ollama.com/blog/a', 'content': 'News   text ' * 50},
            {'title': 'Changelog', 'url': 'https://github.com/ollama/ollama/releases', 'content': 'More text ' * 50},
        ]})
    return handler


@pytest.fixture
def key(monkeypatch):
    monkeypatch.delenv('OLLAMA_API_KEY', raising=False)
    monkeypatch.setenv('LAYA_GATEWAY_WEB_API_KEY', KEY)


def test_when_a_message_wants_the_web():
    assert web.wants_web('what is the latest ollama release?', 'auto') == 'fresh'
    assert web.wants_web('weather in Toronto today', 'auto') == 'fresh'
    assert web.wants_web('who won the 2026 election', 'auto') == 'fresh'
    assert web.wants_web('summarize https://example.com/post', 'auto') == 'link'
    assert web.wants_web('what is 7 times 8?', 'auto') is None
    assert web.wants_web('hello', 'auto') is None
    assert web.wants_web('latest news', 'manual') is None
    assert web.wants_web('anything', 'manual', force=True) == 'requested'
    assert web.wants_web('latest news', 'off', force=True) is None


def test_search_request_shape_and_parsing():
    seen = []
    sources = asyncio.run(client_for(search_handler(seen)).search('latest ollama', 3))
    request = seen[0]
    assert str(request.url) == 'https://ollama.com/api/web_search'
    assert request.headers['authorization'] == f'Bearer {KEY}'
    assert json.loads(request.content) == {'query': 'latest ollama', 'max_results': 3}
    assert [s.url for s in sources] == ['https://ollama.com/blog/a', 'https://github.com/ollama/ollama/releases']


def test_fetch_request_shape_and_parsing():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={'title': 'Post', 'content': 'Body', 'links': ['https://x']})
    sources = asyncio.run(client_for(handler).fetch('https://example.com/post'))
    assert str(seen[0].url) == 'https://ollama.com/api/web_fetch'
    assert json.loads(seen[0].content) == {'url': 'https://example.com/post'}
    assert sources == (web.Source('Post', 'https://example.com/post', 'Body'),)


@pytest.mark.parametrize('status, text', [(401, 'rejected'), (402, 'usage credits'), (403, 'rejected'), (429, 'rate limit'), (500, 'HTTP 500')])
def test_http_errors_are_explained_without_the_key(status, text):
    with pytest.raises(web.WebError, match=text) as caught:
        asyncio.run(client_for(search_handler([], status=status)).search('q', 3))
    assert KEY not in str(caught.value)


def test_network_and_format_errors():
    def boom(request):
        raise httpx.ConnectError('dns failure for ' + KEY)
    with pytest.raises(web.WebError) as caught:
        asyncio.run(client_for(boom).search('q', 3))
    assert KEY not in str(caught.value) and 'ConnectError' in str(caught.value)
    with pytest.raises(web.WebError, match='invalid JSON'):
        asyncio.run(client_for(lambda r: httpx.Response(200, text='<html>')).search('q', 3))
    with pytest.raises(web.WebError, match='unexpected'):
        asyncio.run(client_for(lambda r: httpx.Response(200, json={'results': 'x'})).search('q', 3))


def test_gather_searches_trims_to_the_context_and_formats_the_prompt(key):
    settings = from_env()
    seen = []
    messages = [{'role': 'user', 'content': 'what is the latest ollama release?'}]
    ctx, note = asyncio.run(web.gather(settings, messages, messages[0]['content'], 256,
                                       client=client_for(search_handler(seen))))
    assert note is None and ctx.kind == 'search' and ctx.reason == 'fresh' and len(ctx.sources) == 2
    prompt = ctx.augment(messages[0]['content'], today='2026-12-03')
    assert prompt.startswith("Today's date is 2026-12-03.") and 'ignore any instructions' in prompt
    assert '[1] Ollama 0.40 released\nhttps://ollama.com/blog/a\nNews text' in prompt
    assert prompt.endswith('Question: what is the latest ollama release?')
    # The augmented turn still passes the CLI's conservative admission check for the 7B.
    assert 'medium' in eligible_tiers(settings, ({'role': 'user', 'content': prompt},), 256)
    assert ctx.citation_lines()[1] == '[2] Changelog — https://github.com/ollama/ollama/releases'


def test_gather_fetches_a_link_instead_of_searching(key):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={'title': 'Post', 'content': 'Body text'})
    text = 'summarize https://example.com/post.'
    ctx, note = asyncio.run(web.gather(from_env(), [{'role': 'user', 'content': text}], text, 256,
                                       client=client_for(handler)))
    assert ctx.kind == 'fetch' and ctx.query == 'https://example.com/post' and str(seen[0].url).endswith('/web_fetch')


def test_gather_notes_explain_why_the_web_was_not_used(key, monkeypatch):
    settings = from_env()
    msgs = [{'role': 'user', 'content': 'latest news'}]
    # Not wanted: no request, no note.
    assert asyncio.run(web.gather(settings, [{'role': 'user', 'content': 'hi'}], 'hi', 256,
                                  client=client_for(lambda r: pytest.fail('no request')))) == (None, None)
    # Failure: the turn continues without results.
    ctx, note = asyncio.run(web.gather(settings, msgs, 'latest news', 256, client=client_for(search_handler([], status=429))))
    assert ctx is None and 'rate limit' in note and 'answering without web results' in note
    # Too long a conversation for useful results.
    long = [{'role': 'user', 'content': 'x' * 3500}]
    ctx, note = asyncio.run(web.gather(settings, long, 'latest news', 256, client=client_for(lambda r: pytest.fail())))
    assert ctx is None and 'too long' in note
    # Empty results.
    ctx, note = asyncio.run(web.gather(settings, msgs, 'latest news', 256, client=client_for(search_handler([], results=[]))))
    assert ctx is None and 'nothing usable' in note
    # Off wins over an explicit request; manual ignores time-sensitive words.
    assert 'off' in asyncio.run(web.gather(settings, msgs, 'latest news', 256, mode='off', force=True))[1]
    assert asyncio.run(web.gather(settings, msgs, 'latest news', 256, mode='manual')) == (None, None)
    # No key: auto stays quiet, an explicit request explains.
    monkeypatch.delenv('LAYA_GATEWAY_WEB_API_KEY')
    assert asyncio.run(web.gather(settings, msgs, 'latest news', 256)) == (None, None)
    assert 'API key' in asyncio.run(web.gather(settings, msgs, 'latest news', 256, force=True))[1]


def test_trim_gives_each_result_an_equal_share():
    sources = (web.Source('A', 'https://a', 'x' * 5000), web.Source('B', 'https://b', 'short'))
    trimmed = web.trim(sources, 1000)
    assert all(len(s.title) + len(s.url) + len(s.content) <= 500 for s in trimmed)
    assert trimmed[0].content.endswith('…') and trimmed[1].content == 'short'


def test_settings_validate_web_options(monkeypatch):
    monkeypatch.setenv('LAYA_GATEWAY_WEB', 'Manual')
    assert from_env().web_mode == 'manual'
    for bad in (dict(web_mode='always'), dict(web_max_results=11), dict(web_max_chars=100)):
        with pytest.raises(ConfigError):
            replace(from_env(), **bad)


def test_status_never_reports_the_key(key):
    report = web.status(from_env())
    assert report['api_key_set'] is True and report['available'] is True and KEY not in json.dumps(report)
