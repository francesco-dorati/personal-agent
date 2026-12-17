"""About me: what the agent knows about you, presented rather than dumped.

Overview: a grid of cards you move between with the arrow keys. Enter opens a
card's own page (Who I am, each Direction, Priorities, Limits, Preferences,
Assistant); Esc comes back. Small charts are drawn with text characters, so
they work in the terminal and in the app window alike.

Data comes from `mock` for now, in the same shape as the Notion Context section.
"""
from __future__ import annotations

import datetime as dt

from rich.console import Group
from rich.table import Table
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.widget import Widget
from textual.widgets import ContentSwitcher, Static

from . import data, mock
from .theme import C, icon

T = Text.from_markup
S = mock      # the data source: set to data.about() each time the page is built

GROUPS = {"Health": "green", "Personal": "rose", "Professional": "teal",
          "Academic": "azure", "Finance": "amber"}
SPARE = ["peach", "sand", "orange", "red"]


def groups() -> dict[str, str]:
    """Known groups first, in a fixed order, then any others the data has."""
    out = {g: c for g, c in GROUPS.items() if any(p[0] == g for p in S.PRIORITIES)}
    for p in S.PRIORITIES:
        if p[0] not in out:
            out[p[0]] = SPARE[len(out) % len(SPARE)]
    return out
HORIZONS = [("short", "Short term", "amber"), ("medium", "Medium term", "teal"),
            ("long", "Long term", "azure")]
LEVEL = {"native": 5, "C2": 5, "C1": 4, "B2": 3, "B1": 2, "A2": 1, "A1": 1}
STRENGTH = {"Strong": 3, "Medium": 2, "Light": 1}


# ── small drawing helpers ───────────────────────────────────────────────────

def pill(text: str, color: str) -> str:
    return f"[b {C['ink']} on {color}] {text} [/]"


def meter(value: int, total: int, color: str) -> str:
    return f"[{color}]{'●' * value}[/][{C['faint']}]{'○' * (total - value)}[/]"


def clamp(text: str, n: int) -> str:
    if len(text) <= n:
        return text
    cut = text[:n].rsplit(" ", 1)[0].rstrip(",.;:")
    return cut + "…"


def grid(*widths: int | None, gap: int = 2) -> Table:
    """A borderless table: fixed-width columns, then one that wraps (hanging indent)."""
    g = Table.grid(padding=(0, gap))
    for w in widths:
        g.add_column(ratio=1) if w is None else g.add_column(width=w, no_wrap=True)
    return g


def bullets(items: list, color: str) -> Table:
    """Bullet list. Items are strings, or (kind, text) from a live page:
    "b" bullet, "s" sub-bullet, "p" a plain paragraph."""
    g = grid(3, None, gap=0)
    for item in items:
        kind, text = ("b", item) if isinstance(item, str) else item
        text = Text(text)          # page text is shown as written, never as markup
        if kind == "p":
            g.add_row(Text(""), text)
        elif kind == "s":
            g.add_row(T(f"  [{C['faint']}]◦[/]"), text)
        else:
            g.add_row(T(f"[{color}]•[/]"), text)
    return g


def months_ahead(n: int) -> list[dt.date]:
    today = dt.date.today()
    out, y, m = [], today.year, today.month
    for _ in range(n):
        out.append(dt.date(y, m, 1))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def period_text(c: dict) -> str:
    if not c["start"]:
        return "ongoing"
    f = lambda s: dt.date.fromisoformat(s).strftime("%b %Y")  # noqa: E731
    return f"{f(c['start'])} → {f(c['end'])}"


