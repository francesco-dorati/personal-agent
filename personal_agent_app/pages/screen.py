"""Tracking's Screen time view: the chosen day, the two weeks around it, and what the days say on their own.
How it goes with the rest is in Analysis (goes_with_phone, extremes, averages)."""
import reflex as rx

from ..layout import card
from ..screen_data import CATEGORIES, COLOUR
from ..state import HabitsState, ScreenApp, ScreenDay, ScreenHabit, ScreenKind, SleepNight, SleepShift, SleepStage, Stat
from ..theme import C
from .habits import TICK, habit_icon
from .sleep import FIT, head, hours_bars

small = lambda text, **more: rx.text(text, size="1", **{"color": "var(--gray-10)", **more})            # noqa: E731


def dot(colour) -> rx.Component:
    return rx.box(width="8px", height="8px", border_radius="50%", background=colour, flex_shrink="0")


# ── one day ────────────────────────────────────────────────────────────────

def one_day() -> rx.Component:
    """How long, against your usual, and the categories as one bar."""
    s = HabitsState
    def part(x: SleepStage):
        return rx.box(height="12px", width=x.share, min_width="3px", background=x.colour, border_radius="3px", title=x.label + " " + x.value)
    def name(x: SleepStage):
        return rx.hstack(dot(x.colour), small(x.label), small(x.value, weight="medium", color="var(--gray-12)"), align="center", spacing="1")
    return rx.vstack(
        rx.hstack(rx.text(s.screen_value, size="8", weight="bold", line_height="1"),
                  rx.text(s.screen_against, size="3", color="var(--gray-11)", white_space="nowrap"), align="baseline", spacing="3", wrap="wrap"),
        rx.hstack(rx.foreach(s.screen_parts, part), spacing="0", gap="2px", width="100%"),
        rx.hstack(rx.foreach(s.screen_parts, name), wrap="wrap", spacing="3", row_gap="4px"),
        spacing="3", width="100%")


def two_weeks() -> rx.Component:
    """One bar a day; click one to see it."""
    s = HabitsState
    def day(n: SleepNight):
        return rx.vstack(
            rx.hstack(rx.cond(n.shown, rx.box(width="min(18px, 70%)", height=n.level, min_height="3px", border_radius="4px 4px 0 0",
                                              background=COLOUR, opacity=rx.cond(n.chosen, "1", "0.5"))),
                      height="120px", width="100%", align="end", justify="center", border_bottom=f"1px solid {C['line']}"),
            small(n.letter, color="var(--gray-9)", line_height="1"),
            small(n.number, line_height="1", weight=rx.cond(n.chosen, "bold", "regular"),
                  color=rx.cond(n.chosen, "var(--gray-12)", "var(--gray-10)")),
            align="center", spacing="1", flex="1", min_width="0", cursor="pointer", title=n.tip, border_radius="4px",
            _hover={"background": "var(--gray-a3)"}, on_click=s.open_day(n.iso))
    return rx.hstack(rx.foreach(s.screen_days, day), spacing="0", width="100%")


def day_card() -> rx.Component:
    s = HabitsState
    return card(rx.vstack(
        rx.text(s.screen_title, size="3", weight="bold"),
        rx.grid(rx.cond(s.screen_has, one_day(), rx.text(s.screen_missing, size="2", color="var(--gray-9)")), two_weeks(),
                grid_template_columns=rx.breakpoints(initial="minmax(0, 1fr)", md="minmax(0, 1fr) minmax(0, 1fr)"),
                gap="var(--space-6)", width="100%"),
        spacing="4", width="100%"), width="100%")


# ── apps ───────────────────────────────────────────────────────────────────

def kind_menu(a: ScreenApp) -> rx.Component:
    """The app's category; tap it to say another."""
    return rx.menu.root(
        rx.menu.trigger(rx.hstack(dot(a.colour), small(a.category, white_space="nowrap"), align="center", spacing="1", cursor="pointer",
                                  role="button", custom_attrs={"aria-label": "Change the category"}, _hover={"opacity": "0.75"})),
        rx.menu.content(*[rx.menu.item(rx.hstack(dot(colour), rx.text(name), align="center", spacing="2"),
                                       on_select=HabitsState.set_app_category(a.name, name)) for name, colour in CATEGORIES], size="1"))


