"""Sleep (/habits/sleep), opened from the day panel on Tracking: one night with the day around it, and what
your nights go with (your habits, your energy, the day of the week, where you were). The day is the same one
as on Tracking: change it here and it's changed there."""
import reflex as rx

from ..layout import card, card_title, frame, sample_badge
from ..sleep_data import STAGES
from ..state import HabitsState, Mini, SleepEffect, SleepNight, SleepShift, SleepStage, SleepTick, Stat
from ..theme import C, soft
from .habits import SLEEP, TICK, checkin_dialog, ci_value, habit_icon, quiet_button


def header() -> rx.Component:
    s = HabitsState
    return rx.vstack(
        rx.link(rx.hstack(rx.icon("arrow-left", size=14), rx.text("Tracking", size="2"), spacing="1", align="center"),
                href="/habits", id="pa-back", color="var(--gray-11)", underline="none", _hover={"color": "var(--gray-12)"}),
        rx.hstack(
            rx.center(rx.icon("moon", size=20, color=SLEEP), width="40px", height="40px", flex_shrink="0",
                      border_radius="var(--radius-3)", background=soft(SLEEP, "1f")),
            rx.vstack(rx.heading("Sleep", size="7", weight="bold"),
                      rx.text(s.sleep_subtitle, size="2", color="var(--gray-11)"), spacing="1"),
            rx.spacer(), rx.cond(s.sample, sample_badge()),
            align="center", spacing="3", width="100%"),
        spacing="3", width="100%")


# ── one night ──────────────────────────────────────────────────────────────

def small_number(x: Stat) -> rx.Component:
    return rx.vstack(rx.text(x.value, size="3", weight="bold", line_height="1", white_space="nowrap"),
                     rx.text(x.label, size="1", color="var(--gray-10)", white_space="nowrap"), spacing="1")


def one_night() -> rx.Component:
    """How long, from when to when, the stages as one bar, and the body's numbers."""
    s = HabitsState
    def part(x: SleepStage):
        return rx.box(height="12px", width=x.share, min_width="3px", background=x.colour, border_radius="3px",
                      title=x.label + " " + x.value)
    def name(x: SleepStage):
        return rx.hstack(rx.box(width="8px", height="8px", border_radius="50%", background=x.colour, flex_shrink="0"),
                         rx.text(x.label, size="1", color="var(--gray-10)"),
                         rx.text(x.value, size="1", weight="medium", color="var(--gray-12)"), align="center", spacing="1")
    return rx.vstack(
        rx.vstack(
            rx.hstack(rx.text(s.sleep_hours, size="8", weight="bold", line_height="1"),
                      rx.text(s.sleep_times, size="3", color="var(--gray-11)", white_space="nowrap"),
                      align="baseline", spacing="3", wrap="wrap"),
            rx.cond(s.sleep_versus != "", rx.text(s.sleep_versus, size="1", color="var(--gray-10)")),
            spacing="2"),
        rx.cond(s.sleep_stages.length() > 0, rx.vstack(
            rx.hstack(rx.foreach(s.sleep_stages, part), spacing="0", gap="2px", width="100%"),
            rx.hstack(rx.foreach(s.sleep_stages, name), wrap="wrap", spacing="3", row_gap="4px"),
            spacing="2", width="100%")),
        rx.cond(s.sleep_vitals.length() > 0,
                rx.hstack(rx.foreach(s.sleep_vitals, small_number), wrap="wrap", spacing="5", row_gap="12px")),
        spacing="4", width="100%")


