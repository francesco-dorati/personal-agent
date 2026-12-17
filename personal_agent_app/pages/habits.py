"""Habits: hints from the logs, a calendar since April, every habit, patterns.
Sample data for now; the real Habits, Habits Log and Daily Check-In come next."""
from datetime import timedelta

import reflex as rx

from .. import sample as H
from ..layout import card, card_title, frame, page_header, sample_badge
from ..theme import C

GREENS = [C["line"], "#3f5a3a", "#5b8a4f", "#7bb469", C["green"]]
TONE = {"red": C["red"], "green": C["green"], "pink": C["rose"]}
ARROW = {"up": ("arrow-up-right", "var(--grass-11)"), "down": ("arrow-down-right", "var(--red-11)"),
         "flat": ("arrow-right", "var(--gray-10)")}
CELL = "22px"
TICK = {"fill": C["muted"], "fontSize": 12}


def hint(h) -> rx.Component:
    color = TONE[h["tone"]]
    return card(rx.vstack(
        rx.text(h["title"], size="2", weight="bold", color=color),
        rx.heading(h["lead"], size="5", weight="medium"),
        rx.text(h["body"], size="2", color="var(--gray-11)"),
        spacing="2"), height="100%", border_top=f"3px solid {color}")


def calendar() -> rx.Component:
    first = H.START - timedelta(H.START.weekday())
    counts = dict(H.CALENDAR)
    weeks = []
    d = first
    while d <= H.TODAY:
        cells = []
        for i in range(7):
            day = d + timedelta(i)
            if day < H.START or day > H.TODAY:
                cells.append(rx.box(width=CELL, height=CELL))
                continue
            n = counts[day.isoformat()]
            cells.append(rx.tooltip(
                rx.box(width=CELL, height=CELL, border_radius="4px", background=GREENS[min(4, (n + 1) // 2)]),
                content=f"{day:%a %-d %b} · {n} good habit{'s' if n != 1 else ''}"))
        weeks.append(rx.vstack(
            rx.text(d.strftime("%b") if d.day <= 7 else "", size="1", color="var(--gray-10)",
                    height="16px", white_space="nowrap", width=CELL),
            *cells, spacing="1"))
        d += timedelta(7)
    legend = rx.hstack(rx.text("Less", size="1", color="var(--gray-10)"),
                       *[rx.box(width="11px", height="11px", border_radius="3px", background=c) for c in GREENS],
                       rx.text("More", size="1", color="var(--gray-10)"), spacing="1", align="center")
    days = rx.vstack(rx.box(height="16px"),
                     *[rx.text(t, size="1", color="var(--gray-10)", height=CELL, line_height=CELL)
                       for t in ["Mon", "", "Wed", "", "Fri", "", "Sun"]], spacing="1")
    return card(rx.vstack(
        card_title("Since April", None, legend),
        rx.hstack(days, rx.hstack(*weeks, spacing="1"), spacing="3", overflow_x="auto", width="100%"),
        rx.text("Each square is a day. The brighter, the more good habits you did.", size="1",
                color="var(--gray-10)"),
        spacing="4"), width="100%")


def spark(values, color) -> rx.Component:
    return rx.hstack(*[rx.box(width="7px", height=f"{max(2, int(v * 22))}px", border_radius="2px",
                              background=color if v else "var(--gray-5)") for v in values],
                     align="end", spacing="1", height="24px")


def state_badge(s: str) -> rx.Component:
    scheme = "red" if s.startswith("Quiet") else "amber" if s == "Slipping" else "grass" if s == "On track" else "gray"
    return rx.badge(s, color_scheme=scheme, variant="soft", radius="full")


def pct(v: float) -> rx.Component:
    return rx.hstack(rx.progress(value=int(min(v, 1) * 100), width="72px", size="1", color_scheme="gray"),
                     rx.text(f"{min(v, 1):.0%}", size="1", color="var(--gray-11)", width="34px", text_align="right"),
                     align="center", spacing="2")


def habit_table() -> rx.Component:
    rows = []
    for h in H.HABITS:
        icon, col = ARROW[h["trend"]]
        rows.append(rx.table.row(
            rx.table.cell(rx.hstack(
                rx.box(width="8px", height="8px", border_radius="50%", background=h["color"]),
                rx.vstack(rx.text(h["name"], size="2", weight="medium"),
                          rx.text(f"{h['group']} · {h['target']}", size="1", color="var(--gray-10)"), spacing="0"),
                align="center", spacing="3")),
            rx.table.cell(spark(h["weeks"], h["color"])),
            rx.table.cell(rx.hstack(pct(h["month"]), rx.icon(icon, size=14, color=col), align="center")),
            rx.table.cell(pct(h["quarter"])),
            rx.table.cell(state_badge(h["state"])),
            align="center"))
    return card(rx.vstack(
        card_title("Every habit"),
        rx.table.root(
            rx.table.header(rx.table.row(*[rx.table.column_header_cell(t) for t in
                                           ["Habit", "Last 12 weeks", "This month", "3 months", "State"]])),
            rx.table.body(*rows), size="1", width="100%"),
        spacing="3"), width="100%")


def weekday_chart() -> rx.Component:
    data = [{"day": d, "habits": v} for d, v in H.WEEKDAYS]
    return card(rx.vstack(
        card_title("Your best days"),
        rx.text("Good habits done, on average", size="2", color="var(--gray-11)"),
        rx.recharts.bar_chart(
            rx.recharts.bar(data_key="habits", fill=C["teal"], radius=4),
            rx.recharts.x_axis(type_="number", hide=True),
            rx.recharts.y_axis(data_key="day", type_="category", width=40, axis_line=False, tick_line=False, tick=TICK),
            data=data, layout="vertical", width="100%", height=240, bar_category_gap="22%"),
        spacing="2", width="100%"), height="100%")


def exercise_chart() -> rx.Component:
    data = [{"label": a, "Exercise days": b, "Other days": c} for a, b, c in H.EXERCISE_VS]
    return card(rx.vstack(
        card_title("Exercise days vs others"),
        rx.text("From your daily check-ins", size="2", color="var(--gray-11)"),
        rx.recharts.bar_chart(
            rx.recharts.bar(data_key="Exercise days", fill=C["green"], radius=4),
            rx.recharts.bar(data_key="Other days", fill=C["faint"], radius=4),
            rx.recharts.x_axis(type_="number", domain=[0, 100], hide=True),
            rx.recharts.y_axis(data_key="label", type_="category", width=110, axis_line=False, tick_line=False, tick=TICK),
            rx.recharts.legend(wrapper_style={"fontSize": 12}),
            data=data, layout="vertical", width="100%", height=240),
        spacing="2", width="100%"), height="100%")


def habits() -> rx.Component:
    return frame(
        "habits",
        page_header("habits", "What the logs say, since 14 April", sample_badge()),
        rx.grid(*[hint(h) for h in H.HINTS], columns=rx.breakpoints(initial="1", md="3"),
                spacing="4", width="100%"),
        calendar(),
        habit_table(),
        rx.grid(weekday_chart(), exercise_chart(), columns=rx.breakpoints(initial="1", md="2"),
                spacing="4", width="100%"),
    )
