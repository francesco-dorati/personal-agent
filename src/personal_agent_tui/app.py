"""Personal Agent in the terminal.

Arrows move, → opens, ← or Esc goes back, 1-8 jump to a tab, Q quits.
"""
from __future__ import annotations

import os

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import ContentSwitcher, ListItem, ListView, Static

import time

from . import live, mock
from .about import AboutPanel
from .connection import ConnectionPanel
from .panels import PANELS, HomePanel
from .theme import C, CONNECTION, TABS, TAB_BY_ID, THEME, Tab


def user_name() -> str:
    """PA_USER_NAME, else the first name of the account owner."""
    name = os.environ.get("PA_USER_NAME") or os.environ.get("USER_NAME")
    if not name:
        try:  # macOS/Linux: first name of the account owner (no pwd module on Windows)
            import pwd
            name = pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].split(" ")[0]
        except (ImportError, KeyError, IndexError, AttributeError):
            name = ""
    return name or "there"


def subtitle(tab_id: str) -> str:
    """One short line under each tab name (from mock data for now)."""
    pending = sum(1 for q in mock.QUEUE if q["status"] == "PENDING")
    done_today = sum(1 for _, days in mock.HABITS if days[-1])
    return {
        "home": "Your day",
        "review": f"{pending} waiting" if pending else "All done",
        "work": f"{len(mock.AREAS)} areas",
        "hobbies": f"{len(mock.HOBBIES)} hobbies",
        "people": f"{len(mock.PEOPLE)} people",
        "habits": f"{done_today} of {len(mock.HABITS)} today",
        "chat": "Ask anything",
        "about": "Your profile",
        "connection": "Server and settings",
    }[tab_id]


class NavItem(ListItem):
    def __init__(self, tab: Tab) -> None:
        super().__init__(Static(), id=f"nav-{tab.id}")
        self.tab = tab
        self.badge = 0

    def paint(self, active: bool, lit: bool) -> None:
        """active: the open tab. lit: the sidebar has the arrow keys."""
        t = self.tab
        if active and lit:          # bright fill: arrows move here
            bg, ico, name, sub = t.color, C["ink"], C["ink"], C["ink"]
        elif active:                # open tab, but the page has the arrows
            bg, ico, name, sub = C["box"], t.color, t.color, C["muted"]
        elif lit:
            bg, ico, name, sub = C["side"], t.color, C["text"], C["muted"]
        else:                       # dimmed while the page has the arrows
            bg, ico, name, sub = C["side"], C["faint"], C["faint"], C["faint"]
        badge = ""
        if self.badge:
            badge = (f"  [b {t.color} on {C['ink']}] {self.badge} [/]" if active and lit
                     else f"  [b {C['ink']} on {C['amber']}] {self.badge} [/]" if lit or active
                     else f"  [{C['amber']}]{self.badge}[/]")
        text = (f"[not b {ico}]{t.icon}[/]   [b {name}]{t.label}[/]{badge}\n"
                f"    [{sub}]{subtitle(t.id)}[/]")
        self.styles.background = bg
        label = self.query_one(Static)
        label.styles.background = bg
        label.update(text)


class Sidebar(ListView):
    BINDINGS = [Binding("right", "open", "Open", show=False),
                Binding("down", "down", "Down", show=False)]

    def action_open(self) -> None:
        self.app.action_focus_content()

    def action_down(self) -> None:
        if self.index == len(self.children) - 1:
            self.app.focus_conn_line()       # past the last tab: the status line
        else:
            self.action_cursor_down()


class ConnLine(Static):
    """The status line under the tabs. Selecting it opens the Connection page."""

    can_focus = True
    BINDINGS = [Binding("up", "up", "Tabs", show=False),
                Binding("right", "open", "Open", show=False),
                Binding("enter", "open", "Open", show=False),
                Binding("c", "check", "Check", show=False)]

    def on_focus(self) -> None:
        self.app.switch_to("connection")
        if live.configured() and not self.app._check:
            self.app.action_check_connection()

    def action_up(self) -> None:
        self.app.focus_sidebar_last()

    def action_open(self) -> None:
        self.app.action_focus_content()

    def action_check(self) -> None:
        self.app.action_check_connection()


