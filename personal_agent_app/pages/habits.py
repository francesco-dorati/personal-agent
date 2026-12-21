"""Habits: where each habit stands, a calendar, every habit, and patterns. Click a habit and the
page turns to it: its own calendar, and its numbers and charts under the cards.
Everything shown comes from HabitsState (your data once fetched, invented samples until then)."""
import reflex as rx

from ..layout import card, card_title, frame, page_header, sample_badge
from ..icons import FALLBACKS
from ..state import (CategoryChip, Cell, DayHabit, DayItem, Dot, HabitGroup, HabitRow, HabitsState, Hint,
                     Mini, Stat, Week)
from ..theme import C, soft

GREENS = [C["line"], "#3f5a3a", "#5b8a4f", "#7bb469", C["green"]]
REDS = [C["line"], "#5a3330", "#8a4b45", "#b9605a", C["red"]]
TICK = {"fill": C["muted"], "fontSize": 12}


def habit_icon(h, size: int = 18) -> rx.Component:
    """The habit's Notion icon, in its colour (or a stand-in for its category)."""
    px = f"{size}px"
    lucide = rx.match(h.icon, *[(name, rx.icon(name, size=size, color=h.colour)) for name in FALLBACKS],
                      rx.icon("sprout", size=size, color=h.colour))
    return rx.center(
        rx.match(h.icon_kind,
                 ("emoji", rx.text(h.icon, font_size=f"{size - 2}px", line_height="1")),
                 ("img", rx.image(src=h.icon, width=px, height=px)),
                 lucide),
        width=px, height=px, flex_shrink="0")


# ── on track, slipping, gone quiet; today under the calendar ─────────────────────────────────────

def tick(h, done=False) -> rx.Component:
    busy = HabitsState.ticking == h.id
    return rx.box(
        rx.cond(busy, rx.spinner(size="1"),
                rx.cond(done, rx.icon("check", size=13, color=C["ink"]), rx.icon("check", size=13, color=h.colour))),
        width="24px", height="24px", border_radius="50%", display="flex", align_items="center",
        justify_content="center", flex_shrink="0", border="2px solid", border_color=h.colour,
        background=rx.cond(done, h.colour, "transparent"), cursor="pointer", title="Done today?",
        _hover={"filter": "brightness(1.2)"},
        on_click=HabitsState.press(h.id, h.name, h.colour).stop_propagation.prevent_default)


def status_line(m: Mini) -> rx.Component:
    """A habit in a status card: icon and name, its rhythm, how long since it was last done."""
    return rx.hstack(
        habit_icon(m, 15),
        rx.text(m.name, size="2", color="var(--gray-12)", flex="1", min_width="0", white_space="nowrap",
                overflow="hidden", text_overflow="ellipsis", cursor="pointer",
                _hover={"text_decoration": "underline"}, on_click=HabitsState.select(m.slug)),
        rx.text(m.text, size="1", color="var(--gray-8)", white_space="nowrap"),
        rx.text(m.big, size="1", color="var(--gray-10)", white_space="nowrap", min_width="34px", text_align="right"),
        align="center", spacing="2", width="100%")


def status_card(title: str, colour: str, items, empty: str) -> rx.Component:
    return card(rx.vstack(
        rx.hstack(rx.text(title, size="2", weight="bold", color=colour), rx.spacer(),
                  rx.text(items.length(), size="2", color="var(--gray-10)"), width="100%", align="center"),
        rx.cond(items.length() == 0, rx.text(empty, size="2", color="var(--gray-9)")),
        rx.foreach(items[:5], status_line),
        rx.cond(items.length() > 5,
                rx.text("+" + (items.length() - 5).to_string() + " more", size="1", color="var(--gray-9)")),
        spacing="2", width="100%"), height="100%", border_top="3px solid", border_top_color=colour)


