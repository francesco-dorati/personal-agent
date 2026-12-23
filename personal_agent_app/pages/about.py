"""About me: an overview of what the assistant knows about you, and a page for each part.
Everything comes from AboutState (your Profile, Direction pages, Priorities, Constraints,
Preferences and Operating Rules once fetched; an invented person until then)."""
import reflex as rx

from ..layout import card, frame, sample_badge
from ..state import (AboutState, Chip, Direction, Item, KeyValue, Language, Limit, NowItem, Preference,
                     PriorityGroup, Rule, Section)
from ..theme import C, TAB, soft

SAND = C["sand"]
SECTION_COLOUR = {"who": SAND, "priorities": C["teal"], "limits": C["red"], "preferences": C["peach"],
                  "rules": C["orange"]}


# ── pieces ─────────────────────────────────────────────────────────────────

def label(text: str) -> rx.Component:
    return rx.text(text, size="2", weight="bold", color="var(--gray-10)")


def tile(href: str, colour, *children, **props) -> rx.Component:
    """A card you can open."""
    return rx.link(
        card(*children, height="100%", border_top="3px solid", border_top_color=colour,
             _hover={"background": "#353532", "border_color": colour}, transition="all 120ms", **props),
        href=href, underline="none", height="100%", width="100%", display="block",
        color="var(--gray-12)", _hover={"color": "var(--gray-12)"}, _focus={"color": "var(--gray-12)"})


def tile_head(icon, colour, title, right=None) -> rx.Component:
    return rx.hstack(rx.icon(icon, size=16, color=colour), rx.text(title, size="3", weight="bold"),
                     rx.spacer(), right if right is not None else rx.icon("chevron-right", size=16, color="var(--gray-9)"),
                     align="center", spacing="2", width="100%")


def dots(n, total: int, colour: str) -> rx.Component:
    return rx.hstack(*[rx.box(width="8px", height="8px", border_radius="50%",
                              background=rx.cond(n > i, colour, "var(--gray-6)")) for i in range(total)],
                     spacing="1", align="center")


def chip(c: Chip) -> rx.Component:
    return rx.hstack(rx.icon(c.icon, size=14, color=SAND), rx.text(c.text, size="2"),
                     align="center", spacing="2", padding="5px 10px", border_radius="999px",
                     background=soft(SAND, "1a"), border=f"1px solid {soft(SAND, '33')}")


def header(title: str, colour: str, icon: str, subtitle) -> rx.Component:
    """Detail pages: back to About me, then the title."""
    return rx.vstack(
        rx.link(rx.hstack(rx.icon("arrow-left", size=14), rx.text("About me", size="2"), spacing="1", align="center"),
                href="/about", id="pa-back", color="var(--gray-11)", underline="none", _hover={"color": SAND}),
        rx.hstack(
            rx.center(rx.icon(icon, size=20, color=colour), width="40px", height="40px", flex_shrink="0",
                      border_radius="var(--radius-3)", background=soft(colour, "1f")),
            rx.vstack(rx.heading(title, size="7", weight="bold"),
                      rx.text(subtitle, size="2", color="var(--gray-11)"), spacing="1"),
            rx.spacer(), rx.cond(AboutState.sample, sample_badge()),
            spacing="4", align="center", width="100%"),
        spacing="3", width="100%")


def bullet_item(i: Item, colour) -> rx.Component:
    return rx.match(
        i.kind,
        ("b", rx.hstack(rx.box(width="6px", height="6px", border_radius="50%", background=colour,
                               margin_top="8px", flex_shrink="0"),
                        rx.text(i.text, size="3"), spacing="3", align="start")),
        ("s", rx.hstack(rx.box(width="5px", height="5px", border_radius="50%", border=f"1px solid {C['muted']}",
                               margin_top="8px", flex_shrink="0"),
                        rx.text(i.text, size="2", color="var(--gray-11)"), spacing="3", align="start",
                        padding_left="20px")),
        rx.text(i.text, size="3", color="var(--gray-12)"),
    )


# ── overview ───────────────────────────────────────────────────────────────

