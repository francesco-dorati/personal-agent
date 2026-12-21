"""Habits: hints from your logs, a calendar, every habit, and patterns.
Everything shown comes from HabitsState (your data once fetched, invented samples until then)."""
import reflex as rx

from ..layout import card, card_title, frame, page_header, sample_badge
from ..state import CategoryChip, Cell, DayHabit, HabitRow, HabitsState, Hint, Week
from ..theme import C, soft

GREENS = [C["line"], "#3f5a3a", "#5b8a4f", "#7bb469", C["green"]]
REDS = [C["line"], "#5a3330", "#8a4b45", "#b9605a", C["red"]]
TICK = {"fill": C["muted"], "fontSize": 12}


def hint(h: Hint) -> rx.Component:
    return card(rx.vstack(
        rx.text(h.title, size="2", weight="bold", color=h.colour),
        rx.heading(h.lead, size="5", weight="medium"),
        rx.text(h.body, size="2", color="var(--gray-11)"),
        spacing="2"), height="100%", border_top="3px solid", border_top_color=h.colour)


# ── filter ─────────────────────────────────────────────────────────────────

def chip(label, colour, active) -> rx.Component:
    return rx.hstack(
        rx.cond(colour != "", rx.box(width="8px", height="8px", border_radius="50%", background=colour)),
        rx.text(label, size="1", weight=rx.cond(active, "medium", "regular")),
        align="center", spacing="2", padding="3px 10px", border_radius="999px", cursor="pointer",
        background=rx.cond(active, "var(--gray-a5)", "transparent"),
        border=rx.cond(active, "1px solid var(--gray-a7)", f"1px solid {C['line']}"),
        color=rx.cond(active, "var(--gray-12)", "var(--gray-11)"),
        _hover={"background": "var(--gray-a4)"}, transition="background 100ms",
    )


def filters() -> rx.Component:
    def one(c: CategoryChip):
        return rx.box(chip(c.name, c.colour, HabitsState.category == c.name),
                      on_click=HabitsState.set_category(c.name))
    return rx.hstack(
        rx.box(chip("All", "", HabitsState.category == ""), on_click=HabitsState.set_category("")),
        rx.foreach(HabitsState.categories, one),
        spacing="2", wrap="wrap", align="center")


# ── calendar ───────────────────────────────────────────────────────────────

def day_habit(x: DayHabit) -> rx.Component:
    return rx.hstack(rx.box(width="7px", height="7px", border_radius="50%", background=x.colour, flex_shrink="0"),
                     rx.text(x.name, size="2"), align="center", spacing="2")


def cell(c: Cell) -> rx.Component:
    square = rx.box(width="100%", aspect_ratio="1", border_radius="22%", background=c.colour,
                    _hover={"outline": f"1px solid {C['muted']}", "outline_offset": "1px"})
    return rx.cond(
        c.blank, rx.box(width="100%", aspect_ratio="1"),
        rx.hover_card.root(
            rx.hover_card.trigger(square),
            rx.hover_card.content(
                rx.vstack(
                    rx.hstack(rx.text(c.date, size="2", weight="bold"), rx.spacer(),
                              rx.text(c.count, size="1", color="var(--gray-10)"), width="100%", align="center"),
                    rx.foreach(c.habits, day_habit),
                    spacing="2", min_width="180px"),
                side="top", size="1", background=C["box"], border=f"1px solid {C['line']}",
                padding="10px 12px"),
            open_delay=60, close_delay=0,
        ),
    )


def week(w: Week) -> rx.Component:
    """One column; the squares share the card's width, so the whole year always fits."""
    return rx.flex(
        rx.box(rx.text(w.label, size="1", color="var(--gray-10)", white_space="nowrap"), height="18px", width="0",
               overflow="visible"),
        rx.foreach(w.cells, cell), direction="column", gap="3px", flex="1", min_width="0")


def calendar() -> rx.Component:
    legend = rx.hstack(
        rx.text("Less", size="1", color="var(--gray-10)"),
        *[rx.box(width="11px", height="11px", border_radius="3px",
                 background=rx.cond(HabitsState.calendar_limits, r, g)) for g, r in zip(GREENS, REDS)],
        rx.text("More", size="1", color="var(--gray-10)"), spacing="1", align="center")
    return card(rx.vstack(
        rx.hstack(rx.text("Every day", size="3", weight="bold"), rx.spacer(), legend, width="100%", align="center"),
        filters(),
        rx.flex(rx.foreach(HabitsState.weeks, week), gap="3px", width="100%"),
        spacing="4"), width="100%")


