"""Single-shot chat orchestration for the CLI: route, then generate on the chosen backend."""
from __future__ import annotations

from dataclasses import dataclass
from dataclasses import replace
import uuid

from .budget import BudgetExceeded, FrontierBudget
from .config import Settings
from .routing.admission import request_for
from .routing.contracts import Decision, require_eligible
from .routing.laya_choice import LayaChoiceRouter
from .routing.laya_runtime import LayaRuntime
from .transport import BackendTransport
from .web import SearxngClient, WebContext, gather, looks_stale, read_page

TIERS = {"auto", "small", "medium", "frontier"}
LOCAL = ("small", "medium")


@dataclass(frozen=True)
class ChatResult:
    tier: str
    model: str
    answer: str
    decision_ms: float | None
    decision: Decision | None = None
    web: WebContext | None = None
    web_note: str | None = None
    web_floor: bool = False


def route_request(settings: Settings, prompt: str, max_tokens: int):
    messages = ({"role": "user", "content": prompt},)
    return messages, request_for(settings, messages, max_tokens, uuid.uuid4().hex)


async def decide(settings: Settings, prompt: str, max_tokens: int, *, router=None, runtime=None):
    """Run the configured automatic policy; returns (Decision, closers to release)."""
    messages, request = route_request(settings, prompt, max_tokens)
    closers = []
    if settings.router_policy == "success-cascade":
        if router is None:
            from .routing.success_router import build
            router = build(settings)
        # This policy may escalate to the user's frontier model when it is enabled.
        decision = require_eligible(await router.decide(request), request)
        return decision, closers
    if settings.router_policy != "laya-choice":
        raise ValueError(f"CLI chat supports router policies laya-choice and success-cascade, "
                         f"not {settings.router_policy}")
    owns_runtime = runtime is None
    runtime = runtime or LayaRuntime(settings)
    if owns_runtime:
        closers.append(runtime)
    await runtime.initialize()
    # Laya's choice question was built for the two local tiers only.
    request = replace(request, eligible_tiers=tuple(t for t in request.eligible_tiers if t in LOCAL))
    decision = require_eligible(await LayaChoiceRouter(settings, runtime).decide(request), request)
    return decision, closers


async def _generate(settings: Settings, transport: BackendTransport, tier: str, messages, limit: int) -> str:
    backend = settings.backend(tier)
    payload = {"model": backend.model, "messages": messages, "max_tokens": limit, "stream": False}
    data = await transport.complete(backend, payload)
    answer = data["choices"][0]["message"]["content"]
    if not isinstance(answer, str):
        raise ValueError("generator returned a non-text answer")
    return answer


async def complete_local(settings: Settings, prompt: str, *, tier: str = "auto",
                         max_tokens: int | None = None,
                         transport: BackendTransport | None = None,
                         runtime: LayaRuntime | None = None,
                         router=None,
                         budget: FrontierBudget | None = None,
                         web: bool | None = None,
                         web_client: SearxngClient | None = None,
                         web_reader=None) -> ChatResult:
    """Route (for auto), then generate on one backend. Frontier is used only when enabled and budgeted.

    web: None follows LAYA_GATEWAY_WEB, True asks for web results, False skips them. A web turn routed
    automatically goes at least to the 7B; the 1.5B is too weak at answering from several sources.
    In auto web mode, an answer given without the web that says its knowledge may be out of date is
    searched and answered again on the same tier (lifted to the 7B if it was the 1.5B)."""
    if not prompt.strip():
        raise ValueError("prompt must not be empty")
    if tier not in TIERS:
        raise ValueError("CLI chat supports auto, small, medium, or frontier")
    limit = max_tokens or settings.max_output_tokens
    if not 1 <= limit <= settings.max_output_tokens:
        raise ValueError("max_tokens is outside the configured server policy")

    messages = [{"role": "user", "content": prompt}]
    decision, closers = None, []
    selected = tier
    context, note, floored = None, None, False
    if web is not False:
        context, note = await gather(settings, messages, prompt, limit, force=bool(web), client=web_client,
                                     reader=web_reader or read_page)
    owns_transport = transport is None
    transport = transport or BackendTransport(settings.timeout_seconds)
    try:
        if tier == "auto":
            decision, closers = await decide(settings, prompt, limit, router=router, runtime=runtime)
            selected = decision.tier
            if context is not None and selected == "small":
                selected, floored = "medium", True
        if context is not None:
            messages = [{"role": "user", "content": context.augment(prompt)}]
        if selected == "frontier":
            if not settings.frontier_enabled:
                raise ValueError("frontier is not enabled: set its model, API key, rates and positive caps")
            try:
                await (budget or FrontierBudget(settings)).reserve(messages, limit)
            except BudgetExceeded as exc:
                raise ValueError(f"frontier request refused: {exc}") from exc
        answer = await _generate(settings, transport, selected, messages, limit)
        if context is None and web is None and settings.web_mode == "auto" and looks_stale(answer):
            retry, retry_note = await gather(settings, [{"role": "user", "content": prompt}], prompt, limit,
                                             force=True, client=web_client, reader=web_reader or read_page)
            if retry is None:
                note = retry_note or note
            else:
                context, note = replace(retry, reason="stale"), "the first answer may be out of date, so it was searched"
                if tier == "auto" and selected == "small":
                    selected, floored = "medium", True
                messages = [{"role": "user", "content": context.augment(prompt)}]
                if selected == "frontier":
                    try:
                        await (budget or FrontierBudget(settings)).reserve(messages, limit)
                    except BudgetExceeded as exc:
                        raise ValueError(f"frontier request refused: {exc}") from exc
                answer = await _generate(settings, transport, selected, messages, limit)
        return ChatResult(selected, settings.backend(selected).model, answer,
                          decision.duration_ms if decision else None, decision, context, note, floored)
    finally:
        for closer in closers:
            closer.close()
        if owns_transport:
            await transport.close()
