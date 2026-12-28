"""Analysis on Tracking (cross_data.py): different sides of your life together. What belongs to one side only
stays with it: the habits' charts under Habits, the nights' under Sleep, a habit's own when you click it."""
import reflex as rx

from ..layout import card
from ..state import CrossLink, DayCell, DayHead, DayLane, DayStay, HabitsState, Highlight, Mini, PlaceRow, PlaceValue, Stat, YearCell, YearLane, YearStay
from ..theme import C
from .habits import habit_icon
from .screen import averages, extremes, goes_with_phone
from .sleep import day_after, goes_with, head

FIT = "repeat(auto-fit, minmax(min(100%, 400px), 1fr))"
W, GAP = 13, 3            # one week of the year


def highlights() -> rx.Component:
    def one(h: Highlight):
        return card(rx.vstack(
            rx.hstack(rx.text(h.value, size="7", weight="bold", line_height="1", white_space="nowrap", color=h.colour),
                      rx.text(h.head, size="2", color="var(--gray-11)", white_space="nowrap"), align="baseline", spacing="2",
                      row_gap="4px", wrap="wrap"),
            rx.text(h.text, size="2", color="var(--gray-12)", line_height="1.35"), spacing="2"), padding="14px 16px")
    return rx.grid(rx.foreach(HabitsState.highlights, one), width="100%", gap="12px",
                   grid_template_columns="repeat(auto-fit, minmax(150px, 1fr))")


def day_by_day() -> rx.Component:
    """The last four weeks, a column a day: everything that was logged, one line under the other. Tap a day to open it."""
    s = HabitsState
    column = dict(flex="1 1 0", min_width="15px")
    line = dict(spacing="0", gap="3px", width="100%")
    on = lambda c: s.day_iso == c.iso                                      # noqa: E731
    def number(h: DayHead):
        return rx.text(h.number, size="1", line_height="16px", height="16px", white_space="nowrap", text_align="center", cursor="pointer", on_click=s.open_day(h.iso),
                       weight=rx.cond(on(h), "bold", "regular"),
                       color=rx.cond(on(h), "var(--gray-12)", rx.cond(h.weekend, "var(--gray-11)", "var(--gray-9)")), **column)
    def stay(p: DayStay):
        return rx.box(rx.text(p.name, size="1", color="rgba(255,255,255,0.92)", white_space="nowrap", overflow="hidden",
                              text_overflow="ellipsis", line_height="16px", padding="0 5px"),
                      title=p.name, flex=p.days.to_string() + " 1 calc(" + p.days.to_string() + " * 15px + " + (p.days - 1).to_string() + " * 3px)",
                      min_width="0", height="16px", border_radius="4px", background=p.colour)
    def bars(n: DayLane):
        def one(c: DayCell):
            return rx.hstack(rx.box(width="100%", max_width="18px", height=c.height, border_radius="3px 3px 0 0", background=n.colour,
                                    opacity=rx.cond(on(c), "1", "0.65")),
                             height="48px", align="end", justify="center", cursor="pointer", title=c.tip, on_click=s.open_day(c.iso),
                             border_bottom=f"1px solid {C['line']}", **column)
        return rx.hstack(rx.foreach(n.cells, one), **line)
    def squares(n: DayLane):
        return rx.hstack(rx.foreach(n.cells, lambda c: rx.box(height="13px", border_radius="3px", background=c.colour, cursor="pointer", title=c.tip,
                                                              on_click=s.open_day(c.iso), _hover={"outline": f"1px solid {C['muted']}"}, **column)), **line)
    name = lambda text, tall, **more: rx.text(text, size="1", color="var(--gray-11)", line_height=tall, height=tall, white_space="nowrap",   # noqa: E731
                                              overflow="hidden", text_overflow="ellipsis", max_width="112px", **more)
    names = rx.vstack(rx.box(height="16px"), name("Where", "16px"), rx.foreach(s.days_bars, lambda n: name(n.label, "48px", padding_top="16px")),
                      rx.foreach(s.days_rows, lambda n: name(n.label, "13px")), spacing="0", gap="6px", flex_shrink="0")
    lines = rx.vstack(rx.hstack(rx.foreach(s.days_heads, number), **line), rx.hstack(rx.foreach(s.days_places, stay), **line),
                      rx.foreach(s.days_bars, bars), rx.foreach(s.days_rows, squares), spacing="0", gap="6px", width="100%", min_width="501px", dir="ltr")
    return card(rx.vstack(
        head("Day by day", "last 4 weeks, tap a day"),
        rx.hstack(names, rx.box(lines, overflow_x="auto", dir="rtl", flex="1", min_width="0", padding_bottom="6px", class_name="pa-scroll"),
                  spacing="3", width="100%", align="start"),
        spacing="4", width="100%"), width="100%")