def direction_tile(d: Direction) -> rx.Component:
    return tile("/about/direction/" + d.key, d.colour,
                rx.vstack(
                    rx.hstack(rx.match(d.icon,
                                       ("heart", rx.icon("heart", size=16, color=d.colour)),
                                       ("briefcase", rx.icon("briefcase", size=16, color=d.colour)),
                                       ("graduation-cap", rx.icon("graduation-cap", size=16, color=d.colour)),
                                       rx.icon("wallet", size=16, color=d.colour)),
                              rx.text(d.name, size="3", weight="bold"), rx.spacer(),
                              rx.icon("chevron-right", size=16, color="var(--gray-9)"), align="center", spacing="2",
                              width="100%"),
                    rx.text(d.summary, size="2", color=rx.cond(d.found, "var(--gray-11)", "var(--gray-9)")),
                    rx.spacer(),
                    rx.text(d.count, size="1", color="var(--gray-9)"),
                    spacing="2", height="100%", min_height="150px"))


def horizon_bar() -> rx.Component:
    return rx.vstack(
        rx.hstack(rx.foreach(AboutState.horizons, lambda h: rx.box(height="10px", width=h.width, background=h.colour)),
                  spacing="0", width="100%", border_radius="5px", overflow="hidden", background="var(--gray-5)"),
        rx.hstack(rx.foreach(AboutState.horizons, lambda h: rx.hstack(
            rx.box(width="9px", height="9px", border_radius="2px", background=h.colour),
            rx.text(h.name + " " + h.count.to_string(), size="1", color="var(--gray-11)"),
            spacing="1", align="center")), spacing="4", wrap="wrap"),
        spacing="2", width="100%")


def group_line(g: PriorityGroup) -> rx.Component:
    return rx.hstack(
        rx.text(g.group, size="2", weight="medium", color=g.colour, width="100px", flex_shrink="0"),
        rx.text(g.top, size="2", color="var(--gray-12)", flex="1", white_space="nowrap", overflow="hidden",
                text_overflow="ellipsis"),
        rx.text("+" + (g.count - 1).to_string(), size="1", color="var(--gray-9)",
                visibility=rx.cond(g.count > 1, "visible", "hidden")),
        align="center", spacing="3", width="100%")


def timeline(limit_rows, months, compact: bool) -> rx.Component:
    cell_w = "1fr"
    head = rx.grid(rx.box(),
                   rx.foreach(months[:8] if compact else months, lambda m, i: rx.text(m if not compact else m[0], size="1", text_align="center",
                                                           color=rx.cond(i == 0, "var(--gray-12)", "var(--gray-9)"),
                                                           weight=rx.cond(i == 0, "bold", "regular"))),
                   grid_template_columns=f"{'96px' if compact else '170px'} repeat({8 if compact else 12}, {cell_w})",
                   gap="3px", width="100%", align_items="center")

    def lrow(lim: Limit):
        return rx.grid(
            rx.text(lim.title, size="2", weight="medium", white_space="nowrap", overflow="hidden",
                    text_overflow="ellipsis"),
            rx.foreach(lim.cells[: 8 if compact else 12], lambda c: rx.box(
                height=rx.cond(c.state == "ongoing", "4px", "14px"),
                border_radius=rx.cond(c.state == "ongoing", "2px", "3px"),
                background=c.colour, align_self="center")),
            grid_template_columns=f"{'96px' if compact else '170px'} repeat({8 if compact else 12}, {cell_w})",
            gap="3px", width="100%", align_items="center", min_height="22px")
    return rx.vstack(head, rx.foreach(limit_rows, lrow), spacing="2", width="100%")