# ── every habit ────────────────────────────────────────────────────────────

def state_badge(r: HabitRow) -> rx.Component:
    def badge(scheme):
        return rx.badge(r.state, color_scheme=scheme, variant="soft", radius="full")
    return rx.box(rx.match(r.scheme, ("red", badge("red")), ("amber", badge("amber")), ("blue", badge("blue")),
                           ("grass", badge("grass")), badge("gray")), title=r.note)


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
            rx.text(r.name, size="2", weight="medium"),
            align="center", spacing="3"), title=r.meta),
        rx.table.cell(rx.hstack(
            rx.foreach(r.bars, lambda b: rx.box(width="7px", height=b.height, border_radius="2px",
                                                background=b.colour, title=b.tip)),
            align="end", spacing="1", height="24px")),
        rx.table.cell(rx.hstack(pct(r.month, r.month_text), trend(r), align="center")),
        rx.table.cell(pct(r.quarter, r.quarter_text)),
        rx.table.cell(state_badge(r)),
        align="center")


def habit_table() -> rx.Component:
    return card(rx.vstack(
        card_title("Every habit"),
        rx.table.root(
            rx.table.header(rx.table.row(*[rx.table.column_header_cell(t) for t in
                                           ["Habit", "12 weeks", "4 weeks", "3 months", ""]])),
            rx.table.body(rx.foreach(HabitsState.rows, habit_row)), size="1", width="100%"),
        spacing="3"), width="100%")


# ── patterns ───────────────────────────────────────────────────────────────

def weekday_chart() -> rx.Component:
    return card(rx.vstack(
        card_title("Best days"),
        rx.recharts.bar_chart(
            rx.recharts.bar(data_key="habits", name="On average", fill=C["teal"], radius=4),
            rx.recharts.x_axis(type_="number", hide=True),
            rx.recharts.y_axis(data_key="day", type_="category", width=40, axis_line=False, tick_line=False,
                               tick=TICK),
            rx.recharts.graphing_tooltip(cursor=False),
            data=HabitsState.weekdays, layout="vertical", width="100%", height=230, bar_category_gap="22%"),
        spacing="2", width="100%"), height="100%")


def compare_chart() -> rx.Component:
    return card(rx.vstack(
        card_title(HabitsState.compare_title),
        rx.cond(
            HabitsState.compare_ok,
            rx.recharts.bar_chart(
                rx.recharts.bar(data_key="with", name=HabitsState.compare_with, fill=C["green"], radius=4),
                rx.recharts.bar(data_key="without", name="Other days", fill=C["faint"], radius=4),
                rx.recharts.x_axis(type_="number", domain=[0, 100], hide=True),
                rx.recharts.y_axis(data_key="label", type_="category", width=110, axis_line=False,
                                   tick_line=False, tick=TICK),
                rx.recharts.legend(wrapper_style={"fontSize": 12}),
                rx.recharts.graphing_tooltip(cursor=False),
                data=HabitsState.compare_data, layout="vertical", width="100%", height=230),
            rx.center(rx.vstack(rx.icon("clipboard-list", size=24, color="var(--gray-9)"),
                                rx.text(HabitsState.compare_empty, size="2", color="var(--gray-10)",
                                        text_align="center", max_width="300px"),
                                align="center", spacing="2"),
                      height="230px", width="100%"),
        ),
        spacing="2", width="100%"), height="100%")


def habits() -> rx.Component:
    return frame(
        "habits",
        page_header("habits", "Since " + HabitsState.since, rx.cond(HabitsState.sample, sample_badge())),
        rx.grid(rx.foreach(HabitsState.hints, hint), columns=rx.breakpoints(initial="1", md="3"),
                spacing="4", width="100%"),
        calendar(),
        habit_table(),
        rx.grid(weekday_chart(), compare_chart(), columns=rx.breakpoints(initial="1", md="2"),
                spacing="4", width="100%"),
    )
