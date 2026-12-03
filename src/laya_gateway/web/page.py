"""Read one public web page directly from this machine and reduce it to plain text.

Guards: http(s) only, no credentials in the URL, every address the host resolves to must be public
(no loopback, private, link-local or reserved networks, checked again on each redirect), at most three
redirects, HTML or plain text only, and at most 1.5 MB read. The User-Agent is generic.
"""
from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx

from .types import Source, WebError

MAX_BYTES = 1_500_000
MAX_REDIRECTS = 3
USER_AGENT = 'Mozilla/5.0 (compatible; laya-gateway-cli web reader)'
TEXT_TYPES = ('text/html', 'application/xhtml+xml', 'text/plain')
SKIP = {'script', 'style', 'noscript', 'svg', 'template', 'nav', 'footer', 'header', 'form', 'aside', 'iframe',
        'button', 'select'}
BLOCK = {'p', 'div', 'section', 'article', 'main', 'li', 'ul', 'ol', 'br', 'tr', 'table', 'h1', 'h2', 'h3', 'h4',
         'h5', 'h6', 'pre', 'blockquote', 'dd', 'dt'}
VOID = {'br', 'img', 'hr', 'input', 'meta', 'link', 'source', 'wbr', 'area', 'base', 'col', 'embed', 'track'}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.title, self._skip, self._in_title = [], '', 0, False

    def handle_starttag(self, tag, attrs):
        if tag == 'title':
            self._in_title = True
        elif tag in SKIP and tag not in VOID:
            self._skip += 1
        elif tag in BLOCK:
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag == 'title':
            self._in_title = False
        elif tag in SKIP and self._skip:
            self._skip -= 1
        elif tag in BLOCK:
            self.parts.append('\n')

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> tuple[str, str]:
    """(title, text) with scripts, navigation and markup removed and whitespace collapsed."""
    parser = _Text()
    parser.feed(html)
    parser.close()
    lines = (' '.join(line.split()) for line in ''.join(parser.parts).splitlines())
    text = '\n'.join(line for line in lines if line)
    return ' '.join(parser.title.split()), re.sub(r'\n{3,}', '\n\n', text)


async def _resolve(host: str) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return [info[4][0] for info in infos]


async def check_public(url: str, resolve=_resolve) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname:
        raise WebError(f'cannot read {url}: only http(s) links are supported')
    if parsed.username or parsed.password:
        raise WebError('cannot read a link that contains credentials')
    try:
        addresses = await resolve(parsed.hostname)
    except OSError:
        raise WebError(f'cannot resolve {parsed.hostname}') from None
    for address in addresses:
        if not ipaddress.ip_address(address.split('%')[0]).is_global:
            raise WebError(f'refusing to read {parsed.hostname}: it is not a public internet address')


async def read_page(url: str, *, timeout: float = 8.0, transport: httpx.AsyncBaseTransport | None = None,
                    resolve=_resolve) -> Source:
    async with httpx.AsyncClient(timeout=timeout, transport=transport, follow_redirects=False,
                                 headers={'User-Agent': USER_AGENT, 'Accept': 'text/html,text/plain;q=0.9'}) as client:
        for _ in range(MAX_REDIRECTS + 1):
            await check_public(url, resolve)
            try:
                async with client.stream('GET', url) as response:
                    if response.is_redirect and response.headers.get('location'):
                        url = urljoin(url, response.headers['location'])
                        continue
                    if response.status_code >= 400:
                        raise WebError(f'{urlparse(url).hostname} returned HTTP {response.status_code}')
                    kind = response.headers.get('content-type', '').split(';')[0].strip().lower()
                    if kind and kind not in TEXT_TYPES:
                        raise WebError(f'{urlparse(url).hostname} returned {kind}, not a web page')
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) >= MAX_BYTES:
                            break
                    text = bytes(body[:MAX_BYTES]).decode(response.encoding or 'utf-8', errors='replace')
            except httpx.HTTPError as exc:
                raise WebError(f'could not read {urlparse(url).hostname}: {type(exc).__name__}') from None
            if kind == 'text/plain':
                return Source(urlparse(url).hostname, url, ' '.join(text.split()))
            title, content = html_to_text(text)
            return Source(title or urlparse(url).hostname, url, content)
    raise WebError(f'too many redirects reading {url}')