def blocks() -> rx.Component:
    s = HabitsState
    return rx.grid(
        status_card("On track", C["green"], s.on_track, "None yet"),
        status_card("Slipping", C["amber"], s.slipping, "Nothing slipping"),
        status_card("Gone quiet", C["red"], s.quiet, "Nothing gone quiet"),
        columns=rx.breakpoints(initial="1", md="3"), spacing="4", width="100%")


def today_chip(m: Mini) -> rx.Component:
    return rx.hstack(
        habit_icon(m, 14),
        rx.text(m.name, size="2", color="var(--gray-12)", white_space="nowrap"),
        rx.icon("check", size=13, color=m.colour),
        align="center", spacing="2", padding="5px 10px", border_radius="999px", cursor="pointer",
        border="1px solid", border_color=m.colour, background=C["box"],
        title="Done today · click to remove", _hover={"filter": "brightness(1.2)"},
        on_click=HabitsState.press(m.id, m.name, m.colour))


def today_strip() -> rx.Component:
    """A small line under the calendar: what's done today."""
    s = HabitsState
    return rx.hstack(
        rx.text("Today", size="2", weight="bold", color=C["green"], margin_right="6px"),
        rx.foreach(s.today_items, today_chip),
        rx.cond(s.today_items.length() == 0, rx.text("Nothing logged yet", size="2", color="var(--gray-9)")),
        align="center", spacing="2", flex_wrap="wrap", width="100%")


def hint(h: Hint) -> rx.Component:
    return card(rx.vstack(
        rx.text(h.title, size="2", weight="bold", color=h.colour),
        rx.heading(h.lead, size="5", weight="medium"),
        rx.text(h.body, size="2", color="var(--gray-11)"),
        spacing="2"), height="100%", border_top="3px solid", border_top_color=h.colour)


# ── filter ─────────────────────────────────────────────────────────────────

def chip(label, active, c=None) -> rx.Component:
    """A filter chip; a category chip shows its category's icon."""
    return rx.hstack(
        habit_icon(c, 14) if c is not None else rx.fragment(),
        rx.text(label, size="2", weight=rx.cond(active, "medium", "regular")),
        align="center", spacing="2", padding="5px 12px", border_radius="999px", cursor="pointer",
        background=rx.cond(active, "var(--gray-a5)", "transparent"),
        border=rx.cond(active, "1px solid var(--gray-a7)", f"1px solid {C['line']}"),
        color=rx.cond(active, "var(--gray-12)", "var(--gray-11)"),
        _hover={"background": "var(--gray-a4)"}, transition="background 100ms",
    )


def filters() -> rx.Component:
    def one(c: CategoryChip):
        return rx.box(chip(c.name, HabitsState.category == c.name, c),
                      on_click=HabitsState.set_category(c.name))
    return rx.hstack(
        rx.box(chip("All", HabitsState.category == ""), on_click=HabitsState.set_category("")),
        rx.foreach(HabitsState.categories, one),
        spacing="2", wrap="wrap", align="center")


# ── calendar ───────────────────────────────────────────────────────────────

def day_habit(x: DayHabit) -> rx.Component:
    return rx.hstack(rx.box(width="7px", height="7px", border_radius="50%", background=x.colour, flex_shrink="0"),
                     rx.text(x.name, size="2"), align="center", spacing="2")


SQ = "15px"


def cell(c: Cell) -> rx.Component:
    square = rx.box(width=SQ, height=SQ, border_radius="3px", background=c.colour, cursor="pointer",
                    on_click=HabitsState.open_day(c.iso),
                    _hover={"outline": f"1px solid {C['muted']}", "outline_offset": "1px"})
    return rx.cond(
        c.blank, rx.box(width=SQ, height=SQ),
        rx.hover_card.root(
            rx.hover_card.trigger(square),
            rx.hover_card.content(
                rx.vstack(
                    rx.hstack(rx.text(c.date, size="2", weight="bold"), rx.spacer(),
                              rx.text(c.count, size="1", color="var(--gray-10)"), width="100%", align="center"),
                    rx.foreach(c.habits, day_habit),
                    rx.text("Click to log this day", size="1", color="var(--gray-9)"),
                    spacing="2", min_width="180px"),
                side="top", size="1", background=C["box"], border=f"1px solid {C['line']}",
                padding="10px 12px"),
            open_delay=60, close_delay=0,
        ),
    )


