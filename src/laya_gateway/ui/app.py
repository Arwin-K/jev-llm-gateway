"""Terminal chat UI (Textual) over ChatSession: route every turn, stream the answer, show why."""
from __future__ import annotations

from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Header, Input, Markdown, Static

from .session import HELP, ChatSession

TIER_STYLE = {'small': 'green', 'medium': 'cyan', 'frontier': 'magenta'}


def badge(turn) -> str:
    style = TIER_STYLE.get(turn.tier, 'white')
    text = f'[b {style}]{turn.tier}[/] [dim]{turn.model}'
    d = turn.decision
    if d is None:
        return text + ' · pinned with /model' + web_badge(turn) + '[/]'
    if turn.sticky_from:
        text += f' · router chose {turn.sticky_from}, kept {turn.tier} (sticky)'
    elif isinstance(d.raw_value, str) and '>=' in d.raw_value:
        text += f' · {d.raw_value}'
    elif turn.tier == 'frontier':
        text += ' · escalated: no cheaper tier was confident enough'
    else:
        text += f' · {d.policy}'
    if d.fallback_reason:
        text += ' · [yellow]would escalate (frontier off)[/yellow][dim]'
    return text + f' · {d.duration_ms:.0f} ms' + web_badge(turn) + '[/]'


def web_badge(turn) -> str:
    if turn.web is None:
        return ''
    what = 'page' if turn.web.kind == 'page' else f'{len(turn.web.sources)} result(s)'
    return f' · [blue]web: {what}[/blue][dim]' + (' (raised to 7B)' if turn.web_floor else '')


class ChatScreen(Screen):
    """Default screen that ignores a mouse press Textual cannot start a text selection for.

    Textual 8.2.8 raises AttributeError ('NoneType' object has no attribute 'region') in
    Screen._forward_event when a press lands on a Markdown code block that was just detached; that
    closed the whole chat. The press is dropped instead; everything else is unchanged.
    """

    def _forward_event(self, event: events.Event) -> None:
        try:
            super()._forward_event(event)
        except AttributeError as exc:
            if not isinstance(event, events.MouseDown) or "'region'" not in str(exc):
                raise
            self._select_state = None


class RouterChat(App):
    TITLE = 'Open router chat'
    CSS = """
    #log { height: 1fr; padding: 0 1; }
    .user { margin: 1 0 0 0; color: $text; text-style: bold; }
    .route { margin: 0; }
    .answer { margin: 0 0 0 2; }
    .note { margin: 1 0 0 0; color: $text-muted; }
    .sources { margin: 0 0 0 2; color: $text-muted; }
    .error { margin: 1 0 0 0; color: $error; }
    #status { height: 1; padding: 0 1; background: $panel; color: $text-muted; }
    Input { margin: 0 1; }
    """
    BINDINGS = [Binding('ctrl+l', 'clear', 'New chat'), Binding('ctrl+c', 'quit', 'Quit')]

    def __init__(self, session: ChatSession):
        super().__init__()
        self.session = session
        self.busy = False

    def get_default_screen(self) -> Screen:
        return ChatScreen(id='_default')

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield VerticalScroll(id='log')
        yield Static(id='status')
        yield Input(placeholder='Ask anything · /help for commands', id='prompt')
        yield Footer()

    async def on_mount(self) -> None:
        self.refresh_status()
        self.note('Loading router…')
        try:
            await self.session.warm_up()
        except Exception as exc:  # show configuration problems instead of crashing the UI
            self.add(Static(f'Router unavailable: {exc}', classes='error'))
            return
        self.note('Ready. Each message is routed to the cheapest model likely to answer it; /help lists commands.')
        self.query_one('#prompt', Input).focus()

    def add(self, widget):
        log = self.query_one('#log', VerticalScroll)
        log.mount(widget)
        log.scroll_end(animate=False)
        return widget

    def note(self, text: str):
        self.add(Static(text, classes='note', markup=False))

    def refresh_status(self):
        turns = self.session.stats.turns
        local = sum(t.tier != 'frontier' for t in turns)
        tally = f' | kept local {local}/{len(turns)}' if turns else ''
        self.query_one('#status', Static).update(self.session.header() + tally)

    async def action_clear(self) -> None:
        self.note(self.session.command('/clear'))
        self.refresh_status()

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        event.input.value = ''
        if not text or self.busy:
            return
        force_web = False
        question = self.session.web_question(text) if text.startswith('/') else None
        if question is not None:
            text, force_web = question, True
        elif text.startswith('/'):
            if text.split()[0].lower() in ('/quit', '/exit'):
                await self.action_quit()
                return
            self.note(HELP if text.split()[0].lower() == '/help' else self.session.command(text))
            self.refresh_status()
            return
        self.add(Static(f'you › {text}', classes='user', markup=False))
        self.busy = True
        self.run_worker(self.answer(text, force_web), exclusive=True)

    async def answer(self, text: str, force_web: bool = False) -> None:
        """Show one user turn. Answers are streamed by appending (Markdown.get_stream), so finished
        blocks such as code are not rebuilt on every chunk. A turn can have two answers when an
        out-of-date one is searched and answered again; each gets its own widget."""
        answer_widget, stream, received = None, None, False
        try:
            async for kind, value in self.session.send(text, force_web=force_web):
                if kind == 'note':
                    self.note(value)
                elif kind == 'route':
                    if stream is not None:
                        await stream.stop()
                    self.add(Static(badge(value), classes='route'))
                    answer_widget = self.add(Markdown('', classes='answer'))
                    stream, received = Markdown.get_stream(answer_widget), False
                elif kind == 'text':
                    received = True
                    await stream.write(value)
                    self.query_one('#log', VerticalScroll).scroll_end(animate=False)
                elif kind == 'error':
                    self.add(Static(value, classes='error', markup=False))
                elif kind == 'done':
                    await stream.stop()
                    stream = None
                    if not received:
                        await answer_widget.update('_(empty answer)_')
                    if value.web is not None:
                        self.add(Static('\n'.join(value.web.citation_lines()), classes='sources', markup=False))
                    self.query_one('#log', VerticalScroll).scroll_end(animate=False)
        finally:
            if stream is not None:
                await stream.stop()
            self.busy = False
            self.refresh_status()

    async def action_quit(self) -> None:
        await self.session.close()
        self.exit()


def run(settings) -> int:
    import asyncio
    import sys
    session = ChatSession(settings)
    # Load torch/transformers and the router before Textual takes over the terminal: once it has,
    # torch's multiprocessing resource tracker cannot start ("bad value(s) in fds_to_keep").
    print('Loading router…', file=sys.stderr, flush=True)
    try:
        asyncio.run(session.warm_up())
    except Exception as exc:
        print(f'Router unavailable: {exc}', file=sys.stderr)
        return 1
    RouterChat(session).run()
    return 0