def timeline(constraints: list[dict], n: int, label: int, compact: bool = False) -> Table:
    """Months across, one row per limit: a bar where it applies, a thin line if ongoing.
    compact: 2 cells per month with initials (for small cards)."""
    months = months_ahead(n)
    cw = 2 if compact else 4
    g = Table.grid(padding=(0, 0))
    g.add_column(width=label + 2, no_wrap=True)
    for _ in months:
        g.add_column(width=cw, no_wrap=True)
    head = [T("")]
    for i, m in enumerate(months):
        name = m.strftime("%b")[: 1 if compact else 3]
        head.append(T(f"[b {C['text']}]{name}[/]" if i == 0 else f"[{C['muted']}]{name}[/]"))
    g.add_row(*head)
    on, off, ongoing = (("██", "· ", "━━") if compact else ("███ ", "·   ", "━━━━"))
    for c in constraints:
        row = [T(f"[b]{clamp(c['title'], label)}[/]")]
        for m in months:
            if not c["start"]:
                row.append(T(f"[{C['red']}]{ongoing}[/]"))
            else:
                s, e = dt.date.fromisoformat(c["start"]), dt.date.fromisoformat(c["end"])
                inside = dt.date(s.year, s.month, 1) <= m <= e
                row.append(T(f"[{C['red']}]{on}[/]" if inside else f"[{C['faint']}]{off}[/]"))
        g.add_row(*row)
    return g


def horizon_bar(width: int) -> Group:
    counts = {h: sum(1 for p in S.PRIORITIES if p[3] == h) for h, _, _ in HORIZONS}
    total = sum(counts.values()) or 1
    bar, legend = "", []
    for h, name, col in HORIZONS:
        n = round(width * counts[h] / total)
        bar += f"[{C[col]}]{'█' * n}[/]"
        legend.append(f"[{C[col]}]■[/] [{C['muted']}]{name} {counts[h]}[/]")
    return Group(T(bar), T("   ".join(legend)))


def group_bars(show_top: bool = True) -> Table:
    g = grid(12, 5, None, gap=1)
    for group, colkey in groups().items():
        rows = sorted((p for p in S.PRIORITIES if p[0] == group), key=lambda p: p[1])
        if not rows:
            continue
        col = C[colkey]
        g.add_row(T(f"[{col}]{group}[/]"), T(f"[{col}]{'■' * len(rows)}[/]"),
                  T(f"[{C['text']}]{rows[0][2]}[/]" if show_top else ""))
    return g


# ── widgets ─────────────────────────────────────────────────────────────────

class Tile(Static):
    """A card on the overview. Arrow keys move between cards, Enter opens its page."""

    can_focus = True
    BINDINGS = [
        Binding("up", "nav('up')", show=False), Binding("down", "nav('down')", show=False),
        Binding("left", "nav('left')", show=False), Binding("right", "nav('right')", show=False),
        Binding("enter", "open", "Open", show=False),
    ]

    def __init__(self, body, *, title: str, color: str, target: str, row: int, classes: str = "") -> None:
        super().__init__(body, classes=f"tile {classes}".strip())
        self.color, self.target, self.row = color, target, row
        self.card_title = title

    def on_mount(self) -> None:
        self.paint(False)

    def on_focus(self) -> None:
        self.paint(True)

    def on_blur(self) -> None:
        self.paint(False)

    def paint(self, on: bool) -> None:
        self.styles.border = ("round", self.color if on else C["line"])
        self.styles.background = "#2d2c29" if on else C["bg"]
        self.border_title = f"[b {self.color}] {self.card_title} [/]"
        self.border_subtitle = f"[b {self.color}] Open ⏎ [/]" if on else ""

    def panel(self) -> "AboutPanel":
        return next(a for a in self.ancestors if isinstance(a, AboutPanel))

    def action_nav(self, direction: str) -> None:
        self.panel().move(self, direction)

    async def action_open(self) -> None:
        await self.panel().open(self.target, self)


class PageView(VerticalScroll):
    """A detail page. ↑↓ scroll, Esc or ← go back to the overview."""

    BINDINGS = [Binding("escape", "back", "Back", show=False),
                Binding("left", "back", "Back", show=False)]

    def action_back(self) -> None:
        next(a for a in self.ancestors if isinstance(a, AboutPanel)).back()


def pcard(body, title: str, color: str, classes: str = "") -> Static:
    w = Static(body, classes=f"pcard {classes}".strip())
    w.border_title = f"[b {C[color] if color in C else color}] {title} [/]"
    w.styles.border = ("round", C[color] if color in C else color)
    return w


