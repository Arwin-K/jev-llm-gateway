import asyncio

from laya_gateway.chat import complete_local
from laya_gateway.config import from_env
from laya_gateway.routing.laya_runtime import DecisionReply


class FakeRuntime:
    def __init__(self, settings):
        self.settings = settings
        self.initialized = False
        self.closed = False

    async def initialize(self):
        self.initialized = True

    async def decide(self, state, questions):
        assert questions["route"]["type"] == "choice"
        return DecisionReply("typed-decisions", {
            "route": {"type": "choice", "choice": "small",
                      "probabilities": {"small": .8, "medium": .2}},
        }, {}, 12.)

    def close(self):
        self.closed = True


class FakeTransport:
    def __init__(self):
        self.calls = []
        self.closed = False

    async def complete(self, backend, payload):
        self.calls.append((backend, payload))
        return {"choices": [{"message": {"content": "local answer"}}]}

    async def close(self):
        self.closed = True


def test_auto_chat_decides_in_process_then_uses_local_backend():
    settings = from_env()
    runtime, transport = FakeRuntime(settings), FakeTransport()
    result = asyncio.run(complete_local(settings, "hello", runtime=runtime, transport=transport))
    assert runtime.initialized
    assert result.tier == "small" and result.model == settings.small.model
    assert result.answer == "local answer" and result.decision_ms == 12.
    backend, payload = transport.calls[0]
    assert backend.base_url == "http://127.0.0.1:11434/v1"
    assert payload["stream"] is False
    assert not runtime.closed and not transport.closed


def test_explicit_local_tier_skips_laya_decision():
    settings = from_env()
    runtime, transport = FakeRuntime(settings), FakeTransport()
    result = asyncio.run(complete_local(settings, "hello", tier="medium",
                                        runtime=runtime, transport=transport))
    assert not runtime.initialized
    assert result.tier == "medium" and result.decision_ms is None
    assert transport.calls[0][0] == settings.medium


def web_client(seen):
    import httpx
    from laya_gateway.web import SearxngClient

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={'results': [
            {'title': 'Release notes', 'url': 'https://example.com/r', 'content': 'Version 9 shipped this week.'}]})
    return SearxngClient('http://127.0.0.1:8888', transport=httpx.MockTransport(handler))


async def no_pages(url, timeout=None):
    from laya_gateway.web import WebError
    raise WebError('page reading disabled in this test')


def test_web_turn_adds_results_and_lifts_small_to_medium():
    settings = from_env()
    runtime, transport, seen = FakeRuntime(settings), FakeTransport(), []
    result = asyncio.run(complete_local(settings, "what is the latest release?", runtime=runtime,
                                        transport=transport, web_client=web_client(seen), web_reader=no_pages))
    assert len(seen) == 1
    assert result.tier == "medium" and result.web_floor and result.decision.tier == "small"
    sent = transport.calls[0][1]["messages"]
    assert len(sent) == 1 and "[1] Release notes" in sent[0]["content"]
    assert sent[0]["content"].endswith("Question: what is the latest release?")
    assert result.web.citation_lines() == ["[1] Release notes — https://example.com/r"]


def test_web_can_be_skipped_or_requested_per_call():
    settings = from_env()
    seen = []
    skipped = asyncio.run(complete_local(settings, "latest news", tier="small", transport=FakeTransport(),
                                         web=False, web_client=web_client(seen), web_reader=no_pages))
    assert seen == [] and skipped.web is None and skipped.tier == "small"
    transport = FakeTransport()
    asked = asyncio.run(complete_local(settings, "tell me about Laya", tier="small", transport=transport,
                                       web=True, web_client=web_client(seen), web_reader=no_pages))
    # A pinned tier is respected; only automatic routing is lifted for web answers.
    assert len(seen) == 1 and asked.tier == "small" and asked.web.reason == "requested"
    assert "Question: tell me about Laya" in transport.calls[0][1]["messages"][0]["content"]


def test_web_failure_is_reported_and_the_turn_still_answers():
    import httpx
    from laya_gateway.web import SearxngClient

    def refused(request):
        raise httpx.ConnectError('refused')
    failing = SearxngClient('http://127.0.0.1:8888', transport=httpx.MockTransport(refused))
    transport = FakeTransport()
    result = asyncio.run(complete_local(from_env(), "latest news", tier="medium", transport=transport,
                                        web_client=failing))
    assert result.answer == "local answer" and result.web is None and "make web-up" in result.web_note
    assert transport.calls[0][1]["messages"] == [{"role": "user", "content": "latest news"}]


def test_cli_describes_web_use():
    from laya_gateway.cli import describe_web
    from laya_gateway.web import Source, WebContext
    search = WebContext("search", "q", "fresh", (Source("t", "https://a", "c"), Source("u", "https://b", "d")), 1)
    assert describe_web(search, True) == ("web: 2 search result(s), 1 page(s) read (fresh); "
                                          "raised from small to medium for a web answer")
    page = WebContext("page", "https://x", "link", (Source("t", "https://x", "c"),), 1)
    assert describe_web(page, False) == "web: read https://x (link)"


def test_route_line_does_not_repeat_an_identical_fallback_reason():
    from types import SimpleNamespace
    from laya_gateway.cli import describe_route
    reason = "no cheaper tier cleared its threshold"
    decision = SimpleNamespace(raw_value=reason, policy="success-cascade", fallback_reason=reason, duration_ms=80.0)
    assert describe_route("medium", "qwen2.5:7b", decision).count(reason) == 1
    decision.fallback_reason = "other note"
    assert describe_route("medium", "qwen2.5:7b", decision).endswith("; other note")



class QueueTransport(FakeTransport):
    def __init__(self, *answers):
        super().__init__()
        self.answers = list(answers)

    async def complete(self, backend, payload):
        self.calls.append((backend, payload))
        return {"choices": [{"message": {"content": self.answers.pop(0)}}]}


def test_out_of_date_answer_is_searched_and_answered_again():
    seen, transport = [], QueueTransport("As of my last update in 2023, it was version 1.", "Version 9 [1].")
    result = asyncio.run(complete_local(from_env(), "which version does the project ship?", tier="medium",
                                        transport=transport, web_client=web_client(seen), web_reader=no_pages))
    assert len(seen) == 1 and len(transport.calls) == 2
    assert result.answer == "Version 9 [1]." and result.web.reason == "stale" and "out of date" in result.web_note
    assert "[1] Release notes" in transport.calls[1][1]["messages"][0]["content"]


def test_out_of_date_answer_is_kept_when_web_is_not_automatic(monkeypatch):
    from dataclasses import replace
    for settings, web in ((replace(from_env(), web_mode="manual"), None), (from_env(), False)):
        seen, transport = [], QueueTransport("As of my last update in 2023, it was version 1.")
        result = asyncio.run(complete_local(settings, "which version?", tier="medium", transport=transport,
                                            web=web, web_client=web_client(seen), web_reader=no_pages))
        assert seen == [] and len(transport.calls) == 1 and result.web is None