def two_weeks() -> rx.Component:
    """One bar a night, from falling asleep (top) to waking up; click one to see it."""
    s = HabitsState
    def line(t: SleepTick):
        return rx.fragment(
            rx.box(position="absolute", left="26px", right="0", top=t.top, height="1px", background=C["line"]),
            rx.text(t.label, size="1", color="var(--gray-9)", position="absolute", left="0", top=t.top,
                    transform="translateY(-50%)", line_height="1"))
    def night(n: SleepNight):
        return rx.box(
            rx.cond(n.shown, rx.box(
                position="absolute", left="50%", transform="translateX(-50%)", width="min(14px, 70%)", top=n.top,
                height=n.height, border_radius="4px", background=SLEEP, opacity=rx.cond(n.chosen, "1", "0.5"))),
            position="relative", flex="1", height="100%", cursor="pointer", title=n.tip, border_radius="4px",
            _hover={"background": "var(--gray-a3)"}, on_click=s.open_day(n.iso))
    def label(n: SleepNight):
        return rx.vstack(rx.text(n.letter, size="1", color="var(--gray-9)", line_height="1"),
                         rx.text(n.number, size="1", line_height="1", weight=rx.cond(n.chosen, "bold", "regular"),
                                 color=rx.cond(n.chosen, "var(--gray-12)", "var(--gray-10)")),
                         align="center", spacing="1", flex="1", min_width="0")
    return rx.vstack(
        rx.box(rx.foreach(s.sleep_ticks, line),
               rx.hstack(rx.foreach(s.sleep_nights, night), spacing="0", position="absolute", left="26px", right="0",
                         top="0", bottom="0"),
               position="relative", width="100%", height="150px", margin_top="6px"),
        rx.hstack(rx.foreach(s.sleep_nights, label), spacing="0", width="100%", padding_left="26px"),
        rx.cond(s.sleep_averages.length() > 0,
                rx.hstack(rx.foreach(s.sleep_averages, small_number), wrap="wrap", spacing="5", padding_top="8px")),
        spacing="2", width="100%")


def around() -> rx.Component:
    """The day before the night, and the day after it."""
    s = HabitsState
    def habit(m: Mini):
        return rx.link(rx.hstack(habit_icon(m, 14), rx.text(m.name, size="2", white_space="nowrap"), align="center",
                                 spacing="2"),
                       on_click=s.select(m.slug), href="/habits", underline="none", color="var(--gray-12)", padding="4px 10px",
                       border_radius="999px", border=f"1px solid {C['line']}", _hover={"border_color": "var(--gray-8)"})
    def label(text):
        return rx.text(text, size="1", color="var(--gray-10)")
    return rx.grid(
        rx.vstack(label("The day before"),
                  rx.cond(s.sleep_evening.length() > 0,
                          rx.hstack(rx.foreach(s.sleep_evening, habit), wrap="wrap", spacing="2"),
                          rx.text("No habits logged", size="2", color="var(--gray-9)")), spacing="2"),
        rx.vstack(label("The day after"),
                  rx.hstack(
                      rx.cond(s.where != "", rx.hstack(rx.cond(s.where_flag != "", rx.text(s.where_flag, size="3", line_height="1"),
                                                               rx.icon("map-pin", size=14, color="var(--gray-10)")),
                                                       rx.text(s.where, size="2"), align="center", spacing="2")),
                      ci_value("energy, morning", s.ci_morning), ci_value("energy, evening", s.ci_evening),
                      ci_value("work", s.ci_work), ci_value("life", s.ci_satisfaction),
                      rx.cond((s.where == "") & (s.ci_morning == "") & (s.ci_evening == "") & (s.ci_satisfaction == "") & (s.ci_work == ""),
                              rx.text("Not rated", size="2", color="var(--gray-9)")),
                      wrap="wrap", spacing="5", align="center"), spacing="2"),
        grid_template_columns=rx.breakpoints(initial="minmax(0, 1fr)", md="minmax(0, 1fr) minmax(0, 1fr)"),
        gap="var(--space-4) var(--space-6)", width="100%", padding_top="16px", border_top=f"1px solid {C['line']}")