def week(w: Week) -> rx.Component:
    """One column: its month label, then Monday to Sunday."""
    return rx.fragment(
        rx.box(rx.text(w.label, size="1", color="var(--gray-10)", white_space="nowrap"), height="16px", width="0",
               overflow="visible"),
        rx.foreach(w.cells, cell))


def year_grid(weeks) -> rx.Component:
    """Weeks left to right, the newest on the right; days top to bottom. The squares are always
    the same size: a long history scrolls sideways and opens on the newest weeks, a short one
    sits on the right. The weekday labels stay put."""
    labels = rx.grid(rx.box(height="16px"),
                     *[rx.text(t, size="1", color="var(--gray-10)", height=SQ, line_height=SQ)
                       for t in ["Mon", "", "Wed", "", "Fri", "", "Sun"]],
                     grid_template_rows=f"16px repeat(7, {SQ})", gap="3px", flex_shrink="0", width="30px")
    squares = rx.grid(rx.foreach(weeks, week),
                      grid_template_rows=f"16px repeat(7, {SQ})", grid_auto_flow="column",
                      grid_auto_columns=SQ, gap="3px", direction="ltr", width="max-content")
    return rx.hstack(
        labels,
        rx.box(squares, overflow_x="auto", direction="rtl", flex="1", min_width="0", padding_bottom="6px",
               class_name="pa-scroll"),
        spacing="2", width="100%", align="start")