def year() -> rx.Component:
    """The whole year: a column a week, a line for each side of your life. Tap a week to read it."""
    s = HabitsState
    height = f"{W}px"
    wide = lambda n: f"calc({n} * {W + GAP}px - {GAP}px)"                 # noqa: E731
    def month(w: Stat):
        return rx.box(rx.text(w.label, size="1", color="var(--gray-10)", white_space="nowrap", line_height="14px"), height="18px",
                      width=height, flex_shrink="0", border_bottom="2px solid", overflow="visible",
                      border_color=rx.cond(s.week_iso == w.value, "var(--gray-12)", "transparent"))
    def stay(p: YearStay):
        return rx.box(rx.text(p.name, size="1", color="rgba(255,255,255,0.92)", white_space="nowrap", overflow="hidden",
                              text_overflow="ellipsis", line_height="16px", padding="0 5px", width="max-content",
                              max_width="100%", position="sticky", left="0"),
                      title=p.name, width=wide(p.weeks), height="16px", flex_shrink="0", border_radius="4px", background=p.colour)
    def cell(c: YearCell):
        return rx.box(width=height, height=height, flex_shrink="0", border_radius="3px", background=c.colour, cursor="pointer",
                      _hover={"outline": f"1px solid {C['muted']}"}, on_click=s.pick_week(c.iso))
    def lane(n: YearLane):
        return rx.hstack(rx.foreach(n.cells, cell), spacing="0", gap=f"{GAP}px")
    names = rx.vstack(
        rx.box(height="18px"), rx.text("Where", size="1", color="var(--gray-10)", line_height="16px"),
        rx.foreach(s.year_lanes, lambda n: rx.text(n.label, size="1", color="var(--gray-11)", line_height=height, white_space="nowrap")),
        spacing="0", gap="5px", flex_shrink="0")
    lines = rx.vstack(
        rx.hstack(rx.foreach(s.year_weeks, month), spacing="0", gap=f"{GAP}px"),
        rx.hstack(rx.foreach(s.year_places, stay), spacing="0", gap=f"{GAP}px"),
        rx.foreach(s.year_lanes, lane), spacing="0", gap="5px", direction="column", width="max-content", dir="ltr")
    def did(m: Mini):
        return rx.hstack(habit_icon(m, 13), rx.text(m.name, size="2"), rx.text(m.big, size="1", color="var(--gray-10)"),
                         align="center", spacing="2", cursor=rx.cond(m.slug != "", "pointer", "default"),
                         on_click=s.select_if(m.slug))
    def film(t):
        return rx.hstack(rx.text("🎬", size="1"), rx.text(t, size="2"), align="center", spacing="2")
    detail = rx.vstack(
        rx.hstack(rx.text(s.week_title, size="2", weight="bold", white_space="nowrap"),
                  rx.cond(s.week_place != "", rx.text(s.week_place, size="2", color="var(--gray-11)")),
                  rx.text(s.week_known, size="1", color="var(--gray-9)", white_space="nowrap"),
                  align="baseline", spacing="3", wrap="wrap", row_gap="2px"),
        rx.cond((s.week_did.length() > 0) | (s.week_films.length() > 0),
                rx.hstack(rx.foreach(s.week_did, did), rx.foreach(s.week_films, film), wrap="wrap", spacing="4", row_gap="6px"),
                rx.text("Nothing logged", size="2", color="var(--gray-9)")),
        rx.cond(s.week_numbers != "", rx.text(s.week_numbers, size="1", color="var(--gray-10)")),
        spacing="2", width="100%", padding_top="12px", border_top=f"1px solid {C['line']}")
    return card(rx.vstack(
        head("Your year, side by side", "tap a week"),
        rx.hstack(names, rx.box(lines, overflow_x="auto", dir="rtl", flex="1", min_width="0", padding_bottom="6px",
                                class_name="pa-scroll"), spacing="3", width="100%", align="start"),
        detail, spacing="4", width="100%"), width="100%")


def bar(share, colour, text, strong: bool) -> rx.Component:
    return rx.hstack(
        rx.box(rx.box(height="7px", width=share, min_width="2px", background=colour, border_radius="3px"), flex="1",
               background="var(--gray-a3)", border_radius="3px"),
        rx.text(text, size="1", width="34px", text_align="right", weight="medium" if strong else "regular",
                color="var(--gray-12)" if strong else "var(--gray-10)"),
        align="center", spacing="2", width="100%")