def night_card() -> rx.Component:
    s = HabitsState
    arrow = lambda name, delta, pid, off=False: rx.icon_button(            # noqa: E731
        rx.icon(name, size=16), size="1", variant="ghost", color_scheme="gray", id=pid, on_click=s.shift_day(delta),
        disabled=off)
    return card(rx.vstack(
        rx.hstack(arrow("chevron-left", -1, "pa-prev-day"), rx.text(s.sleep_title, size="3", weight="bold"),
                  arrow("chevron-right", 1, "pa-next-day", s.day_is_today), align="center", spacing="3"),
        rx.grid(rx.cond(s.sleep_has, one_night(),
                        rx.vstack(rx.text("No sleep logged", size="2", color="var(--gray-9)"),
                                  quiet_button("plus", "Add by hand", s.open_checkin(True)), spacing="3")),
                two_weeks(),
                grid_template_columns=rx.breakpoints(initial="minmax(0, 1fr)", md="minmax(0, 1fr) minmax(0, 1fr)"),
                gap="var(--space-6)", width="100%"),
        around(),
        spacing="4", width="100%"), width="100%")


# ── all your nights ────────────────────────────────────────────────────────

def numbers() -> rx.Component:
    def one(x: Stat):
        return card(rx.vstack(rx.text(x.value, size="6", weight="bold", line_height="1", white_space="nowrap"),
                              rx.text(x.label, size="1", color="var(--gray-10)"), spacing="2"), padding="14px 16px")
    return rx.grid(rx.foreach(HabitsState.sleep_numbers, one), width="100%", gap="var(--space-4)",
                   grid_template_columns="repeat(auto-fit, minmax(140px, 1fr))")


def head(title, note="") -> rx.Component:
    return rx.hstack(card_title(title), rx.spacer(), rx.text(note, size="1", color="var(--gray-10)", white_space="nowrap"),
                     width="100%", align="center")


def goes_with() -> rx.Component:
    """The nights after each habit, against the other nights."""
    def shift(x: SleepShift) -> rx.Component:
        side = lambda width, **at: rx.box(rx.box(height="6px", width=width, background=SLEEP, border_radius="3px", **at),  # noqa: E731
                                          flex="1")
        return rx.vstack(
            rx.text(rx.cond(x.text == "", "–", x.text), size="1", white_space="nowrap",
                    color=rx.cond((x.text == "") | (x.text == "same"), "var(--gray-9)", "var(--gray-12)")),
            rx.hstack(side(x.left, margin_left="auto"), rx.box(width="1px", height="12px", background=C["faint"]),
                      side(x.right), spacing="0", align="center", width="100%"),
            spacing="1", width="100%", align="center")
    def row(e: SleepEffect) -> rx.Component:
        return rx.fragment(
            rx.link(rx.hstack(habit_icon(e, 16),
                              rx.vstack(rx.text(e.name, size="2", line_height="1.2"),
                                        rx.text(e.nights.to_string() + " nights", size="1", color="var(--gray-9)", line_height="1.2"),
                                        spacing="0", min_width="0"),
                              align="center", spacing="2"),
                    href="/habits", on_click=HabitsState.select(e.slug), underline="none", color="var(--gray-12)"),
            shift(e.bed), shift(e.slept))
    top = lambda text: rx.text(text, size="1", color="var(--gray-10)", text_align="center")            # noqa: E731
    return card(rx.vstack(
        head("After a day with…", "vs other nights"),
        rx.grid(rx.box(), top("Asleep"), top("Slept"), rx.foreach(HabitsState.sleep_effects, row),
                grid_template_columns="minmax(0, 1.2fr) minmax(0, 1fr) minmax(0, 1fr)", gap="14px 16px", width="100%",
                align_items="center"),
        rx.text("They happen together; one doesn't have to cause the other.", size="1", color="var(--gray-9)"),
        spacing="4", width="100%"), height="100%")