def row(*widgets: Widget, columns: str | None = None, classes: str = "prow") -> Grid:
    """Cards side by side, all as tall as the tallest one."""
    g = Grid(*widgets, classes=classes)
    g.styles.grid_size_columns = len(widgets)
    g.styles.grid_columns = columns or " ".join(["1fr"] * len(widgets))
    return g


def empty_row(n: int, columns: str) -> Grid:
    g = Grid(classes="about-row")
    g.styles.grid_size_columns = n
    g.styles.grid_columns = columns
    return g


def pairs(widgets: list[Widget]) -> list[Grid]:
    """Lay cards out two per row (a lone last card keeps half the width)."""
    out = []
    for i in range(0, len(widgets), 2):
        chunk = widgets[i:i + 2]
        out.append(row(*chunk, columns="1fr 1fr") if len(chunk) == 1 else row(*chunk))
        if len(chunk) == 1:
            out[-1].styles.grid_size_columns = 2
    return out


# ── pages ───────────────────────────────────────────────────────────────────

def crumb(*parts: tuple[str, str]) -> Static:
    trail = f"  [{C['faint']}]›[/]  ".join(
        f"[{C['muted']}]{t}[/]" if i < len(parts) - 1 else f"[b {C[c]}]{t}[/]"
        for i, (t, c) in enumerate(parts))
    return Static(trail, classes="crumb")


def page_who() -> list[Widget]:
    p = S.PROFILE
    chips = "   ".join(f"[{C['sand']}]{icon(k)}[/] {t}" for k, t in p["chips"])
    ident = grid(max([len(k) for k, _ in p["identity"]] or [4]), None)
    for k, v in p["identity"]:
        ident.add_row(T(f"[{C['muted']}]{k}[/]"), T(v))
    langs = grid(max([len(n) for n, _ in p["languages"]] or [4]), 5, None, gap=2)
    for name, level in p["languages"]:
        langs.add_row(T(name), T(meter(LEVEL.get(level, 3), 5, C["sand"])), T(f"[{C['muted']}]{level}[/]"))
    now = [pcard(T(f"[b]{title}[/]" + (f"\n[{C['muted']}]{sub}[/]" if sub else "")), f"{icon(k)}  Right now", "sand")
           for k, title, sub in p["now"]]
    return [
        crumb(("About me", "sand"), ("Who I am", "sand")),
        Static(T(f"[b {C['text']}]{p['name']}[/]\n[{C['muted']}]{p['tagline']}[/]\n\n{chips}"), classes="lead"),
        row(pcard(ident, f"{icon('user')}  Identity", "sand"),
            *([pcard(langs, f"{icon('lang')}  Languages", "sand")] if p["languages"] else [])),
        *([row(*now)] if now else []),
    ]


def page_direction(name: str) -> list[Widget]:
    d = next(x for x in S.DIRECTIONS if x["name"] == name)
    col = d["color"]
    cards = [pcard(bullets(items, C[col]), heading, col, "half") for heading, items in d["sections"]]
    return [
        crumb(("About me", "sand"), ("Direction", "sand"), (name, col)),
        Static(T(f"[{C[col]}]{icon(d['icon'])}[/]  [b {C['text']}]{d['summary']}[/]"), classes="lead"),
        *pairs(cards),
    ]


