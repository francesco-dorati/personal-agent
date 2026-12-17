"""Connection: the status of the server and the app's settings.

Reached from the sidebar's status line (↓ past the last tab). Shows whether
the data is live, the server's address and health, what was fetched, and where
settings and saved data live. Keys: R refresh, C check, E edit settings.
"""
from __future__ import annotations

import os
import platform
import subprocess
import time

from rich.console import Group
from rich.table import Table
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Grid, VerticalScroll
from textual.widget import Widget
from textual.widgets import Static

from . import live
from .theme import C, ICONS, NERD

T = Text.from_markup


def kv(rows: list[tuple[str, str]], width: int = 14) -> Table:
    g = Table.grid(padding=(0, 2))
    g.add_column(width=width, no_wrap=True)
    g.add_column(ratio=1)
    for k, v in rows:
        g.add_row(T(f"[{C['muted']}]{k}[/]"), v if isinstance(v, Text) else T(v))
    return g


def ago(ts: float | None) -> str:
    if not ts:
        return "never"
    s = int(time.time() - ts)
    if s < 60:
        return "just now"
    if s < 3600:
        return f"{s // 60} min ago"
    if s < 86400:
        return f"{s // 3600} h ago"
    return f"{s // 86400} days ago"


def card(body, title: str, color: str) -> Static:
    w = Static(body, classes="ccard")
    w.border_title = f"[b {color}] {title} [/]"
    w.styles.border = ("round", color)
    return w


def keycap(k: str, what: str, color: str) -> str:
    return f"[b {C['ink']} on {color}] {k} [/] [{C['text']}]{what}[/]"


class ConnectionPanel(VerticalScroll):
    """The page. The app calls `rebuild()` whenever the status changes."""

    BINDINGS = [
        Binding("escape", "back", "Back", show=False),
        Binding("left", "back", "Back", show=False),
        Binding("c", "check", "Check", show=False),
        Binding("e", "edit", "Edit settings", show=False),
    ]

    def compose(self) -> ComposeResult:
        yield Static(id="conn-head", classes="lead")
        yield Grid(id="conn-grid")

    def on_mount(self) -> None:
        self.rebuild()

    # what the app asks every page
    def focus_target(self) -> Widget:
        return self

    def hints(self, focused: Widget | None) -> list[tuple[str, str]]:
        return [("↑↓", "Scroll"), ("R", "Refresh"), ("C", "Check"), ("E", "Edit settings"), ("←", "Back")]

    def action_back(self) -> None:
        self.app.focus_conn_line()

    def action_check(self) -> None:
        self.app.action_check_connection()

    def action_edit(self) -> None:
        path = live.settings_file()
        try:
            if platform.system() == "Darwin":
                subprocess.Popen(["open", "-e", str(path)])
            elif platform.system() == "Windows":
                os.startfile(str(path))                     # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(path)])
            self.app.notify("Edit, save, then press R here to reconnect.", title="Settings opened")
        except OSError:
            self.app.notify(str(path), title="Open this file to edit the settings", timeout=10)

    # content
    def rebuild(self) -> None:
        app = self.app
        url, token = live.settings()
        status = getattr(app, "_status", "")
        cached = live.load_cache("about")
        fetched = cached.get("fetched_at") if cached else None
        chk = getattr(app, "_check", None) or {}
        err = getattr(app, "_last_error", "")

        if not live.configured():
            state, col, line = "Not set up", C["amber"], "Showing sample data. Add your server's address and token."
        elif status == "updating":
            state, col, line = "Updating…", C["amber"], "Fetching your data from the server."
        elif status == "live":
            state, col, line = "Live", C["green"], f"Your data, fetched {ago(fetched)}."
        elif status == "offline":
            state, col, line = "Offline", C["red"], (f"Showing what was saved {ago(fetched)}." if fetched
                                                     else "Nothing saved yet.")
        else:
            state, col, line = ("Saved", C["muted"], f"Showing what was saved {ago(fetched)}.") if fetched else \
                ("Not loaded", C["muted"], "Press R to fetch your data.")

        self.query_one("#conn-head", Static).update(T(
            f"[b {col}]●  {state}[/]   [{C['text']}]{line}[/]\n\n"
            + "    ".join([keycap("R", "Refresh data", col), keycap("C", "Check connection", C["azure"]),
                           keycap("E", "Edit settings", C["sand"])])))

        # status card
        status_rows = [("State", f"[b {col}]{state}[/]"),
                       ("Last update", ago(fetched) + (time.strftime("  ·  %d %b %H:%M", time.localtime(fetched))
                                                     if fetched else ""))]
        if err:
            status_rows.append(("Last problem", f"[{C['red']}]{err}[/]"))
        status_card = card(kv(status_rows), "Status", col)

        # server card
        if chk:
            health = (f"[{C['green']}]reachable[/] · {chk['ms']} ms" if chk.get("ok")
                      else f"[{C['red']}]{chk.get('error') or 'unreachable'}[/]")
            data_tool = ("[{0}]yes[/]".format(C["green"]) if chk.get("has_data") else
                         "[{0}]missing: update the server (git pull on main) and restart it[/]".format(C["red"])) \
                if chk.get("ok") else f"[{C['faint']}]unknown[/]"
            server_rows = [("Address", Text(url or "not set")), ("Token", masked_text(token)),
                           ("Health", health + f"  [{C['faint']}]checked {ago(chk.get('at'))}[/]"),
                           ("Data tool", data_tool)]
            if chk.get("ok"):
                server_rows += [("Server", Text(f"{chk.get('server') or '?'} {chk.get('version') or ''}".strip())),
                                ("Tools", f"{len(chk.get('tools', []))}")]
        else:
            server_rows = [("Address", Text(url or "not set")), ("Token", masked_text(token)),
                           ("Health", f"[{C['faint']}]not checked yet: press C[/]")]
        server_card = card(kv(server_rows), "Server", C["azure"])

        # data card
        if cached:
            rows = [(name, f"{len(items)} item{'s' if len(items) != 1 else ''}")
                    for name, items in cached.get("rows", {}).items()]
            rows += [("Pages", f"{len(cached.get('pages', {}))} found")]
            if cached.get("missing"):
                rows.append(("Not found", f"[{C['amber']}]{', '.join(cached['missing'])}[/]"))
            body = Group(kv(rows, 16), T(""), T(f"[{C['muted']}]Used by About me. Other pages still show samples.[/]"))
        else:
            body = T(f"[{C['muted']}]Nothing fetched yet. The pages show sample data.[/]")
        data_card = card(body, "Data", C["teal"])

        # settings card
        name = os.environ.get("PA_USER_NAME") or os.environ.get("USER_NAME") or "from your Mac account"
        icons = "picture icons" if ICONS is NERD else "simple symbols"
        settings_rows = [("Settings file", Text(str(live.REPO / ".env"))),
                         ("Saved data", Text(str(live.cache_file("about").parent))),
                         ("Icons", icons), ("Name on Home", Text(name))]
        settings_card = card(kv(settings_rows), "Settings", C["sand"])

        grid = self.query_one("#conn-grid", Grid)
        grid.remove_children()
        grid.mount(status_card, server_card, data_card, settings_card)


def masked_text(token: str) -> Text:
    return Text(live.masked(token))
