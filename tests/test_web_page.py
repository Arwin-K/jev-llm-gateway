import asyncio

import httpx
import pytest

from laya_gateway.web.page import MAX_BYTES, USER_AGENT, html_to_text, read_page
from laya_gateway.web.types import WebError

HTML = """<html><head><title> Release  notes </title><style>p{color:red}</style>
<script>alert('x')</script></head><body><nav>Home | Docs</nav><header>Site header</header>
<main><h1>Ollama 0.40.19</h1><p>Adds   faster   loading.</p><ul><li>Fix A</li><li>Fix B</li></ul></main>
<footer>Copyright</footer></body></html>"""


async def public(host):
    return ['93.184.216.34']


def reader(handler, resolve=public):
    async def run(url):
        return await read_page(url, transport=httpx.MockTransport(handler), resolve=resolve)
    return run


def test_html_to_text_keeps_content_and_drops_chrome():
    title, text = html_to_text(HTML)
    assert title == 'Release notes'
    assert text.splitlines() == ['Ollama 0.40.19', 'Adds faster loading.', 'Fix A', 'Fix B']


def test_read_page_returns_title_and_text_with_a_generic_user_agent():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, text=HTML, headers={'content-type': 'text/html; charset=utf-8'})
    page = asyncio.run(reader(handler)('https://example.com/notes'))
    assert page.title == 'Release notes' and page.url == 'https://example.com/notes'
    assert page.content.startswith('Ollama 0.40.19')
    assert seen[0].headers['user-agent'] == USER_AGENT


@pytest.mark.parametrize('address', ['127.0.0.1', '10.0.0.5', '192.168.1.1', '169.254.169.254', '::1', 'fd00::1'])
def test_private_and_local_addresses_are_refused(address):
    async def resolve(host):
        return [address]
    with pytest.raises(WebError, match='not a public internet address'):
        asyncio.run(reader(lambda r: pytest.fail('no request'), resolve)('http://internal.example/'))


def test_redirects_are_rechecked_and_capped():
    async def resolve(host):
        return ['127.0.0.1'] if host == 'localhost' else ['93.184.216.34']
    to_local = lambda r: httpx.Response(302, headers={'location': 'http://localhost:8080/admin'})
    with pytest.raises(WebError, match='not a public'):
        asyncio.run(reader(to_local, resolve)('https://example.com/'))
    loop = lambda r: httpx.Response(301, headers={'location': '/again'})
    with pytest.raises(WebError, match='too many redirects'):
        asyncio.run(reader(loop)('https://example.com/'))


def test_unsupported_links_types_and_errors():
    for url, text in (('ftp://example.com/file', 'only http'), ('https://user:pw@example.com/', 'credentials')):
        with pytest.raises(WebError, match=text):
            asyncio.run(reader(lambda r: pytest.fail())(url))
    pdf = lambda r: httpx.Response(200, content=b'%PDF', headers={'content-type': 'application/pdf'})
    with pytest.raises(WebError, match='application/pdf'):
        asyncio.run(reader(pdf)('https://example.com/a.pdf'))
    with pytest.raises(WebError, match='HTTP 404'):
        asyncio.run(reader(lambda r: httpx.Response(404))('https://example.com/missing'))

    def timeout(request):
        raise httpx.ConnectTimeout('slow')
    with pytest.raises(WebError, match='ConnectTimeout'):
        asyncio.run(reader(timeout)('https://example.com/'))

    async def unresolvable(host):
        raise OSError('nodename nor servname provided')
    with pytest.raises(WebError, match='cannot resolve'):
        asyncio.run(reader(lambda r: pytest.fail(), unresolvable)('https://nope.invalid/'))


def test_large_pages_are_cut_at_the_byte_limit():
    big = '<p>' + 'a' * (MAX_BYTES * 2) + '</p>'
    page = asyncio.run(reader(lambda r: httpx.Response(200, text=big, headers={'content-type': 'text/html'}))(
        'https://example.com/big'))
    assert len(page.content) <= MAX_BYTES


def test_plain_text_pages():
    page = asyncio.run(reader(lambda r: httpx.Response(200, text='line one\n\nline   two',
                                                      headers={'content-type': 'text/plain'}))('https://example.com/a.txt'))
    assert page.title == 'example.com' and page.content == 'line one line two'