def page_priorities() -> list[Widget]:
    m = Table(expand=True, box=None, padding=(0, 1), show_edge=False, header_style=f"b {C['muted']}")
    m.add_column("", width=13, no_wrap=True)
    for _, name, col in HORIZONS:
        m.add_column(T(f"[b {C[col]}]{name}[/]"), ratio=1)
    for group, colkey in groups().items():
        col = C[colkey]
        cells = []
        for h, _, _ in HORIZONS:
            items = sorted((p for p in S.PRIORITIES if p[0] == group and p[3] == h), key=lambda p: p[1])
            if items:
                cell = grid(1, None, gap=1)
                for it in items:
                    cell.add_row(T(f"[b {col}]{it[1]}[/]"), T(it[2]))
                cells.append(cell)
            else:
                cells.append(T(f"[{C['faint']}]·[/]"))
        m.add_row(T(f"[b {col}]{group}[/]"), *cells)
        m.add_row("", "", "", "")
    cards = []
    for group, colkey in groups().items():
        rows = sorted((p for p in S.PRIORITIES if p[0] == group), key=lambda p: p[1])
        if not rows:
            continue
        g = grid(1, None, gap=1)
        for _, rank, title, _, desc in rows:
            g.add_row(T(f"[b {C[colkey]}]{rank}[/]"), T(f"[b]{title}[/]\n[{C['muted']}]{desc}[/]"))
        cards.append(pcard(g, group, colkey, "half"))
    return [
        crumb(("About me", "sand"), ("What matters", "teal")),
        Static(T(f"[b {C['text']}]{len(S.PRIORITIES)} priorities[/] [{C['muted']}]guide choices when things "
                 f"compete for time. Ranked within each group.[/]"), classes="lead"),
        pcard(Group(horizon_bar(60), T(""), m), f"{icon('star')}  By group and time horizon", "teal"),
        *pairs(cards),
    ]


def page_limits() -> list[Widget]:
    cards = []
    for c in S.CONSTRAINTS:
        g = grid(10, None)
        g.add_row(T(f"[{C['muted']}]When[/]"), T(period_text(c)))
        g.add_row(T(f"[{C['muted']}]Applies to[/]"), T(c["applies"]))
        if c["unless"]:
            g.add_row(T(f"[{C['muted']}]Unless[/]"), T(c["unless"]))
        body = Group(T(f"{pill(c['hardness'].upper(), C['red'])}  [b]{c['text']}[/]"), T(""), g)
        cards.append(pcard(body, c["title"], "red", "half"))
    return [
        crumb(("About me", "sand"), ("Limits", "red")),
        Static(T(f"[b {C['text']}]Hard limits[/] [{C['muted']}]that every plan has to respect.[/]"), classes="lead"),
        pcard(timeline(S.CONSTRAINTS, 12, 16), f"{icon('lock')}  Next 12 months", "red"),
        *pairs(cards),
    ]


def page_preferences() -> list[Widget]:
    cards = []
    for title, desc, strength, applies in S.PREFERENCES:
        body = Group(T(f"{meter(STRENGTH.get(strength, 2), 3, C['peach'])}  [{C['muted']}]{strength}[/]"),
                     T(""), T(desc), T(""), T(f"[{C['muted']}]Applies to[/]  {applies}"))
        cards.append(pcard(body, title, "peach", "half"))
    return [
        crumb(("About me", "sand"), ("Preferences", "peach")),
        Static(T(f"[b {C['text']}]Tastes and leanings.[/] [{C['muted']}]They guide choices but are not "
                 f"obligations.[/]"), classes="lead"),
        *pairs(cards),
    ]


def page_rules() -> list[Widget]:
    cards = [pcard(T(desc), f"❯ {title}", "orange", "half") for title, desc in S.RULES]
    return [
        crumb(("About me", "sand"), ("Assistant", "orange")),
        Static(T(f"[b {C['text']}]How the assistant should behave[/] [{C['muted']}]with you.[/]"), classes="lead"),
        *pairs(cards),
    ]


# ── the panel ───────────────────────────────────────────────────────────────