class PersonalAgentApp(App):
    CSS_PATH = "app.tcss"
    TITLE = "Personal Agent"
    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("ctrl+q", "quit", "Quit", show=False),
        Binding("r", "refresh_data", "Refresh", show=False),
        Binding("9", "jump_connection", "Connection", show=False),
        Binding("escape", "focus_sidebar", "Back", show=False),
        Binding("left", "focus_sidebar", "Back", show=False),
        *[Binding(str(i + 1), f"jump('{t.id}')", t.label, show=False) for i, t in enumerate(TABS)],
    ]

    def compose(self) -> ComposeResult:
        with Horizontal(id="body"):
            with Vertical(id="side"):
                yield Static(f"[b {C['text']}]Personal Agent[/]", id="brand")
                yield Sidebar(*[NavItem(t) for t in TABS], id="sidebar")
                yield ConnLine(id="conn")
            with Vertical(id="main"):
                yield Static(id="title")
                with ContentSwitcher(initial="home", id="switcher"):
                    for t in TABS:
                        cls = PANELS[t.id]
                        if cls is HomePanel:
                            yield cls(user_name(), id=t.id, classes="panel")
                        else:
                            yield cls(id=t.id, classes="panel")
                    yield ConnectionPanel(id="connection", classes="panel")
        yield Static(id="hints")

    def on_mount(self) -> None:
        self.register_theme(THEME)
        self.theme = THEME.name
        self.query_one(Sidebar).focus()
        self.watch(self.screen, "focused", lambda _: self.repaint(), init=False)
        self.refresh_badges()
        self.set_status()
        if live.configured():
            self.action_refresh_data()

    # live data
    _live_at: float = 0.0
    _status: str = ""

    _check: dict | None = None
    _last_error: str = ""

    def paint_conn_line(self, active: bool, lit: bool) -> None:
        conn = self.query_one("#conn", ConnLine)
        bg = (C["azure"] if lit else C["box"]) if active else C["side"]
        conn.styles.background = bg
        conn.styles.color = C["ink"] if active and lit else C["muted"]
        self._conn_fill = active and lit
        self.set_status()

    def focus_conn_line(self) -> None:
        self.query_one("#conn", ConnLine).focus()

    def focus_sidebar_last(self) -> None:
        sidebar = self.query_one(Sidebar)
        sidebar.focus()
        self.switch_to(TABS[sidebar.index if sidebar.index is not None else -1].id)

    def action_jump_connection(self) -> None:
        self.focus_conn_line()

    def action_check_connection(self) -> None:
        self.run_worker(self._run_check(), exclusive=True, group="check")

    async def _run_check(self) -> None:
        self._check = {"at": 0, "ok": False, "error": "checking…"}
        self._rebuild_connection()
        self._check = await live.check()
        self._rebuild_connection()
        if self._check["ok"]:
            note = "" if self._check["has_data"] else " · no data tool yet"
            self.notify(f"{self._check['ms']} ms{note}", title="Server reachable",
                        severity="information" if self._check["has_data"] else "warning")
        else:
            self.notify(self._check["error"], title="Server not reachable", severity="warning", timeout=8)

    def _rebuild_connection(self) -> None:
        try:
            self.query_one("#connection", ConnectionPanel).rebuild()
        except Exception:
            pass

    _conn_fill = False

    def set_status(self, state: str = "") -> None:
        """Sidebar line saying where the data comes from."""
        self._status = state or self._status
        conn = self.query_one("#conn", Static)
        ink = C["ink"] if self._conn_fill else None
        dot = lambda col, text: (f"[{ink}]●[/] [b {ink}]{text}[/]" if ink  # noqa: E731
                                 else f"[{col}]●[/] [{C['muted']}]{text}[/]")
        cached = live.load_cache("about")
        saved = time.strftime("%H:%M", time.localtime(cached["fetched_at"])) if cached else ""
        if not live.configured():
            conn.update(dot(C["amber"], "Sample data"))
        elif self._status == "updating":
            conn.update(dot(C["amber"], f"Updating…{'  saved ' + saved if saved else ''}"))
        elif self._status == "live":
            conn.update(dot(C["green"], f"Live · {saved}"))
        elif self._status == "offline":
            conn.update(dot(C["red"], f"Offline{' · saved ' + saved if saved else ''}"))
        else:
            conn.update(dot(C["muted"], f"Saved · {saved}" if saved else "Not loaded yet"))
        self._rebuild_connection()

    def action_refresh_data(self) -> None:
        if not live.configured():
            self.notify("Add PA_SERVER_URL and PA_SERVER_TOKEN to the .env file in the app's folder.",
                        title="Not connected", severity="warning")
            return
        self.run_worker(self._refresh(), exclusive=True, group="live")

    async def _refresh(self) -> None:
        self.set_status("updating")
        try:
            payload = await live.fetch_about()
        except live.ServerError as err:
            self._last_error = str(err)
            self.set_status("offline")
            self.notify(str(err), title="Couldn't update", severity="warning", timeout=8)
            return
        live.save_cache("about", payload)
        self._last_error = ""
        self.set_status("live")
        await self.rebuild_about()
        if payload.get("missing"):
            self.notify("Not found in your workspace: " + ", ".join(payload["missing"]),
                        title="Updated, with gaps", timeout=8)

    async def rebuild_about(self) -> None:
        """Rebuild the About me page from the new data, keeping where you were."""
        panel = self.query_one("#about", AboutPanel)
        was_inside = self.current() == "about" and not self.sidebar_lit()
        panel._return = None          # the old cards are gone after the rebuild
        await panel.recompose()
        if was_inside:
            panel.focus_target().focus()

    # helpers
    def current(self) -> str:
        return self.query_one("#switcher", ContentSwitcher).current or "home"

    _lit = True

    def sidebar_lit(self) -> bool:
        # While the window itself is unfocused nothing has focus: keep the last state.
        if self.focused is not None:
            self._lit = isinstance(self.focused, (Sidebar, ConnLine))
        return self._lit

    def repaint(self) -> None:
        """Redraw everything that shows where the arrow keys go."""
        tab = TAB_BY_ID[self.current()]
        lit = self.sidebar_lit()
        for item in self.query(NavItem):
            item.paint(item.tab.id == tab.id, lit)
        self.paint_conn_line(tab.id == "connection", lit)
        self.query_one("#title", Static).update(
            f"[{tab.color}]{tab.icon}[/]   [b {tab.color}]{tab.label}[/]   [{C['muted']}]{subtitle(tab.id)}[/]")
        self.query_one("#title").styles.border_bottom = ("heavy", tab.color)
        self.paint_hints(tab, lit)

    def refresh_badges(self) -> None:
        self.query_one("#nav-review", NavItem).badge = sum(
            1 for q in mock.QUEUE if q["status"] == "PENDING")
        self.repaint()

    def switch_to(self, tab_id: str) -> None:
        self.query_one("#switcher", ContentSwitcher).current = tab_id
        self.repaint()

    def paint_hints(self, tab: Tab, lit: bool) -> None:
        def key(k: str, what: str) -> str:
            return f"[b {C['text']} on {C['line']}] {k} [/] [{C['muted']}]{what}[/]"

        if lit and tab.id == "connection":
            mode = f"[b {C['ink']} on {tab.color}]  Tabs  [/]"
            parts = [key("↑", "Back to tabs"), key("→", "Open"), key("R", "Refresh"), key("C", "Check")]
        elif lit:
            mode = f"[b {C['ink']} on {tab.color}]  Tabs  [/]"
            parts = [key("↑↓", "Switch tab"), key("→", "Open"), key(f"1-{len(TABS)}", "Jump")]
            if live.configured():
                parts.append(key("R", "Refresh"))
        else:
            mode = f"[b {C['ink']} on {tab.color}]  {tab.label}  [/]"
            panel = self.query_one(f"#{tab.id}")
            custom = panel.hints(self.focused) if hasattr(panel, "hints") else None
            if custom:   # the page knows best (e.g. a list with a detail beside it)
                parts = [key(k, what) for k, what in custom]
            else:
                move = {"home": "Scroll", "hobbies": "Scroll", "chat": ""}.get(tab.id, "Move")
                parts = [key("↑↓", move)] if move else []
                for chunk in filter(None, tab.hint.split("    ")):
                    k, what = chunk.split("  ", 1)
                    parts.append(key(k, what))
                parts.append(key("Esc" if tab.id == "chat" else "←", "Back to tabs"))
        parts.append(key("Q", "Quit"))
        self.query_one("#hints", Static).update(f"  {mode}    " + "    ".join(parts))

    # events / actions
    def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        if event.list_view.id == "sidebar" and isinstance(event.item, NavItem):
            self.switch_to(event.item.tab.id)

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if event.list_view.id == "sidebar":
            self.action_focus_content()

    def action_focus_content(self) -> None:
        self.query_one(f"#{self.current()}").focus_target().focus()

    def action_focus_sidebar(self) -> None:
        self.query_one(Sidebar).focus()

    def action_jump(self, tab_id: str) -> None:
        self.query_one(Sidebar).index = [t.id for t in TABS].index(tab_id)
        self.switch_to(tab_id)


def main() -> None:
    PersonalAgentApp().run()


if __name__ == "__main__":
    main()