def overview() -> rx.Component:
    p = AboutState
    hero = tile("/about/who", SAND, rx.vstack(
        rx.hstack(rx.icon("user-round", size=16, color=SAND), rx.text("Who I am", size="2", weight="bold", color=SAND),
                  rx.spacer(), rx.icon("chevron-right", size=16, color="var(--gray-9)"), width="100%", align="center"),
        rx.heading(p.person, size="8", weight="bold"),
        rx.text(p.tagline, size="3", color="var(--gray-11)"),
        rx.hstack(rx.foreach(p.chips, chip), spacing="2", wrap="wrap", padding_top="6px"),
        spacing="2"), padding="22px 24px")
    matters = tile("/about/priorities", C["teal"], rx.vstack(
        tile_head("star", C["teal"], "What matters"),
        rx.text(p.priorities_total.to_string() + " priorities, by time horizon and group", size="2",
                color="var(--gray-11)"),
        horizon_bar(),
        rx.vstack(rx.foreach(p.groups, group_line), spacing="2", width="100%", padding_top="6px"),
        spacing="3"))
    limits = tile("/about/limits", C["red"], rx.vstack(
        tile_head("lock", C["red"], "Limits"),
        rx.text("Every plan has to respect these", size="2", color="var(--gray-11)"),
        timeline(p.limits, p.months, compact=True),
        spacing="3"))
    prefs = tile("/about/preferences", C["peach"], rx.vstack(
        tile_head("sliders-horizontal", C["peach"], "Preferences"),
        rx.foreach(p.preferences[:4], lambda x: rx.hstack(
            dots(x.dots, 3, C["peach"]), rx.text(x.title, size="2"), spacing="3", align="center")),
        spacing="3"))
    rules = tile("/about/rules", C["orange"], rx.vstack(
        tile_head("bot", C["orange"], "Assistant"),
        rx.foreach(p.rules[:4], lambda r: rx.hstack(
            rx.text("❯", size="2", color=C["orange"]), rx.text(r.title, size="2"), spacing="2", align="center")),
        spacing="3"))
    tab = TAB["about"]
    return frame(
        "about",
        rx.link(rx.hstack(rx.icon("arrow-left", size=14), rx.text("Direction", size="2"), spacing="1", align="center"),
                href="/direction", id="pa-back", color="var(--gray-11)", underline="none", _hover={"color": SAND}),
        rx.hstack(
            rx.center(rx.icon(tab.icon, size=20, color=tab.color), width="40px", height="40px", flex_shrink="0",
                      border_radius="var(--radius-3)", background=soft(tab.color, "1f")),
            rx.vstack(rx.heading("About me", size="7", weight="bold"),
                      rx.text("What the assistant knows about you. Open any card for the details.",
                              size="2", color="var(--gray-11)"), spacing="1"),
            rx.spacer(), rx.cond(p.sample, sample_badge()),
            spacing="4", align="center", width="100%"),
        hero,
        label("Direction"),
        rx.grid(rx.foreach(p.directions, direction_tile), columns=rx.breakpoints(initial="2", lg="4"),
                spacing="4", width="100%"),
        rx.grid(matters, limits, grid_template_columns=rx.breakpoints(initial="1fr", md="3fr 2fr"),
                gap="var(--space-4)", width="100%"),
        rx.grid(prefs, rules, columns=rx.breakpoints(initial="1", md="2"), spacing="4", width="100%"),
        rx.cond(p.missing_pages.length() > 0,
                rx.text("Not found in your workspace: " + p.missing_pages.join(", "), size="1", color="var(--amber-11)")),
        rx.text("From your Profile and Direction pages, Priorities, Constraints, Preferences and Operating Rules.",
                size="1", color=C["faint"]),
    )


# ── detail pages ───────────────────────────────────────────────────────────