def app_row(a: ScreenApp) -> rx.Component:
    return rx.vstack(
        rx.hstack(rx.text(a.name, size="2", line_height="1.2", overflow="hidden", text_overflow="ellipsis", white_space="nowrap", min_width="0"),
                  kind_menu(a), rx.spacer(), rx.text(a.value, size="2", weight="medium", white_space="nowrap"),
                  align="center", spacing="3", width="100%"),
        rx.box(rx.box(height="6px", width=a.width, min_width="2px", background=a.colour, border_radius="3px"), width="100%",
               background="var(--gray-a3)", border_radius="3px"),
        spacing="1", width="100%")


def apps(title, note: str, rows) -> rx.Component:
    return card(rx.vstack(head(title, note), rx.foreach(rows, app_row), spacing="3", width="100%"), height="100%")


# ── all the days ───────────────────────────────────────────────────────────

def numbers() -> rx.Component:
    def one(x: Stat):
        return card(rx.vstack(rx.text(x.value, size="6", weight="bold", line_height="1", white_space="nowrap"), small(x.label),
                              spacing="2"), padding="14px 16px")
    return rx.grid(rx.foreach(HabitsState.screen_numbers, one), width="100%", gap="var(--space-4)",
                   grid_template_columns="repeat(auto-fit, minmax(140px, 1fr))")


def week_by_week() -> rx.Component:
    s = HabitsState
    return card(rx.vstack(
        head("Week by week", "hours a day"),
        rx.recharts.bar_chart(
            rx.foreach(s.screen_series, lambda c: rx.recharts.bar(data_key=c["name"], name=c["name"], stack_id="a", fill=c["colour"],
                                                                 stroke=C["box"], stroke_width=1, max_bar_size=28)),
            rx.recharts.x_axis(data_key="week", tick=TICK, axis_line=False, tick_line=False),
            rx.recharts.y_axis(hide=True),
            rx.recharts.graphing_tooltip(cursor={"fill": "rgba(255,255,255,0.04)"}),
            data=s.screen_weeks, width="100%", height=200, bar_category_gap="22%"),
        rx.hstack(rx.foreach(s.screen_series, lambda c: rx.hstack(dot(c["colour"]), small(c["name"]), align="center", spacing="1")),
                  wrap="wrap", spacing="3", row_gap="4px"),
        spacing="3", width="100%"), height="100%")


def screen_view() -> rx.Component:
    s = HabitsState
    return rx.vstack(
        day_card(),
        rx.grid(rx.cond(s.screen_apps.length() > 0, apps("Apps", "tap a category to change it", s.screen_apps)),
                rx.cond(s.screen_most.length() > 0, apps("Most used", "a day, last 4 weeks", s.screen_most)),
                grid_template_columns=FIT, gap="var(--space-4)", width="100%"),
        numbers(),
        rx.grid(rx.cond(s.screen_weeks.length() > 0, week_by_week()),
                rx.cond(s.screen_weekdays.length() > 0, hours_bars("By weekday", "average hours", s.screen_weekdays, "day", COLOUR)),
                grid_template_columns=FIT, gap="var(--space-4)", width="100%"),
        spacing="4", width="100%")


# ── in Analysis ────────────────────────────────────────────────────────────

def shift(x: SleepShift) -> rx.Component:
    side = lambda width, **at: rx.box(rx.box(height="6px", width=width, background=COLOUR, border_radius="3px", **at), flex="1")   # noqa: E731
    return rx.vstack(
        small(rx.cond(x.text == "", "–", x.text), white_space="nowrap",
              color=rx.cond((x.text == "") | (x.text == "same"), "var(--gray-9)", "var(--gray-12)")),
        rx.hstack(side(x.left, margin_left="auto"), rx.box(width="1px", height="12px", background=C["faint"]), side(x.right),
                  spacing="0", align="center", width="100%"),
        spacing="1", width="100%", align="center")


