"""Client for the local SearXNG instance's JSON search API (deploy/searxng, `make web-up`)."""
from __future__ import annotations

from urllib.parse import urlparse

import httpx

from .types import Source, WebError


def usable_url(url) -> bool:
    """An http(s) address with a host. Some engines return host-less redirect links ("http:///go/...")."""
    if not isinstance(url, str):
        return False
    parsed = urlparse(url)
    return parsed.scheme in ('http', 'https') and bool(parsed.hostname)


class SearxngClient:
    def __init__(self, base_url: str, *, timeout: float = 8.0, transport: httpx.AsyncBaseTransport | None = None):
        self.base_url = base_url.rstrip('/')
        self._client = httpx.AsyncClient(timeout=timeout, transport=transport)

    def _down(self) -> WebError:
        return WebError(f'SearXNG is not running at {self.base_url}; start it with `make web-up`')

    async def search(self, query: str, max_results: int) -> tuple[Source, ...]:
        try:
            response = await self._client.get(f'{self.base_url}/search', params={'q': query, 'format': 'json'})
        except httpx.ConnectError:
            raise self._down() from None
        except httpx.HTTPError as exc:
            raise WebError(f'SearXNG search failed: {type(exc).__name__}') from None
        if response.status_code == 403:
            raise WebError('SearXNG refused JSON output; enable `json` under search.formats in its settings.yml')
        if response.status_code == 429:
            raise WebError('SearXNG rate-limited the request; its limiter should be off for a local instance')
        if response.status_code >= 400:
            raise WebError(f'SearXNG returned HTTP {response.status_code}')
        try:
            data = response.json()
        except ValueError:
            raise WebError('SearXNG returned invalid JSON') from None
        results = data.get('results') if isinstance(data, dict) else None
        if not isinstance(results, list):
            raise WebError('SearXNG returned an unexpected response')
        sources, seen = [], set()
        for item in results:
            if not isinstance(item, dict) or not usable_url(item.get('url')) or item['url'] in seen:
                continue
            seen.add(item['url'])
            sources.append(Source(str(item.get('title') or ''), str(item['url']), str(item.get('content') or '')))
            if len(sources) == max_results:
                break
        return tuple(sources)

    async def healthy(self) -> bool:
        try:
            response = await self._client.get(f'{self.base_url}/healthz')
        except httpx.HTTPError:
            return False
        return response.status_code == 200

    async def close(self):
        await self._client.aclose()