def who() -> rx.Component:
    p = AboutState

    def kv(i: KeyValue):
        return rx.hstack(rx.text(i.key, size="2", color="var(--gray-10)", width="110px", flex_shrink="0",
                                 display=rx.cond(i.key == "", "none", "block")),
                         rx.text(i.value, size="3"), spacing="3", align="start")

    def lang(l: Language):
        return rx.hstack(rx.text(l.name, size="3", width="110px"), dots(l.dots, 5, SAND),
                         rx.text(l.level, size="2", color="var(--gray-10)"), spacing="3", align="center")

    def now(n: NowItem):
        return card(rx.vstack(
            rx.hstack(rx.match(n.icon, ("map-pin", rx.icon("map-pin", size=16, color=SAND)),
                               ("graduation-cap", rx.icon("graduation-cap", size=16, color=SAND)),
                               rx.icon("flask-conical", size=16, color=SAND)),
                      rx.text("Right now", size="2", weight="bold", color=SAND), spacing="2", align="center"),
            rx.text(n.title, size="3", weight="medium"),
            rx.cond(n.sub != "", rx.text(n.sub, size="2", color="var(--gray-11)")),
            spacing="2"), height="100%")

    return frame(
        "about",
        header("Who I am", SAND, "user-round", p.tagline),
        card(rx.vstack(rx.heading(p.person, size="8", weight="bold"),
                       rx.hstack(rx.foreach(p.chips, chip), spacing="2", wrap="wrap"), spacing="3"),
             padding="22px 24px", width="100%"),
        rx.grid(
            card(rx.vstack(rx.text("Identity", size="3", weight="bold"), rx.foreach(p.identity, kv), spacing="3"),
                 height="100%"),
            card(rx.vstack(rx.text("Languages", size="3", weight="bold"), rx.foreach(p.languages, lang),
                           rx.cond(p.languages.length() == 0, rx.text("None listed", size="2", color="var(--gray-10)")),
                           spacing="3"), height="100%"),
            columns=rx.breakpoints(initial="1", md="2"), spacing="4", width="100%"),
        rx.grid(rx.foreach(p.now, now), columns=rx.breakpoints(initial="1", md="3"), spacing="4", width="100%"),
    )


def direction_page(key: str):
    def page() -> rx.Component:
        d = AboutState.current

        def section(s: Section):
            return card(rx.vstack(
                rx.text(s.heading, size="3", weight="bold", color=d.colour),
                rx.foreach(s.bullets, lambda i: bullet_item(i, d.colour)),
                spacing="3"), height="100%")

        return frame(
            "about",
            header(f"{key.title()} direction", next(c for l, k, c, _ in _DIRS if k == key),
                   next(i for l, k, _, i in _DIRS if k == key), d.summary),
            rx.cond(d.found,
                    rx.grid(rx.foreach(d.sections, section), columns=rx.breakpoints(initial="1", md="2"),
                            spacing="4", width="100%"),
                    card(rx.text(f"There's no “{key.title()} Direction” page in your workspace yet.", size="3",
                                 color="var(--gray-11)"), width="100%")),
            rx.hstack(*[rx.link(rx.badge(label_, color_scheme="gray", variant="soft", radius="full", size="2"),
                                href=f"/about/direction/{k}", underline="none")
                        for label_, k, _, _ in _DIRS if k != key], spacing="2"),
        )
    page.__name__ = f"direction_{key}"
    return page


MATRIX = rx.breakpoints(initial="84px repeat(3, minmax(0, 1fr))", sm="120px repeat(3, 1fr)")


def priorities() -> rx.Component:
    p = AboutState

    def matrix_row(g: PriorityGroup):
        return rx.grid(
            rx.text(g.group, size="2", weight="bold", color=g.colour),
            rx.foreach(g.cells, lambda col: rx.vstack(
                rx.foreach(col, lambda c: rx.hstack(rx.text(c.rank, size="1", weight="bold", color=g.colour),
                                                    rx.text(c.title, size="2"), spacing="2", align="start")),
                rx.cond(col.length() == 0, rx.text("·", size="2", color="var(--gray-8)")),
                spacing="1")),
            grid_template_columns=MATRIX, gap="12px", width="100%", padding_y="10px",
            border_top=f"1px solid {C['line']}")

    def group_card(g: PriorityGroup):
        return card(rx.vstack(
            rx.hstack(rx.box(width="8px", height="8px", border_radius="50%", background=g.colour),
                      rx.text(g.group, size="3", weight="bold"), spacing="2", align="center"),
            rx.foreach(g.bullets, lambda i: rx.hstack(
                rx.text(i.rank, size="3", weight="bold", color=g.colour, width="18px", flex_shrink="0"),
                rx.vstack(rx.hstack(rx.text(i.title, size="3", weight="medium"),
                                    rx.badge(i.horizon, color_scheme="gray", variant="soft", radius="full"),
                                    spacing="2", align="center", wrap="wrap"),
                          rx.text(i.desc, size="2", color="var(--gray-11)"), spacing="1"),
                spacing="3", align="start")),
            spacing="3"), height="100%")

    return frame(
        "about",
        header("What matters", C["teal"], "star",
               p.priorities_total.to_string() + " priorities guide choices when things compete. Ranked within each group."),
        card(rx.vstack(
            rx.text("By group and time horizon", size="3", weight="bold"),
            horizon_bar(),
            rx.grid(rx.box(), *[rx.text(n, size="2", weight="bold", color=c) for n, c in
                                [("Short-term", C["amber"]), ("Medium-term", C["teal"]), ("Long-term", C["azure"])]],
                    grid_template_columns=MATRIX, gap="12px", width="100%", padding_top="8px"),
            rx.foreach(p.groups, matrix_row),
            spacing="3"), width="100%"),
        rx.grid(rx.foreach(p.groups, group_card), columns=rx.breakpoints(initial="1", md="2"), spacing="4",
                width="100%"),
    )


