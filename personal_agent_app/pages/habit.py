"""One habit's page: tick it, add a day you forgot, and see it on its own."""
import reflex as rx

from ..layout import card, frame, sample_badge
from ..state import HabitPage, HabitsState, LogLine, Stat
from ..theme import C
from .habits import TICK, check_button, confirm_dialog, day_dialog, habit_icon, state_badge, year_grid


def stat(x: Stat) -> rx.Component:
    return card(rx.vstack(rx.text(x.value, size="7", weight="bold", line_height="1"),
                          rx.text(x.label, size="1", color="var(--gray-10)"), spacing="2"),
                padding="16px 18px")


def header() -> rx.Component:
    h = HabitPage.habit
    return rx.vstack(
        rx.link(rx.hstack(rx.icon("arrow-left", size=14), rx.text("Habits", size="2"), spacing="1", align="center"),
                href="/habits", id="pa-back", color="var(--gray-11)", underline="none",
                _hover={"color": "var(--gray-12)"}),
        rx.hstack(
            rx.center(habit_icon(h, 22), width="40px", height="40px", border_radius="var(--radius-3)",
                      background=h.colour + "1f"),
            rx.vstack(rx.heading(h.name, size="7", weight="bold"),
                      rx.text(HabitPage.habit_meta, size="2", color="var(--gray-11)"), spacing="1"),
            state_badge(h),
            rx.spacer(),
            rx.cond(HabitsState.sample, sample_badge()),
            rx.hstack(rx.text(rx.cond(h.limit, "Log one now",
                                      rx.cond(h.done_today, "Done today ✓", "Done today?")),
                              size="2", color="var(--gray-11)"),
                      check_button(h, big=True), align="center", spacing="3"),
            spacing="4", align="center", width="100%"),
        spacing="3", width="100%")


def forgot() -> rx.Component:
    return card(rx.hstack(
        rx.text("Forgot one?", size="3", weight="bold", white_space="nowrap"),
        rx.input(type="date", value=HabitPage.add_date, on_change=HabitPage.set_add_date, size="2", width="170px"),
        rx.input(placeholder="Note (optional)", value=HabitPage.add_note, on_change=HabitPage.set_add_note,
                 size="2", flex="1"),
        rx.button(rx.icon("plus", size=15), "Add", size="2", on_click=HabitPage.add_past,
                  loading=HabitsState.ticking != ""),
        align="center", spacing="3", width="100%"), width="100%")


def calendar() -> rx.Component:
    return card(rx.vstack(
        rx.text("Every day", size="3", weight="bold"),
        year_grid(HabitPage.days),
        spacing="4"), width="100%")


def weekly() -> rx.Component:
    return card(rx.vstack(
        rx.hstack(rx.text("Each week", size="3", weight="bold"), rx.spacer(),
                  rx.text("dashed: " + rx.cond(HabitPage.habit_limit, "limit", "target"), size="1",
                          color="var(--gray-10)"), width="100%", align="center"),
        rx.recharts.bar_chart(
            rx.recharts.bar(data_key="count", name="Logged", fill=HabitPage.habit.colour, radius=3),
            rx.recharts.reference_line(y=HabitPage.per_week.to_string(), stroke=C["muted"], stroke_dasharray="4 4"),
            rx.recharts.x_axis(data_key="week", tick=TICK, axis_line=False, tick_line=False, interval=3),
            rx.recharts.y_axis(hide=True, allow_decimals=False),
            rx.recharts.graphing_tooltip(cursor=False),
            data=HabitPage.weekly, width="100%", height=220, bar_category_gap="18%"),
        spacing="3", width="100%"), height="100%")


def when() -> rx.Component:
    return card(rx.vstack(
        rx.text("When", size="3", weight="bold"),
        rx.recharts.bar_chart(
            rx.recharts.bar(data_key="share", name="% of those days", fill=HabitPage.habit.colour, radius=3),
            rx.recharts.x_axis(data_key="day", tick=TICK, axis_line=False, tick_line=False),
            rx.recharts.y_axis(hide=True),
            rx.recharts.graphing_tooltip(cursor=False),
            data=HabitPage.weekday_share, width="100%", height=110),
        rx.cond(HabitPage.has_times, rx.recharts.bar_chart(
            rx.recharts.bar(data_key="count", name="Logs", fill=C["faint"], radius=3),
            rx.recharts.x_axis(data_key="part", tick=TICK, axis_line=False, tick_line=False),
            rx.recharts.y_axis(hide=True, allow_decimals=False),
            rx.recharts.graphing_tooltip(cursor=False),
            data=HabitPage.times, width="100%", height=100)),
        spacing="2", width="100%"), height="100%")


def recent() -> rx.Component:
    def line(x: LogLine):
        return rx.hstack(rx.text(x.date, size="2", width="96px", flex_shrink="0"),
                         rx.text(x.time, size="2", color="var(--gray-10)", width="44px", flex_shrink="0"),
                         rx.text(x.note, size="2", color="var(--gray-11)"), spacing="3", align="center",
                         padding_y="6px", border_bottom=f"1px solid {C['line']}", width="100%")
    return card(rx.vstack(rx.text("Latest", size="3", weight="bold"), rx.foreach(HabitPage.recent, line),
                          spacing="1", width="100%"), width="100%")


def habit_page() -> rx.Component:
    return frame(
        "habits",
        rx.cond(
            HabitPage.found,
            rx.vstack(
                day_dialog(),
                confirm_dialog(),
                header(),
                rx.grid(rx.foreach(HabitPage.stats, stat), columns=rx.breakpoints(initial="2", md="5"),
                        spacing="4", width="100%"),
                calendar(),
                forgot(),
                rx.grid(weekly(), when(), grid_template_columns=rx.breakpoints(initial="1fr", md="3fr 2fr"),
                        gap="var(--space-4)", width="100%"),
                recent(),
                spacing="5", width="100%"),
            rx.vstack(rx.link("← Habits", href="/habits", id="pa-back"),
                      rx.text("No habit here.", size="3", color="var(--gray-11)"), spacing="3"),
        ),
    )