def calendar() -> rx.Component:
    """Every habit's days, or, with a habit selected, that habit's own."""
    s = HabitsState
    legend = rx.hstack(
        rx.text("Less", size="1", color="var(--gray-10)"),
        *[rx.box(width="11px", height="11px", border_radius="3px",
                 background=rx.cond(s.calendar_limits, r, g)) for g, r in zip(GREENS, REDS)],
        rx.text("More", size="1", color="var(--gray-10)"), spacing="1", align="center")
    close = rx.hstack(rx.text("All habits", size="1"), rx.icon("x", size=14), id="pa-back", align="center",
                      spacing="1", cursor="pointer", color="var(--gray-10)", padding="3px 8px",
                      border_radius="999px", border=f"1px solid {C['line']}",
                      _hover={"color": "var(--gray-12)"}, on_click=s.unselect)
    title = rx.cond(s.selected != "",
                    rx.hstack(habit_icon(s.habit, 16), rx.text(s.habit.name, size="3", weight="bold"),
                              align="center", spacing="2"),
                    rx.text("Every day", size="3", weight="bold"))
    return card(rx.vstack(
        rx.hstack(title, rx.spacer(), rx.cond(s.selected != "", close, legend), width="100%", align="center"),
        rx.cond(s.selected != "", year_grid(s.days), year_grid(s.weeks)),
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


def check_button(r: HabitRow, big: bool = False) -> rx.Component:
    """Tick today. A good habit done today stays ticked; a limit can be logged again."""
    size = "40px" if big else "30px"
    done = r.done_today & ~r.limit
    busy = HabitsState.ticking == r.id
    return rx.box(
        rx.cond(busy, rx.spinner(size="2"),
                rx.cond(done, rx.icon("check", size=18 if big else 16, color=C["ink"]),
                        rx.cond(r.limit, rx.icon("plus", size=18 if big else 16, color=r.colour),
                                rx.icon("check", size=18 if big else 16, color=r.colour)))),
        width=size, height=size, border_radius="50%", display="flex", align_items="center", justify_content="center",
        flex_shrink="0", background=rx.cond(done, r.colour, "transparent"), border="2px solid", border_color=r.colour,
        cursor="pointer", opacity=rx.cond(busy, "0.7", "1"),
        _hover={"filter": "brightness(1.15)"},
        title=rx.cond(done, "Done today: click to remove", rx.cond(r.limit, "Log one now", "Done today?")),
        on_click=HabitsState.press(r.id, r.name, r.colour).stop_propagation.prevent_default,
    )


def dot(r: HabitRow, d: Dot) -> rx.Component:
    """One of the last 14 days: filled if logged, outlined today; click to log it or remove it (asks first)."""
    return rx.box(
        width="100%", aspect_ratio="1", border_radius="25%", background=d.colour,
        border=rx.cond(d.state == "today", "1.5px dashed", "1.5px solid"),
        border_color=rx.cond(d.state == "done", d.colour, rx.cond(d.state == "today", r.colour, "transparent")),
        cursor=rx.cond(d.state == "future", "default", "pointer"), title=d.tip,
        _hover={"filter": "brightness(1.25)"},
        on_click=HabitsState.ask(r.id, r.name, d.iso, d.state, r.colour).stop_propagation.prevent_default,
    )


def fortnight(r: HabitRow) -> rx.Component:
    return rx.grid(
        rx.foreach(HabitsState.fortnight_heads,
                   lambda h: rx.text(h, size="1", color="var(--gray-9)", text_align="center", line_height="1")),
        rx.foreach(r.fortnight, lambda d: dot(r, d)),
        grid_template_columns="repeat(7, minmax(0, 22px))", justify_content="space-between",
        row_gap="4px", column_gap="4px", width="100%")


def habit_card(r: HabitRow) -> rx.Component:
    s = HabitsState
    chosen = s.selected == r.slug
    dim = (s.selected != "") & ~chosen
    return card(rx.vstack(
        rx.hstack(habit_icon(r, 18),
                  rx.text(r.name, size="3", weight="bold", white_space="nowrap", overflow="hidden",
                          text_overflow="ellipsis", flex="1", min_width="0"),
                  check_button(r), align="center", width="100%", spacing="2"),
        rx.hstack(state_badge(r), rx.spacer(),
                  rx.text(r.big, size="1", weight="bold", color="var(--gray-11)"),
                  rx.text(r.big_label, size="1", color="var(--gray-9)"), align="center", spacing="1",
                  width="100%"),
        fortnight(r),
        spacing="3"),
        padding="14px 16px", border_top="3px solid", border_top_color=r.colour, cursor="pointer",
        outline=rx.cond(chosen, "2px solid " + r.colour, "none"), outline_offset="-1px",
        opacity=rx.cond(dim, "0.35", "1"), filter=rx.cond(dim, "grayscale(1)", "none"),
        _hover={"background": "#353532", "opacity": "1", "filter": "none"},
        transition="background 120ms, opacity 160ms, filter 160ms",
        on_click=s.select(r.slug))


def confirm_dialog() -> rx.Component:
    """'Log Gym on Tue 8 Dec?' / 'Remove…?' before a day on a card changes."""
    return rx.alert_dialog.root(rx.alert_dialog.content(
        rx.hstack(rx.box(width="10px", height="10px", border_radius="50%", background=HabitsState.confirm_colour),
                  rx.alert_dialog.title(HabitsState.confirm_text, size="4", margin="0"), align="center", spacing="3"),
        rx.cond(HabitsState.confirm_remove,
                rx.alert_dialog.description("It goes to Notion's trash, where you can restore it for 30 days.",
                                            size="2", color="var(--gray-11)", padding_top="8px")),
        rx.hstack(
            rx.alert_dialog.cancel(rx.button("Cancel", variant="soft", color_scheme="gray")),
            rx.alert_dialog.action(rx.button(rx.cond(HabitsState.confirm_remove, "Remove", "Log it"),
                                             color_scheme=rx.cond(HabitsState.confirm_remove, "red", "orange"),
                                             on_click=HabitsState.confirm)),
            justify="end", spacing="3", padding_top="16px", width="100%"),
        max_width="400px", background=C["box"]),
        open=HabitsState.confirm_open, on_open_change=HabitsState.set_confirm_open)


def group(g: HabitGroup) -> rx.Component:
    return rx.vstack(
        rx.text(g.name, size="2", weight="bold", color="var(--gray-10)"),
        rx.grid(rx.foreach(g.rows, habit_card), columns=rx.breakpoints(initial="2", md="3", lg="4"),
                spacing="4", width="100%"),
        spacing="2", width="100%")


# ── one day ────────────────────────────────────────────────────────────────

def day_item(i: DayItem) -> rx.Component:
    busy = HabitsState.ticking == i.id
    locked = i.done & ~i.limit
    return rx.hstack(
        habit_icon(i, 16),
        rx.text(i.name, size="3", flex="1"),
        rx.cond(i.limit & (i.count > 0), rx.hstack(
            rx.text(i.count.to_string() + "×", size="1", color="var(--gray-10)"),
            rx.icon("minus", size=14, color="var(--gray-10)", cursor="pointer", title="Remove one",
                    on_click=HabitsState.ask_remove_in_day(i.id, i.name, i.colour)),
            spacing="2", align="center")),
        rx.box(
            rx.cond(busy, rx.spinner(size="1"),
                    rx.cond(locked, rx.icon("check", size=14, color=C["ink"]),
                            rx.cond(i.limit, rx.icon("plus", size=14, color=i.colour),
                                    rx.icon("check", size=14, color=i.colour)))),
            width="28px", height="28px", border_radius="50%", display="flex", align_items="center",
            justify_content="center", border="2px solid", border_color=i.colour,
            background=rx.cond(locked, i.colour, "transparent"),
            cursor="pointer", title=rx.cond(locked, "Logged: click to remove", "Click to log"),
            on_click=HabitsState.press_in_day(i.id, i.name, i.colour),
            _hover={"filter": "brightness(1.2)"}),
        align="center", spacing="3", width="100%", padding_y="6px", border_bottom=f"1px solid {C['line']}")


def day_dialog() -> rx.Component:
    return rx.dialog.root(rx.dialog.content(
        rx.dialog.title(HabitsState.day_label),
        rx.cond(HabitsState.day_future,
                rx.text("That day hasn't happened yet.", size="2", color="var(--gray-11)"),
                rx.vstack(rx.foreach(HabitsState.day_items, day_item), spacing="0", width="100%",
                          max_height="60vh", overflow_y="auto")),
        rx.hstack(rx.text("Click a ticked one to remove it.", size="1", color="var(--gray-9)"), rx.spacer(),
                  rx.dialog.close(rx.button("Done", size="2")), width="100%", align="center", padding_top="14px"),
        max_width="420px", background=C["box"]),
        open=HabitsState.day_open, on_open_change=HabitsState.set_day_open)


# ── patterns ───────────────────────────────────────────────────────────────

def week_by_week() -> rx.Component:
    """Days logged each week, stacked by category."""
    s = HabitsState
    return card(rx.vstack(
        rx.hstack(card_title("Week by week"), rx.spacer(),
                  rx.text("days logged, by category", size="1", color="var(--gray-10)", white_space="nowrap"),
                  width="100%", align="center"),
        rx.recharts.bar_chart(
            rx.foreach(s.trend_series, lambda c: rx.recharts.bar(data_key=c["name"], name=c["name"], stack_id="a",
                                                                fill=c["colour"])),
            rx.recharts.x_axis(data_key="week", tick=TICK, axis_line=False, tick_line=False, interval=1),
            rx.recharts.y_axis(hide=True, allow_decimals=False),
            rx.recharts.legend(icon_type="circle", icon_size=8, wrapper_style={"fontSize": 12}),
            rx.recharts.graphing_tooltip(cursor={"fill": "rgba(255,255,255,0.04)"}),
            data=s.trend_stacked, width="100%", height=230, bar_category_gap="22%"),
        spacing="2", width="100%"), height="100%")


def targets_met() -> rx.Component:
    """The share of weekly targets met, week after week."""
    s = HabitsState
    return card(rx.vstack(
        rx.hstack(card_title("Targets met"), rx.spacer(), rx.text("% each week", size="1", color="var(--gray-10)", white_space="nowrap"),
                  width="100%", align="center"),
        rx.recharts.area_chart(
            rx.recharts.area(data_key="met", name="Targets met %", stroke=C["green"], fill=C["green"] + "2e", stroke_width=2, type_="monotone"),
            rx.recharts.x_axis(data_key="week", tick=TICK, axis_line=False, tick_line=False, interval=3),
            rx.recharts.y_axis(hide=True, domain=[0, 100]),
            rx.recharts.graphing_tooltip(cursor=False),
            data=s.trend_met, width="100%", height=230),
        spacing="2", width="100%"), height="100%")


def momentum_chart() -> rx.Component:
    """Each habit's last 4 weeks against the 4 before: up in green, down in red."""
    s = HabitsState
    return card(rx.vstack(
        rx.hstack(card_title("Momentum"), rx.spacer(),
                  rx.text("last 4 weeks vs 4 before", size="1", color="var(--gray-10)", white_space="nowrap"),
                  width="100%", align="center"),
        rx.recharts.bar_chart(
            rx.recharts.bar(rx.foreach(s.momentum, lambda m: rx.recharts.cell(fill=m["fill"])),
                            data_key="change", name="Days, change", radius=3),
            rx.recharts.reference_line(x=0, stroke=C["line"]),
            rx.recharts.x_axis(type_="number", hide=True),
            rx.recharts.y_axis(data_key="name", type_="category", width=150, axis_line=False, tick_line=False,
                               tick=TICK, interval=0),
            rx.recharts.graphing_tooltip(cursor=False),
            data=s.momentum, layout="vertical", width="100%", height=260, bar_category_gap="22%"),
        spacing="2", width="100%"), height="100%")


def hours_chart() -> rx.Component:
    """The hours of the day you log at."""
    s = HabitsState
    return card(rx.vstack(
        card_title("Time of day"),
        rx.cond(s.has_hours,
                rx.recharts.bar_chart(
                    rx.recharts.bar(data_key="logs", name="Logs", fill=C["azure"], radius=2),
                    rx.recharts.x_axis(data_key="hour", tick=TICK, axis_line=False, tick_line=False, interval=5),
                    rx.recharts.y_axis(hide=True, allow_decimals=False),
                    rx.recharts.graphing_tooltip(cursor=False),
                    data=s.hours, width="100%", height=230, bar_category_gap="12%"),
                rx.center(rx.text("No times on your logs yet", size="2", color="var(--gray-10)"), height="230px")),
        spacing="2", width="100%"), height="100%")


def overview() -> rx.Component:
    """Under the cards, with no habit selected."""
    two = rx.breakpoints(initial="1fr", md="3fr 2fr")
    return rx.vstack(
        rx.grid(week_by_week(), targets_met(), grid_template_columns=two, gap="var(--space-4)", width="100%"),
        rx.grid(momentum_chart(), weekday_chart(), hours_chart(),
                grid_template_columns=rx.breakpoints(initial="1fr", md="4fr 3fr 3fr"), gap="var(--space-4)",
                width="100%"),
        rx.cond(HabitsState.compare_ok, compare_chart()),
        spacing="4", width="100%")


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


# ── one habit, selected ────────────────────────────────────────────────────

def stat(x: Stat) -> rx.Component:
    return card(rx.vstack(rx.text(x.value, size="7", weight="bold", line_height="1"),
                          rx.text(x.label, size="1", color="var(--gray-10)"), spacing="2"),
                padding="16px 18px")


def detail_header() -> rx.Component:
    h = HabitsState.habit
    return rx.hstack(
        rx.center(habit_icon(h, 22), width="40px", height="40px", border_radius="var(--radius-3)",
                  background=h.colour + "1f"),
        rx.vstack(rx.heading(h.name, size="6", weight="bold"),
                  rx.text(HabitsState.habit_meta, size="2", color="var(--gray-11)"), spacing="1"),
        state_badge(h),
        rx.spacer(),
        rx.text(rx.cond(h.limit, "Log one now", rx.cond(h.done_today, "Done today ✓", "Done today?")),
                size="2", color="var(--gray-11)"),
        check_button(h, big=True),
        spacing="4", align="center", width="100%")


def weekly() -> rx.Component:
    s = HabitsState
    return card(rx.vstack(
        rx.hstack(rx.text("Each week", size="3", weight="bold"), rx.spacer(),
                  rx.text("dashed: " + rx.cond(s.habit_limit, "limit", "target"), size="1",
                          color="var(--gray-10)"), width="100%", align="center"),
        rx.recharts.bar_chart(
            rx.recharts.bar(data_key="count", name="Logged", fill=s.habit.colour, radius=3),
            rx.recharts.reference_line(y=s.per_week.to_string(), stroke=C["muted"], stroke_dasharray="4 4"),
            rx.recharts.x_axis(data_key="week", tick=TICK, axis_line=False, tick_line=False, interval=3),
            rx.recharts.y_axis(hide=True, allow_decimals=False),
            rx.recharts.graphing_tooltip(cursor=False),
            data=s.weekly, width="100%", height=220, bar_category_gap="18%"),
        spacing="3", width="100%"), height="100%")


def when() -> rx.Component:
    s = HabitsState
    return card(rx.vstack(
        rx.text("When", size="3", weight="bold"),
        rx.recharts.bar_chart(
            rx.recharts.bar(data_key="share", name="% of those days", fill=s.habit.colour, radius=3),
            rx.recharts.x_axis(data_key="day", tick=TICK, axis_line=False, tick_line=False),
            rx.recharts.y_axis(hide=True),
            rx.recharts.graphing_tooltip(cursor=False),
            data=s.weekday_share, width="100%", height=110),
        rx.cond(s.has_times, rx.recharts.bar_chart(
            rx.recharts.bar(data_key="count", name="Logs", fill=C["faint"], radius=3),
            rx.recharts.x_axis(data_key="part", tick=TICK, axis_line=False, tick_line=False),
            rx.recharts.y_axis(hide=True, allow_decimals=False),
            rx.recharts.graphing_tooltip(cursor=False),
            data=s.times, width="100%", height=100)),
        spacing="2", width="100%"), height="100%")


def detail() -> rx.Component:
    """Under the cards, with a habit selected: the same as its own page used to show."""
    return rx.vstack(
        detail_header(),
        rx.grid(rx.foreach(HabitsState.stats, stat), grid_template_columns="repeat(auto-fit, minmax(150px, 1fr))",
                gap="var(--space-4)", width="100%"),
        rx.grid(weekly(), when(), grid_template_columns=rx.breakpoints(initial="1fr", md="3fr 2fr"),
                gap="var(--space-4)", width="100%"),
        spacing="4", width="100%", class_name="pa-in")


def habits() -> rx.Component:
    return frame(
        "habits",
        page_header("habits", "Since " + HabitsState.since, rx.cond(HabitsState.sample, sample_badge())),
        blocks(),
        day_dialog(),
        confirm_dialog(),
        filters(),
        calendar(),
        today_strip(),
        rx.grid(rx.foreach(HabitsState.rows, habit_card), columns=rx.breakpoints(initial="2", md="3", lg="4"),
                spacing="4", width="100%"),
        rx.cond(HabitsState.selected != "", detail(),
                overview()),
    )