def limits() -> rx.Component:
    p = AboutState

    def limit_card(l: Limit):
        def line(k, v):
            return rx.cond(v != "", rx.hstack(rx.text(k, size="2", color="var(--gray-10)", width="90px", flex_shrink="0"),
                                              rx.text(v, size="2"), spacing="3", align="start"))
        return card(rx.vstack(
            rx.hstack(rx.text(l.title, size="3", weight="bold"), rx.spacer(),
                      rx.badge(l.hardness, color_scheme=rx.cond(l.hardness == "Hard", "red", "amber"), variant="soft",
                               radius="full"), width="100%", align="center"),
            rx.text(l.text, size="3"),
            line("When", l.when), line("Applies to", l.applies), line("Unless", l.unless),
            spacing="3"), height="100%")

    return frame(
        "about",
        header("Limits", C["red"], "lock", "Hard limits every plan has to respect, and softer ones."),
        card(rx.vstack(rx.text("The months ahead", size="3", weight="bold"),
                       rx.box(timeline(p.limits, p.months, compact=False), class_name="pa-wide", width="100%"),
                       rx.box(timeline(p.limits, p.months, compact=True), class_name="pa-phone", width="100%"),
                       rx.text("A bar where a limit applies; a thin line when it always does.", size="1",
                               color="var(--gray-10)"),
                       spacing="3"), width="100%"),
        rx.grid(rx.foreach(p.limits, limit_card), columns=rx.breakpoints(initial="1", md="2"), spacing="4",
                width="100%"),
    )


def preferences() -> rx.Component:
    def pref(x: Preference):
        return card(rx.vstack(
            rx.text(x.title, size="3", weight="bold"),
            rx.hstack(dots(x.dots, 3, C["peach"]), rx.text(x.strength, size="2", color="var(--gray-10)"),
                      spacing="2", align="center"),
            rx.text(x.desc, size="3"),
            rx.cond(x.applies != "", rx.text("Applies to: " + x.applies, size="2", color="var(--gray-10)")),
            spacing="2"), height="100%")
    return frame(
        "about",
        header("Preferences", C["peach"], "sliders-horizontal", "Tastes and leanings: they guide choices, they don't oblige."),
        rx.grid(rx.foreach(AboutState.preferences, pref), columns=rx.breakpoints(initial="1", md="2"), spacing="4",
                width="100%"),
    )


def rules() -> rx.Component:
    def rule(r: Rule):
        return card(rx.vstack(rx.hstack(rx.text("❯", size="3", color=C["orange"]), rx.text(r.title, size="3", weight="bold"),
                                        spacing="2", align="center"),
                              rx.text(r.desc, size="3", color="var(--gray-11)"), spacing="2"), height="100%")
    return frame(
        "about",
        header("Assistant", C["orange"], "bot", "How the assistant should behave with you."),
        rx.grid(rx.foreach(AboutState.rules, rule), columns=rx.breakpoints(initial="1", md="2"), spacing="4",
                width="100%"),
    )


from ..about_data import DIRECTIONS as _DIRS  # noqa: E402

DIRECTION_KEYS = [k for _, k, _, _ in _DIRS]
