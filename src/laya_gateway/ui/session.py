"""Multi-turn routed chat session: the logic behind the terminal UI, with no UI dependency.

Each user turn is routed, then streamed from the chosen backend:
- In `auto` mode the configured router decides, and a thread never moves down once it has
  escalated (sticky floor): after a prompt needs the 7B or frontier, follow-ups such as "make it
  shorter" stay there. `/clear` resets it.
- `/model small|medium|frontier` pins a tier until `/model auto`.
- Frontier calls require the user's frontier model to be enabled and reserve the per-process budget.
- Web results (the local SearXNG, `make web-up`) are added to a turn's prompt only, never to the
  saved history; an automatically routed web turn goes at least to the 7B. `/web` shows or changes the
  mode, and `/web <question>` asks with web results.
The router and any Laya runtime are loaded once per session and reused for every turn.
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field, replace

from ..budget import BudgetExceeded, FrontierBudget
from ..config import Settings
from ..routing.admission import request_for
from ..routing.contracts import Decision, RoutingError, require_eligible
from ..transport import BackendTransport
from ..web import MODES as WEB_MODES, SearxngClient, WebContext, gather, looks_stale, read_page

ORDER = ('small', 'medium', 'frontier')
TARGETS = ('0.90', '0.95')
HELP = """Commands:
  /model auto|small|medium|frontier   route automatically, or pin a tier
  /target 0.90|0.95                   kept-accuracy target for the success router
  /why                                explain the last routing decision
  /stats                              where this session's turns went
  /web <question>                     answer with web results (local SearXNG: make web-up)
  /web auto|always|manual|off         when to search: automatically, every message, only on request, or never
  /clear                              start a new conversation (resets the sticky tier)
  /help                               this list
  /quit                               leave"""


@dataclass
class Turn:
    tier: str
    model: str
    decision: Decision | None
    sticky_from: str | None
    decision_ms: float | None
    generation_s: float = 0.0
    web: WebContext | None = None
    web_floor: bool = False


@dataclass
class Stats:
    turns: list[Turn] = field(default_factory=list)

    def summary(self, frontier_enabled: bool) -> str:
        if not self.turns:
            return 'No turns yet.'
        n = len(self.turns)
        counts = {t: sum(x.tier == t for x in self.turns) for t in ORDER}
        local = counts['small'] + counts['medium']
        would = sum(1 for x in self.turns if x.decision and x.decision.fallback_reason)
        routed = [x.decision_ms for x in self.turns if x.decision_ms is not None]
        lines = [f'{n} turn(s): small {counts["small"]}, medium {counts["medium"]}, frontier {counts["frontier"]}',
                 f'kept off the frontier: {local}/{n} ({100 * local / n:.0f}%)']
        if would:
            lines.append(f'{would} turn(s) would have escalated but no frontier model is enabled')
        web = sum(1 for x in self.turns if x.web is not None)
        if web:
            lines.append(f'{web} turn(s) used web results')
        if routed:
            lines.append(f'routing decision: median {sorted(routed)[len(routed) // 2]:.0f} ms')
        if not frontier_enabled:
            lines.append('frontier: disabled (set it up in .env.laya to escalate)')
        return '\n'.join(lines)


def parse_sse_line(line: str) -> str | None:
    """Text delta from one OpenAI-compatible SSE line, '' for the end marker, None to skip."""
    line = line.strip()
    if not line.startswith('data:'):
        return None
    data = line[5:].strip()
    if data == '[DONE]':
        return ''
    try:
        delta = json.loads(data)['choices'][0].get('delta', {}).get('content')
    except (ValueError, KeyError, IndexError, TypeError):
        return None
    return delta or None


class ChatSession:
    def __init__(self, settings: Settings, *, transport: BackendTransport | None = None,
                 router=None, runtime=None, budget: FrontierBudget | None = None,
                 web_client: SearxngClient | None = None, web_reader=None):
        self.settings = settings
        self.web_mode = settings.web_mode
        self._web_client = web_client
        self._web_reader = web_reader or read_page
        self.transport = transport or BackendTransport(settings.timeout_seconds)
        self._router = router
        self._runtime = runtime
        self._owns_runtime = runtime is None
        self.budget = budget or FrontierBudget(settings)
        self.messages: list[dict] = []
        self.mode = 'auto'
        self.floor: str | None = None
        self.stats = Stats()
        self.last: Turn | None = None

    # ---------------------------------------------------------------- configuration
    def header(self) -> str:
        s = self.settings
        router = s.router_policy + (f' (target {s.router_target})' if s.router_policy == 'success-cascade' else '')
        frontier = s.frontier.model if s.frontier_enabled else 'off'
        web = self.web_mode
        return (f'router: {router} | small: {s.small.model} | medium: {s.medium.model} | '
                f'frontier: {frontier} | web: {web} | mode: {self.mode}'
                + (f' | sticky: {self.floor}' if self.floor else ''))

    @staticmethod
    def web_question(text: str) -> str | None:
        """The question in `/web <question>`, or None for other commands and `/web <mode>`."""
        parts = text.strip().split(maxsplit=1)
        if parts[0].lower() != '/web' or len(parts) == 1 or parts[1].strip().lower() in WEB_MODES:
            return None
        return parts[1].strip()

    def router(self):
        if self.settings.router_policy == 'success-cascade' and self._router is None:
            from ..routing.success_router import build
            self._router = build(self.settings)
        return self._router

    async def warm_up(self):
        """Load the router (or Laya runtime) before the first turn so the UI stays responsive."""
        if self.settings.router_policy == 'success-cascade':
            self.router()
        elif self.settings.router_policy == 'laya-choice':
            from ..routing.laya_runtime import LayaRuntime
            self._runtime = self._runtime or LayaRuntime(self.settings)
            await self._runtime.initialize()
        else:
            raise ValueError('the terminal UI supports router policies success-cascade and laya-choice')

    def command(self, text: str) -> str:
        """Handle a slash command; returns the message to show."""
        parts = text.strip().split()
        name, args = parts[0].lower(), parts[1:]
        if name == '/help':
            return HELP
        if name == '/model':
            if len(args) != 1 or args[0] not in ('auto', *ORDER):
                return 'usage: /model auto|small|medium|frontier'
            if args[0] == 'frontier' and not self.settings.frontier_enabled:
                return 'frontier is not enabled: set its model, API key, rates and positive caps in .env.laya'
            self.mode = args[0]
            return f'mode: {self.mode}'
        if name == '/target':
            if self.settings.router_policy != 'success-cascade':
                return 'targets apply to the success-cascade router'
            if len(args) != 1 or args[0] not in TARGETS:
                return 'usage: /target 0.90|0.95'
            self.settings = replace(self.settings, router_target=args[0])
            router = self.router()
            router.target, router.thresholds = args[0], router.manifest.thresholds_for(args[0])
            return f'target: {args[0]} (thresholds {", ".join(f"{t} >= {v:.3f}" for t, v in router.thresholds.items() if v is not None)})'
        if name == '/why':
            return self.explain(self.last)
        if name == '/stats':
            return self.stats.summary(self.settings.frontier_enabled)
        if name == '/web':
            if not args:
                return (f'web: {self.web_mode} (SearXNG at {self.settings.web_searxng_url}; `make ui` starts it); '
                        '/web auto|always|manual|off changes it, /web <question> asks with results')
            if len(args) == 1 and args[0].lower() in WEB_MODES:
                self.web_mode = args[0].lower()
                return f'web: {self.web_mode}'
            return 'usage: /web auto|always|manual|off, or /web <question>'
        if name == '/clear':
            self.messages, self.floor = [], None
            return 'new conversation'
        return f'unknown command {name}; /help lists commands'

    @staticmethod
    def explain(turn: Turn | None) -> str:
        if turn is None:
            return 'no routing decision yet'
        if turn.decision is None:
            return f'{turn.tier} ({turn.model}) was pinned with /model'
        d = turn.decision
        probs = ', '.join(f'P({k} correct)={v:.3f}' for k, v in d.probabilities.items())
        lines = [f'{turn.tier} ({turn.model}) via {d.policy} in {d.duration_ms:.0f} ms', probs,
                 f'reason: {d.raw_value}' if isinstance(d.raw_value, str) else f'reason: {d.policy} choice']
        if turn.sticky_from:
            lines.append(f'router chose {turn.sticky_from}; kept on {turn.tier} because this conversation '
                         'already escalated (sticky tier; /clear resets)')
        if turn.web_floor:
            lines.append('router chose small; raised to medium because the turn answers from web results')
        if turn.web is not None:
            lines.append(f'web: {turn.web.kind} ({turn.web.reason}), {len(turn.web.sources)} source(s)')
            if turn.web.reason == 'stale':
                lines.append('searched because the answer without the web said its knowledge may be out of date')
        if d.fallback_reason:
            lines.append('note: would escalate to a frontier model if one were enabled')
        return '\n'.join(lines)

    # ---------------------------------------------------------------- one turn
    async def _route(self, limit: int) -> tuple[str, Decision | None, str | None]:
        messages = tuple(self.messages)
        request = request_for(self.settings, messages, limit, uuid.uuid4().hex)
        if self.mode != 'auto':
            if self.mode not in request.eligible_tiers:
                raise RoutingError(f'{self.mode} cannot take this conversation (context or frontier settings); '
                                   'try /clear or another /model')
            return self.mode, None, None
        if self.settings.router_policy == 'success-cascade':
            decision = require_eligible(await self.router().decide(request), request)
        else:
            from ..routing.laya_choice import LayaChoiceRouter
            if self._runtime is None:
                await self.warm_up()
            local = replace(request, eligible_tiers=tuple(t for t in request.eligible_tiers if t != 'frontier'))
            decision = require_eligible(await LayaChoiceRouter(self.settings, self._runtime).decide(local), local)
        tier, sticky_from = decision.tier, None
        if self.floor and ORDER.index(self.floor) > ORDER.index(tier) and self.floor in request.eligible_tiers:
            tier, sticky_from = self.floor, decision.tier
        return tier, decision, sticky_from

    async def send(self, text: str, *, force_web: bool = False):
        """Async generator of UI events: ('note', message), ('route', Turn), ('text', chunk), ('done', Turn),
        ('error', message). In auto web mode, an answer given without the web that says its knowledge may be
        out of date is replaced: the turn is searched and answered again (a note, then a second route/done)."""
        limit = self.settings.max_output_tokens
        self.messages.append({'role': 'user', 'content': text})
        context, note = await gather(self.settings, self.messages, text, limit, mode=self.web_mode,
                                     force=force_web, client=self._web_client, reader=self._web_reader)
        if note:
            yield 'note', f'web: {note}'
        finished = None
        async for event in self._turn(text, context, limit):
            if event[0] == 'done':
                finished = event[1]
            yield event
        if (finished is None or context is not None or force_web or self.web_mode != 'auto'
                or not looks_stale(self.messages[-1]['content'])):
            return
        retry, retry_note = await gather(self.settings, self.messages[:-1], text, limit, mode=self.web_mode,
                                         force=True, client=self._web_client, reader=self._web_reader)
        if retry is None:
            if retry_note:
                yield 'note', f'web: {retry_note}'
            return
        yield 'note', 'web: that answer may be out of date, so the question was searched and is answered again below'
        self.messages.pop()          # the out-of-date answer leaves the conversation and the stats
        self.stats.turns.pop()
        async for event in self._turn(text, replace(retry, reason='stale'), limit):
            yield event

    async def _turn(self, text: str, context: WebContext | None, limit: int):
        """Route and stream one answer to the last user message, with web results if given."""
        outgoing = list(self.messages)
        if context is not None:
            outgoing[-1] = {'role': 'user', 'content': context.augment(text)}
        try:
            tier, decision, sticky_from = await self._route(limit)
            web_floor = context is not None and self.mode == 'auto' and tier == 'small'
            if web_floor:
                tier = 'medium'
            if tier == 'frontier':
                if not self.settings.frontier_enabled:
                    raise RoutingError('frontier is not enabled')
                await self.budget.reserve(outgoing, limit)
        except (RoutingError, BudgetExceeded, ValueError) as exc:
            self.messages.pop()
            yield 'error', str(exc)
            return
        backend = self.settings.backend(tier)
        turn = Turn(tier, backend.model, decision, sticky_from, decision.duration_ms if decision else None,
                    web=context, web_floor=web_floor)
        yield 'route', turn
        payload = {'model': backend.model, 'messages': outgoing, 'max_tokens': limit, 'stream': True}
        started, parts = time.perf_counter(), []
        try:
            async with self.transport.stream(backend, payload) as response:
                async for line in response.aiter_lines():
                    chunk = parse_sse_line(line)
                    if chunk == '':
                        break
                    if chunk:
                        parts.append(chunk)
                        yield 'text', chunk
        except Exception as exc:  # network, HTTP status, or provider errors end this turn only
            self.messages.pop()
            yield 'error', f'{tier} ({backend.model}) failed: {type(exc).__name__}: {exc}'
            return
        turn.generation_s = time.perf_counter() - started
        self.messages.append({'role': 'assistant', 'content': ''.join(parts)})
        if self.mode == 'auto' and (self.floor is None or ORDER.index(tier) > ORDER.index(self.floor)):
            self.floor = tier if tier != 'small' else self.floor
        self.last = turn
        self.stats.turns.append(turn)
        yield 'done', turn

    async def close(self):
        if self._runtime is not None and self._owns_runtime:
            self._runtime.close()
        if self._web_client is not None:
            await self._web_client.close()
        await self.transport.close()
