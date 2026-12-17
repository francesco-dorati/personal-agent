"""Habits: hints from your logs, a calendar, every habit, and patterns.
Everything shown comes from HabitsState (your data once fetched, invented samples until then)."""
import reflex as rx

from ..layout import card, card_title, frame, page_header, sample_badge
from ..state import Cell, HabitRow, HabitsState, Hint, Week
from ..theme import C

GREENS = [C["line"], "#3f5a3a", "#5b8a4f", "#7bb469", C["green"]]
CELL = "20px"
TICK = {"fill": C["muted"], "fontSize": 12}


def hint(h: Hint) -> rx.Component:
    return card(rx.vstack(
        rx.text(h.title, size="2", weight="bold", color=h.colour),
        rx.heading(h.lead, size="5", weight="medium"),
        rx.text(h.body, size="2", color="var(--gray-11)"),
        spacing="2"), height="100%", border_top="3px solid", border_top_color=h.colour)


def cell(c: Cell) -> rx.Component:
    return rx.box(width=CELL, height=CELL, border_radius="4px", background=c.colour, title=c.tip)


def week(w: Week) -> rx.Component:
    return rx.vstack(
        rx.text(w.label, size="1", color="var(--gray-10)", height="16px", white_space="nowrap", width=CELL),
        rx.foreach(w.cells, cell), spacing="1")


def calendar() -> rx.Component:
    legend = rx.hstack(rx.text("Less", size="1", color="var(--gray-10)"),
                       *[rx.box(width="11px", height="11px", border_radius="3px", background=c) for c in GREENS],
                       rx.text("More", size="1", color="var(--gray-10)"), spacing="1", align="center")
    days = rx.vstack(rx.box(height="16px"),
                     *[rx.text(t, size="1", color="var(--gray-10)", height=CELL, line_height=CELL)
                       for t in ["Mon", "", "Wed", "", "Fri", "", "Sun"]], spacing="1")
    return card(rx.vstack(
        card_title("Since " + HabitsState.since, None, legend),
        rx.hstack(days, rx.hstack(rx.foreach(HabitsState.weeks, week), spacing="1"),
                  spacing="3", overflow_x="auto", width="100%", padding_bottom="4px"),
        rx.text("Each square is a day: the brighter, the more good habits you did. Hover for the day.",
                size="1", color="var(--gray-10)"),
        spacing="4"), width="100%")


def state_badge(r: HabitRow) -> rx.Component:
    def badge(scheme):
        return rx.badge(r.state, color_scheme=scheme, variant="soft", radius="full")
    return rx.match(r.scheme, ("red", badge("red")), ("amber", badge("amber")), ("blue", badge("blue")),
                    ("grass", badge("grass")), badge("gray"))


def trend(r: HabitRow) -> rx.Component:
    return rx.match(r.trend_icon,
                    ("arrow-up-right", rx.icon("arrow-up-right", size=14, color=r.trend_colour)),
                    ("arrow-down-right", rx.icon("arrow-down-right", size=14, color=r.trend_colour)),
                    ("arrow-right", rx.icon("arrow-right", size=14, color=r.trend_colour)),
                    rx.box(width="14px"))


def pct(value, text) -> rx.Component:
    return rx.hstack(rx.progress(value=value, width="64px", size="1", color_scheme="gray"),
                     rx.text(text, size="1", color="var(--gray-11)", width="44px", text_align="right"),
                     align="center", spacing="2")


def habit_row(r: HabitRow) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.hstack(
            rx.box(width="8px", height="8px", border_radius="50%", background=r.colour, flex_shrink="0"),
            rx.vstack(rx.text(r.name, size="2", weight="medium"),
                      rx.text(r.meta, size="1", color="var(--gray-10)"), spacing="0"),
            align="center", spacing="3")),
        rx.table.cell(rx.hstack(
            rx.foreach(r.bars, lambda b: rx.box(width="7px", height=b.height, border_radius="2px",
                                                background=b.colour, title=b.tip)),
            align="end", spacing="1", height="24px")),
        rx.table.cell(rx.hstack(pct(r.month, r.month_text), trend(r), align="center")),
        rx.table.cell(pct(r.quarter, r.quarter_text)),
        rx.table.cell(rx.vstack(state_badge(r), rx.text(r.note, size="1", color="var(--gray-10)"),
                                spacing="1", align="start")),
        align="center")


def habit_table() -> rx.Component:
    return card(rx.vstack(
        card_title("Every habit"),
        rx.table.root(
            rx.table.header(rx.table.row(*[rx.table.column_header_cell(t) for t in
                                           ["Habit", "Last 12 weeks", "Last 4 weeks", "Last 3 months", "State"]])),
            rx.table.body(rx.foreach(HabitsState.rows, habit_row)), size="1", width="100%"),
        rx.text("Good habits: share of the target done. Limits: how many a week on average.",
                size="1", color="var(--gray-10)"),
        spacing="3"), width="100%")


def weekday_chart() -> rx.Component:
    return card(rx.vstack(
        card_title("Your best days"),
        rx.text("Good habits done, on average", size="2", color="var(--gray-11)"),
        rx.recharts.bar_chart(
            rx.recharts.bar(data_key="habits", fill=C["teal"], radius=4),
            rx.recharts.x_axis(type_="number", hide=True),
            rx.recharts.y_axis(data_key="day", type_="category", width=40, axis_line=False, tick_line=False,
                               tick=TICK),
            data=HabitsState.weekdays, layout="vertical", width="100%", height=240, bar_category_gap="22%"),
        spacing="2", width="100%"), height="100%")


def compare_chart() -> rx.Component:
    return card(rx.vstack(
        card_title(HabitsState.compare_title),
        rx.cond(
            HabitsState.compare_ok,
            rx.vstack(
                rx.text(HabitsState.compare_note, size="2", color="var(--gray-11)"),
                rx.recharts.bar_chart(
                    rx.recharts.bar(data_key="with", name=HabitsState.compare_with, fill=C["green"], radius=4),
                    rx.recharts.bar(data_key="without", name="Other days", fill=C["faint"], radius=4),
                    rx.recharts.x_axis(type_="number", domain=[0, 100], hide=True),
                    rx.recharts.y_axis(data_key="label", type_="category", width=110, axis_line=False,
                                       tick_line=False, tick=TICK),
                    rx.recharts.legend(wrapper_style={"fontSize": 12}),
                    data=HabitsState.compare_data, layout="vertical", width="100%", height=230),
                spacing="2", width="100%"),
            rx.center(rx.vstack(rx.icon("clipboard-list", size=26, color="var(--gray-9)"),
                                rx.text(HabitsState.compare_empty, size="2", color="var(--gray-11)",
                                        text_align="center", max_width="340px"),
                                align="center", spacing="3"),
                      height="230px", width="100%"),
        ),
        spacing="2", width="100%"), height="100%")


def habits() -> rx.Component:
    return frame(
        "habits",
        page_header("habits", "What your logs say, since " + HabitsState.since,
                    rx.cond(HabitsState.sample, sample_badge())),
        rx.grid(rx.foreach(HabitsState.hints, hint), columns=rx.breakpoints(initial="1", md="3"),
                spacing="4", width="100%"),
        calendar(),
        habit_table(),
        rx.grid(weekday_chart(), compare_chart(), columns=rx.breakpoints(initial="1", md="2"),
                spacing="4", width="100%"),
    )