def goes_with_phone() -> rx.Component:
    """The phone on days with each habit, against the others in the same place. Only where chance is unlikely."""
    def row(h: ScreenHabit) -> rx.Component:
        return rx.fragment(
            rx.box(rx.hstack(habit_icon(h, 16), rx.vstack(rx.text(h.name, size="2", line_height="1.2"),
                                                         small(h.days.to_string() + " days", color="var(--gray-9)", line_height="1.2"),
                                                         spacing="0", min_width="0"), align="center", spacing="2"),
                   on_click=HabitsState.select(h.slug), cursor="pointer"),
            shift(h.phone))
    return card(rx.vstack(
        head("Screen time on days with", "against others in the same place"),
        rx.grid(rx.foreach(HabitsState.screen_habits, row), grid_template_columns="minmax(0, 1fr) minmax(0, 1.4fr)", gap="14px 16px",
                width="100%", align_items="center"),
        spacing="4", width="100%"), height="100%")


def extremes() -> rx.Component:
    """The days with the least and the most of it, and what was in them. Tap one to open it."""
    s = HabitsState
    def day(d: ScreenDay) -> rx.Component:
        return rx.hstack(
            rx.text(d.value, size="3", weight="bold", width="50px", flex_shrink="0", white_space="nowrap"),
            rx.vstack(rx.text(d.date, size="2", line_height="1.2", white_space="nowrap"), small(d.place, line_height="1.2"), spacing="0", width="86px",
                      flex_shrink="0"),
            rx.cond(d.did.length() > 0,
                    rx.hstack(rx.foreach(d.did, lambda m: rx.box(habit_icon(m, 16), title=m.name)), spacing="3", row_gap="4px", wrap="wrap"),
                    small(rx.cond(d.logged, "nothing that day", "day not logged"), color="var(--gray-9)")),
            align="center", spacing="3", width="100%", padding="6px 8px", margin="0 -8px", border_radius="6px", cursor="pointer",
            _hover={"background": "var(--gray-a3)"}, on_click=s.open_day(d.iso))
    part = lambda title, rows: rx.vstack(small(title), rx.foreach(rows, day), spacing="1", width="100%")           # noqa: E731
    return card(rx.vstack(head("Least and most screen time", "last 4 weeks"), part("Least", s.screen_light), part("Most", s.screen_heavy),
                          spacing="4", width="100%"), height="100%")


def averages() -> rx.Component:
    """The average day in each place and of each kind, and the nights after the days with more of it."""
    s = HabitsState
    def row(k: ScreenKind) -> rx.Component:
        return rx.hstack(
            rx.vstack(rx.text(k.name, size="2", line_height="1.2"), small(k.days.to_string() + " days", color="var(--gray-9)", line_height="1.2"),
                      spacing="0", width="86px", flex_shrink="0"),
            rx.box(rx.box(height="8px", width=k.width, background=COLOUR, border_radius="3px"), flex="1", background="var(--gray-a3)",
                   border_radius="3px"),
            rx.text(k.value, size="2", weight="medium", width="48px", text_align="right", white_space="nowrap"),
            align="center", spacing="3", width="100%")
    part = lambda title, rows: rx.cond(rows.length() > 0, rx.vstack(small(title), rx.foreach(rows, row), spacing="2", width="100%"))    # noqa: E731
    return card(rx.vstack(
        head("Average screen time", "a day"), part("By place", s.screen_places), part("By kind of day", s.screen_kinds),
        rx.cond(s.screen_split != "", rx.vstack(
            small("The night after more than " + s.screen_split),
            rx.grid(small("Asleep", text_align="center"), small("Slept", text_align="center"), shift(s.screen_bed), shift(s.screen_slept),
                    columns="2", gap="4px 24px", width="100%"),
            spacing="2", width="100%")),
        spacing="4", width="100%"), height="100%")