def link_row(x: CrossLink, feeling: bool = False) -> rx.Component:
    name = lambda m: rx.hstack(habit_icon(m, 15), rx.text(m.name, size="2", line_height="1.2"), align="center",            # noqa: E731
                               spacing="1", cursor=rx.cond(m.slug != "", "pointer", "default"),
                               on_click=HabitsState.select_if(m.slug))
    return rx.vstack(
        rx.hstack(name(x.a), rx.icon("arrow-right", size=13, color="var(--gray-9)", flex_shrink="0"),
                  rx.text(x.label, size="2") if feeling else name(x.b), rx.spacer(),
                  rx.text(x.times, size="2", weight="bold", white_space="nowrap", color="var(--gray-12)"),
                  align="center", spacing="2", width="100%"),
        bar(x.on, C["green"] if feeling else x.b.colour, x.on, True), bar(x.off, C["faint"], x.off, False),
        spacing="1", width="100%", title=x.days.to_string() + " days with it")


def links(title: str, note: str, rows, feeling: bool = False) -> rx.Component:
    return card(rx.vstack(
        head(title, note), rx.foreach(rows, lambda x: link_row(x, feeling)),
        spacing="4", width="100%"), height="100%")


def by_place() -> rx.Component:
    """Days a week of everything, in each place you logged for at least two weeks."""
    s = HabitsState
    def value(v: PlaceValue):
        return rx.hstack(rx.text(v.text, size="2", width="34px", weight=rx.cond(v.best, "bold", "regular"), white_space="nowrap",
                                 color=rx.cond(v.best, "var(--gray-12)", "var(--gray-10)")),
                         rx.box(rx.box(height="7px", width=v.width, background=rx.cond(v.best, C["azure"], C["faint"]), border_radius="3px"),
                                flex="1", min_width="0"),
                         align="center", spacing="2", width="100%")
    def row(r: PlaceRow):
        return rx.fragment(
            rx.hstack(habit_icon(r.what, 15), rx.text(r.what.name, size="2", line_height="1.2"), align="center", spacing="2"),
            rx.foreach(r.cells, value))
    return card(rx.vstack(
        head("Life by place", "days a week"),
        rx.grid(rx.box(),
                rx.foreach(s.place_heads, lambda c: rx.vstack(rx.text(c.value, size="2", weight="bold", line_height="1.1"),
                                                              rx.text(c.label, size="1", color="var(--gray-9)"), spacing="0")),
                rx.foreach(s.place_rows, row),
                grid_template_columns="minmax(0, 1.3fr) repeat(" + s.place_heads.length().to_string() + ", minmax(0, 1fr))",
                gap="11px 14px", width="100%", align_items="center"),
        rx.text("Each habit counts from the first time you logged it.", size="1", color="var(--gray-9)"),
        spacing="4", width="100%"), height="100%")


def analysis_view() -> rx.Component:
    s = HabitsState
    two = dict(grid_template_columns=FIT, gap="var(--space-4)", width="100%")
    return rx.vstack(
        rx.cond(s.highlights.length() > 0, highlights()),
        rx.cond(s.days_rows.length() > 0, day_by_day()),
        rx.cond(s.year_weeks.length() > 0, year()),
        rx.grid(rx.cond(s.screen_light.length() > 0, extremes()),
                rx.cond((s.screen_places.length() > 0) | (s.screen_kinds.length() > 0) | (s.screen_split != ""), averages()),
                rx.cond(s.links_same.length() > 0, links("On the same day", "with it, and other days", s.links_same)),
                rx.cond(s.place_rows.length() > 0, by_place()),
                rx.cond(s.links_after.length() > 0, links("The day after", "after it, and other days", s.links_after)),
                rx.cond(s.sleep_effects.length() > 0, goes_with()),
                rx.cond(s.sleep_after.length() > 0, day_after()),
                rx.cond(s.screen_habits.length() > 0, goes_with_phone()),
                rx.cond(s.links_feel.length() > 0, links("What good days have in common", "with it, and other days", s.links_feel, True)),
                **two),
        rx.vstack(
            rx.text("Only logged days count. Same day and the day after: compared within the same month, and shown only when chance "
                    "is unlikely. The nights and the days after them are still few, so take those as hints. Things that happen "
                    "together don't have to cause each other.", size="1", color="var(--gray-9)"),
            rx.cond(s.screen_waiting != "", rx.text(s.screen_waiting, size="1", color="var(--gray-9)")),
            rx.cond(s.links_feel.length() == 0,
                    rx.text("What good days have in common shows up here once more days are rated: " + s.rated_days.to_string()
                            + " so far.", size="1", color="var(--gray-9)")),
            spacing="1"),
        spacing="4", width="100%")