def day_after() -> rx.Component:
    s = HabitsState
    return card(rx.vstack(
        head("The day after", "average, 0 to 100"),
        rx.recharts.bar_chart(
            rx.recharts.bar(rx.recharts.label_list(data_key="long", position="right", fill=C["text"], custom_attrs={"fontSize": 12}),
                            data_key="long", name=s.sleep_longer, fill=SLEEP, radius=4),
            rx.recharts.bar(rx.recharts.label_list(data_key="short", position="right", fill=C["muted"], custom_attrs={"fontSize": 12}),
                            data_key="short", name=s.sleep_shorter, fill=C["faint"], radius=4),
            rx.recharts.x_axis(type_="number", domain=[0, 100], hide=True),
            rx.recharts.y_axis(data_key="label", type_="category", width=110, axis_line=False, tick_line=False, tick=TICK),
            rx.recharts.legend(icon_type="circle", icon_size=8, wrapper_style={"fontSize": 12}),
            rx.recharts.graphing_tooltip(cursor=False),
            data=s.sleep_after, layout="vertical", width="100%", height=230, bar_category_gap="26%", bar_gap=2),
        spacing="2", width="100%"), height="100%")


def hours_bars(title: str, note: str, data, key: str) -> rx.Component:
    return card(rx.vstack(
        head(title, note),
        rx.recharts.bar_chart(
            rx.recharts.bar(rx.recharts.label_list(data_key="hours", position="top", fill=C["muted"], custom_attrs={"fontSize": 11}),
                            data_key="hours", name="Hours", fill=SLEEP, radius=[4, 4, 0, 0], max_bar_size=28),
            rx.recharts.x_axis(data_key=key, tick=TICK, axis_line=False, tick_line=False),
            rx.recharts.y_axis(hide=True, domain=[0, 10]),
            rx.recharts.graphing_tooltip(cursor={"fill": "rgba(255,255,255,0.04)"}),
            data=data, width="100%", height=200, bar_category_gap="22%"),
        spacing="2", width="100%"), height="100%")


def stage_trend() -> rx.Component:
    return card(rx.vstack(
        head("Stages", "hours each night"),
        rx.recharts.bar_chart(
            *[rx.recharts.bar(data_key=label, name=label, stack_id="a", fill=colour, stroke=C["box"], stroke_width=1,
                              max_bar_size=28) for _, label, colour in STAGES],
            rx.recharts.x_axis(data_key="day", tick=TICK, axis_line=False, tick_line=False),
            rx.recharts.y_axis(hide=True),
            rx.recharts.legend(icon_type="circle", icon_size=8, wrapper_style={"fontSize": 12}),
            rx.recharts.graphing_tooltip(cursor={"fill": "rgba(255,255,255,0.04)"}),
            data=HabitsState.sleep_trend, width="100%", height=230, bar_category_gap="22%"),
        spacing="2", width="100%"), height="100%")


def by_place() -> rx.Component:
    return card(rx.vstack(head("Where you slept"),
                          rx.hstack(rx.foreach(HabitsState.sleep_places, small_number), wrap="wrap", spacing="6", row_gap="12px"),
                          spacing="4", width="100%"), height="100%")


def sleep() -> rx.Component:
    s = HabitsState
    fit = "repeat(auto-fit, minmax(min(100%, 400px), 1fr))"
    return frame(
        "habits",
        header(),
        checkin_dialog(),
        rx.cond(
            s.sleep_any,
            rx.vstack(
                night_card(),
                numbers(),
                rx.grid(rx.cond(s.sleep_effects.length() > 0, goes_with()), rx.cond(s.sleep_after.length() > 0, day_after()),
                        grid_template_columns=fit, gap="var(--space-4)", width="100%"),
                rx.grid(rx.cond(s.sleep_weekdays.length() > 0,
                                hours_bars("By weekday", "the day you woke up", s.sleep_weekdays, "day")),
                        rx.cond(s.sleep_weeks.length() > 0,
                                hours_bars("Week by week", "average hours", s.sleep_weeks, "week")),
                        rx.cond(s.sleep_trend.length() > 0, stage_trend()),
                        rx.cond(s.sleep_places.length() > 0, by_place()),
                        grid_template_columns=fit, gap="var(--space-4)", width="100%"),
                spacing="4", width="100%"),
            rx.vstack(rx.text("No sleep yet. Let an Apple Watch send it, or:", size="2", color="var(--gray-10)"),
                      quiet_button("plus", "Add last night by hand", s.open_checkin(True)), spacing="3")),
    )