class AboutPanel(Vertical):
    def __init__(self, **kw) -> None:
        super().__init__(**kw)
        self._return: Tile | None = None

    def compose(self) -> ComposeResult:
        global S
        S = data.about()
        p = S.PROFILE
        with ContentSwitcher(initial="about-overview", id="about-views"):
            with VerticalScroll(id="about-overview"):
                chips = "   ".join(f"[{C['sand']}]{icon(k)}[/] {t}" for k, t in p["chips"])
                with Horizontal(classes="hero-row"):
                    yield Tile(T(f"[b {C['text']}]{p['name']}[/]   [{C['muted']}]{p['tagline']}[/]\n\n{chips}"),
                               title=f"{icon('user')}  Who I am", color=C["sand"], target="who", row=0,
                               classes="hero")
                yield Static(f"[b {C['muted']}]Direction[/]", classes="about-h")
                with empty_row(max(1, len(S.DIRECTIONS)), " ".join(["1fr"] * max(1, len(S.DIRECTIONS)))):
                    for d in S.DIRECTIONS:
                        yield Tile(T(clamp(d["summary"], 72)),
                                   title=f"{icon(d['icon'])}  {d['name']}", color=C[d["color"]],
                                   target=f"dir:{d['name']}", row=1, classes="dir")
                with empty_row(2, "3fr 2fr"):
                    yield Tile(Group(group_bars(), T(""), horizon_bar(34)),
                               title=f"{icon('star')}  What matters", color=C["teal"], target="priorities",
                               row=2, classes="wide")
                    yield Tile(Group(timeline(S.CONSTRAINTS, 8, 10, compact=True), T(""),
                                     T(f"[{C['red']}]██[/] [{C['muted']}]applies[/]   "
                                       f"[{C['red']}]━━[/] [{C['muted']}]ongoing[/]")),
                               title=f"{icon('lock')}  Limits", color=C["red"], target="limits", row=2,
                               classes="narrow")
                with empty_row(2, "1fr 1fr"):
                    prefs = "\n".join(f"[b]{t}[/]  {meter(STRENGTH.get(s, 2), 3, C['peach'])}\n"
                                      f"[{C['muted']}]{clamp(d, 60)}[/]" for t, d, s, _ in S.PREFERENCES)
                    yield Tile(T(prefs), title=f"{icon('sliders')}  Preferences", color=C["peach"],
                               target="preferences", row=3, classes="half")
                    rules = "\n".join(f"[{C['orange']}]❯[/] {t}" for t, _ in S.RULES)
                    yield Tile(T(rules), title=f"{icon('cog')}  Assistant", color=C["orange"],
                               target="rules", row=3, classes="half")
                yield Static(f"[{C['faint']}]From the Context section in Notion. Change it there, "
                             f"or ask the assistant.[/]", classes="about-source")
            yield PageView(id="about-page")

    # navigation between cards
    def tiles(self) -> list[Tile]:
        return list(self.query(Tile))

    def move(self, tile: Tile, direction: str) -> None:
        tiles = self.tiles()
        if direction in ("left", "right"):
            row = [t for t in tiles if t.row == tile.row]
            i = row.index(tile) + (-1 if direction == "left" else 1)
            if 0 <= i < len(row):
                row[i].focus()
            elif direction == "left":
                self.app.action_focus_sidebar()
            return
        target_row = tile.row + (-1 if direction == "up" else 1)
        row = [t for t in tiles if t.row == target_row]
        if not row:
            return
        if tile.region.width > 1.5 * max(t.region.width for t in row):
            row[0].focus()   # from a wide card, start at the left of the next row
            return
        cx = tile.region.x + tile.region.width / 2
        min(row, key=lambda t: abs(t.region.x + t.region.width / 2 - cx)).focus()

    async def open(self, target: str, tile: Tile) -> None:
        self._return = tile
        if target.startswith("dir:"):
            widgets = page_direction(target[4:])
        else:
            widgets = {"who": page_who, "priorities": page_priorities, "limits": page_limits,
                       "preferences": page_preferences, "rules": page_rules}[target]()
        page = self.query_one("#about-page", PageView)
        await page.remove_children()
        await page.mount(*widgets)
        page.scroll_home(animate=False)
        self.query_one("#about-views", ContentSwitcher).current = "about-page"
        page.focus()

    def back(self) -> None:
        self.query_one("#about-views", ContentSwitcher).current = "about-overview"
        (self._return or self.tiles()[0]).focus()

    # what the app asks every page
    def focus_target(self) -> Widget:
        if self.query_one("#about-views", ContentSwitcher).current == "about-page":
            return self.query_one("#about-page")
        return self._return or self.tiles()[0]

    def hints(self, focused: Widget | None) -> list[tuple[str, str]]:
        if isinstance(focused, PageView):
            return [("↑↓", "Scroll"), ("Esc", "Back to About me")]
        return [("Arrows", "Move"), ("⏎", "Open"), ("Esc", "Back to tabs")]
