"""Tracking: one day at the top, then three tiles that choose what's below: your habits (a calendar and
every habit; click one and the page turns to it), your sleep, your screen time, their analysis together (analysis.py).
Everything shown comes from HabitsState (your data once fetched, invented samples until then)."""
import reflex as rx

from ..layout import card, card_title, frame, page_header, sample_badge
from ..habits_data import DAY_TYPES
from ..icons import FALLBACKS
from ..state import (CategoryChip, Cell, DayHabit, DayItem, DayNote, Dot, HabitRow, HabitsState,
                     SleepStage, Stat, TypeCount, Week)
from ..theme import C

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


# ── filter ─────────────────────────────────────────────────────────────────

def chip(label, active, c=None, icon: str = "") -> rx.Component:
    """A filter chip; a category chip shows its category's icon."""
    return rx.hstack(
        habit_icon(c, 14) if c is not None else rx.icon(icon, size=14, color="var(--gray-10)") if icon else rx.fragment(),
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
        rx.box(chip("All", (HabitsState.category == "") & ~HabitsState.by_type), on_click=HabitsState.set_category("")),
        rx.foreach(HabitsState.categories, one),
        rx.box(width="1px", height="18px", background=C["line"], margin="0 4px", class_name="pa-wide"),
        rx.box(chip("Day type", HabitsState.by_type, icon="calendar-days"), on_click=HabitsState.show_types, id="pa-by-type"),
        spacing="2", wrap="wrap", align="center")


# ── calendar ───────────────────────────────────────────────────────────────

def day_habit(x: DayHabit) -> rx.Component:
    return rx.hstack(rx.box(width="7px", height="7px", border_radius="50%", background=x.colour, flex_shrink="0"),
                     rx.text(x.name, size="2"), align="center", spacing="2")


SQ = "15px"
DOT = "rgba(255,255,255,0.7)"           # on the days marked as logged


def cell(c: Cell) -> rx.Component:
    focused = HabitsState.day_iso == c.iso
    square = rx.center(
        rx.cond(c.checked & ~c.typed, rx.box(width="4px", height="4px", border_radius="50%", background=DOT)),
        background=c.colour,
        width=SQ, height=SQ, border_radius="3px", cursor="pointer",
        outline=rx.cond(focused, "2px solid var(--gray-12)", "none"), outline_offset="1px",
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
                    rx.cond(~c.checked, rx.text("Not marked as logged", size="1", color=C["amber"])),
                    rx.text("Click to see this day", size="1", color="var(--gray-9)"),
                    spacing="2", min_width="180px"),
                side="top", size="1", background=C["box"], border=f"1px solid {C['line']}",
                padding="10px 12px"),
            open_delay=60, close_delay=0,
        ),
    )


def week(w: Week, square=cell) -> rx.Component:
    """One column: its month label, then Monday to Sunday."""
    return rx.fragment(
        rx.box(rx.text(w.label, size="1", color="var(--gray-10)", white_space="nowrap"), height="16px", width="0",
               overflow="visible"),
        rx.foreach(w.cells, square))


def year_grid(weeks, square=cell) -> rx.Component:
    """Weeks left to right, the newest on the right; days top to bottom. The squares are always
    the same size: a long history scrolls sideways and opens on the newest weeks, a short one
    sits on the right. The weekday labels stay put."""
    labels = rx.grid(rx.box(height="16px"),
                     *[rx.text(t, size="1", color="var(--gray-10)", height=SQ, line_height=SQ)
                       for t in ["Mon", "", "Wed", "", "Fri", "", "Sun"]],
                     grid_template_rows=f"16px repeat(7, {SQ})", gap="3px", flex_shrink="0", width="30px")
    squares = rx.grid(rx.foreach(weeks, lambda w: week(w, square)),
                      grid_template_rows=f"16px repeat(7, {SQ})", grid_auto_flow="column",
                      grid_auto_columns=SQ, gap="3px", direction="ltr", width="max-content")
    return rx.hstack(
        labels,
        rx.box(squares, overflow_x="auto", direction="rtl", flex="1", min_width="0", padding="3px 3px 6px",
               class_name="pa-scroll"),
        spacing="2", width="100%", align="start")


def calendar() -> rx.Component:
    """Every habit's days, or, with a habit selected, that habit's own."""
    s = HabitsState
    legend = rx.hstack(
        rx.center(rx.box(width="4px", height="4px", border_radius="50%", background=DOT),
                  width="11px", height="11px", border_radius="3px", background=GREENS[0]),
        rx.text("Logged", size="1", color="var(--gray-10)", margin_right="6px", white_space="nowrap"),
        rx.text("Less", size="1", color="var(--gray-10)"),
        *[rx.box(width="11px", height="11px", border_radius="3px",
                 background=rx.cond(s.calendar_limits, r, g)) for g, r in zip(GREENS, REDS)],
        rx.text("More", size="1", color="var(--gray-10)"), spacing="1", align="center")
    def kind(t: TypeCount):
        return rx.hstack(rx.box(width="11px", height="11px", border_radius="3px", background=t.colour),
                         rx.text(t.name, size="1", color="var(--gray-11)"),
                         rx.text(t.days, size="1", color="var(--gray-9)"), spacing="1", align="center")
    legend = rx.cond(s.by_type, rx.hstack(rx.foreach(s.type_counts, kind), spacing="3", row_gap="4px", wrap="wrap",
                                          justify="end"), legend)
    close = rx.hstack(rx.text("All habits", size="1"), rx.icon("x", size=14), id="pa-back", align="center",
                      spacing="1", cursor="pointer", color="var(--gray-10)", padding="3px 8px",
                      border_radius="999px", border=f"1px solid {C['line']}",
                      _hover={"color": "var(--gray-12)"}, on_click=s.unselect)
    title = rx.cond(s.selected != "",
                    rx.hstack(habit_icon(s.habit, 16), rx.text(s.habit.name, size="3", weight="bold"),
                              align="center", spacing="2"),
                    rx.text("Every day", size="3", weight="bold", white_space="nowrap"))
    return card(rx.vstack(
        rx.hstack(title, rx.spacer(), rx.cond(s.selected != "", close, legend), width="100%", align="center"),
        rx.cond(s.selected != "", year_grid(s.days), year_grid(s.weeks)),
        spacing="4"), width="100%")


# ── every habit ────────────────────────────────────────────────────────────

def state_badge(r: HabitRow) -> rx.Component:
    def badge(scheme):
        return rx.badge(r.state, color_scheme=scheme, variant="soft", radius="full")
    return rx.box(rx.match(r.scheme, ("red", badge("red")), ("amber", badge("amber")),
                           ("grass", badge("grass")), badge("gray")), title=r.note)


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
                   lambda h: rx.text(h, size="1", color="var(--gray-9)", text_align="center", line_height="1",
                                     class_name="pa-day")),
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
                          text_overflow="ellipsis", flex="1", min_width="0", class_name="pa-name"),
                  check_button(r), align="center", width="100%", spacing="2"),
        rx.hstack(state_badge(r), rx.spacer(),
                  rx.text(r.big, size="1", weight="bold", color="var(--gray-11)"),
                  rx.text(r.big_label, size="1", color="var(--gray-9)", class_name="pa-wide"), align="center", spacing="1",
                  width="100%"),
        fortnight(r),
        spacing="3"),
        padding="14px 16px", border_top="3px solid", border_top_color=r.colour, cursor="pointer",
        outline=rx.cond(chosen, "2px solid " + r.colour, "none"), outline_offset="-1px",
        opacity=rx.cond(dim, "0.35", "1"), filter=rx.cond(dim, "grayscale(1)", "none"),
        _hover={"background": "#353532", "opacity": "1", "filter": "none"},
        transition="background 120ms, opacity 160ms, filter 160ms",
        class_name=rx.cond(dim, "pa-dim", ""),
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


# ── one day, at the top ────────────────────────────────────────────────────

def section(title: str, *children, **props) -> rx.Component:
    return rx.vstack(rx.text(title, size="1", weight="medium", color="var(--gray-9)", text_transform="uppercase",
                             letter_spacing="0.04em"),
                     *children, spacing="2", width="100%", **props)


def done_chip(i: DayItem) -> rx.Component:
    """A habit logged on the day: click for its note, its minutes, or to remove it."""
    chosen = HabitsState.selected == i.slug
    return rx.hstack(
        habit_icon(i, 14),
        rx.text(i.name, size="2", color="var(--gray-12)", white_space="nowrap"),
        rx.cond(i.count > 1, rx.text(i.count.to_string() + "×", size="1", color="var(--gray-10)")),
        rx.cond(i.info != "", rx.text(i.info, size="1", color="var(--gray-10)", white_space="nowrap", overflow="hidden",
                                      text_overflow="ellipsis", max_width="180px")),
        rx.icon("check", size=13, color=i.colour),
        align="center", spacing="2", padding="4px 10px", border_radius="999px", cursor="pointer",
        border=rx.cond(chosen, "2px solid", "1px solid"), border_color=i.colour, background=C["box"],
        title="Click to edit the note or remove it", _hover={"filter": "brightness(1.2)"},
        on_click=HabitsState.open_log(i.id, i.name, i.colour))


def log_dialog() -> rx.Component:
    """A logged habit's window: note and minutes, one block per log of that day."""
    s = HabitsState
    def field(label: str, value, i, name: str, kind: str = "number"):
        return rx.vstack(rx.text(label, size="1", color="var(--gray-10)"),
                         rx.input(type=kind, value=value, on_change=lambda v: s.set_log(i, name, v), size="2", width="100%",
                                  custom_attrs={"aria-label": label, **({"min": "0", "step": "any"} if kind == "number" else {})}),
                         spacing="1", width="100%")

    def one(x, i):
        return rx.vstack(
            rx.cond(s.log_entries.length() > 1,
                    rx.text(rx.cond(x.time != "", x.time, "Log " + (i + 1).to_string()), size="1", color="var(--gray-10)")),
            rx.text_area(placeholder="Note (optional)", value=x.note, on_change=lambda v: s.set_log(i, "note", v), size="2",
                         width="100%", rows="3"),
            rx.grid(
                rx.cond(s.log_health, field("Started", x.time, i, "time", kind="time")),
                field("Minutes", x.minutes, i, "minutes"),
                rx.cond(s.log_health, rx.fragment(field("Distance, km", x.distance, i, "distance"),
                                                  field("Heart rate, average", x.heart, i, "heart"),
                                                  field("Active calories", x.calories, i, "calories"))),
                columns="2", gap="10px 14px", width="100%"),
            spacing="2", width="100%")
    return rx.dialog.root(rx.dialog.content(
        rx.hstack(rx.box(width="10px", height="10px", border_radius="50%", background=s.log_colour, flex_shrink="0"),
                  rx.dialog.title(s.log_name, size="4", margin="0"),
                  rx.text(s.day_title + ", " + s.day_date, size="1", color="var(--gray-10)"), align="center", spacing="3"),
        rx.vstack(rx.foreach(s.log_entries, one), spacing="4", width="100%", padding_top="14px"),
        rx.hstack(rx.button("Remove", variant="ghost", color_scheme="red", on_click=s.remove_log), rx.spacer(),
                  rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")),
                  rx.button("Save", on_click=s.save_log, loading=s.log_saving),
                  align="center", spacing="3", padding_top="18px", width="100%"),
        max_width="440px", background=C["box"], aria_describedby=""),
        open=s.log_open, on_open_change=s.set_log_open)


def log_menu() -> rx.Component:
    """'+ Log habit': every habit not logged that day (limits can be logged again)."""
    s = HabitsState
    def option(i: DayItem):
        return rx.hstack(habit_icon(i, 15), rx.text(i.name, size="2", flex="1"),
                         rx.cond(i.limit, rx.icon("plus", size=13, color="var(--gray-9)")),
                         align="center", spacing="2", width="100%", padding="6px 8px", border_radius="6px",
                         cursor="pointer", _hover={"background": "var(--gray-a4)"},
                         on_click=s.log_on_day(i.id, i.name))
    return rx.popover.root(
        rx.popover.trigger(rx.button(rx.icon("plus", size=14), "Log habit", size="1", variant="soft",
                                     color_scheme="gray", loading=s.ticking != "", disabled=s.day_future)),
        rx.popover.content(rx.vstack(rx.foreach(s.day_todo, option), spacing="0", width="230px",
                                     max_height="320px", overflow_y="auto"),
                           side="bottom", align="start", background=C["box"], padding="6px"),
    )


SLEEP = "#5b83d8"
SCREEN = C["orange"]


def quiet_button(icon: str, text, on_click) -> rx.Component:
    return rx.button(rx.icon(icon, size=13), text, size="1", variant="ghost", color_scheme="gray", on_click=on_click)


DAY_WORDS = ["Bad", "Meh", "OK", "Good", "Great"]


def day_taps(label: str, value, side: str) -> rx.Component:
    """How it went as a small meter: tap a step, Bad to Great (20 to 100 in Notion)."""
    def step(n: int, word: str):
        return rx.box(rx.box(height="8px", width="100%", border_radius="3px",
                             background=rx.cond(value >= n, C["green"], "var(--gray-a5)")),
                      padding="7px 0", flex="1", cursor="pointer", title=word, on_click=HabitsState.rate_day(side, n),
                      _hover={"filter": "brightness(1.25)"}, role="button",
                      custom_attrs={"aria-label": f"{label}: {word}", "aria-pressed": value == n})
    word = rx.match(value, *[(n, w) for n, w in enumerate(DAY_WORDS, 1)], "–")
    return rx.vstack(
        rx.hstack(rx.text(label, size="1", color="var(--gray-10)"),
                  rx.text(word, size="1", weight="medium", color=rx.cond(value > 0, "var(--gray-12)", "var(--gray-9)")),
                  spacing="2", align="center"),
        rx.hstack(*[step(n, w) for n, w in enumerate(DAY_WORDS, 1)], spacing="0", gap="3px", width="100%"),
        spacing="0", flex="1", min_width="0")


def the_day() -> rx.Component:
    """How it went on one line, work and life apart; under it the note, and the energy of the days that have it."""
    s = HabitsState
    def energy(label: str, value):
        return rx.cond(value != "", rx.text(label + " " + value, size="1", color="var(--gray-10)", white_space="nowrap"))
    return rx.vstack(
        rx.hstack(day_taps("Work", s.work_level, "work"), day_taps("Life", s.life_level, "life"),
                  rx.icon_button(rx.icon("pencil", size=14), size="1", variant="ghost", color_scheme="gray",
                                 title=rx.cond(s.ci_note != "", "Edit note", "Add a note"), aria_label="Note",
                                 id="pa-note", on_click=s.open_checkin(False)),
                  align="center", spacing="4", width="100%"),
        rx.cond((s.ci_note != "") | (s.ci_morning != "") | (s.ci_evening != ""), rx.hstack(
            rx.cond(s.ci_note != "", rx.text(s.ci_note, size="1", color="var(--gray-11)", margin_right="6px")),
            energy("Energy, morning", s.ci_morning), energy("Energy, evening", s.ci_evening),
            wrap="wrap", spacing="3", row_gap="2px")),
        spacing="1", width="100%")


def logged_box() -> rx.Component:
    """"This day is logged": what isn't here wasn't done. Logging a habit ticks it by itself."""
    s = HabitsState
    return rx.hstack(
        rx.center(rx.cond(s.day_logged, rx.icon("check", size=12, color=C["ink"])), width="16px", height="16px",
                  border_radius="4px", border="1px solid", border_color=rx.cond(s.day_logged, C["green"], C["faint"]),
                  background=rx.cond(s.day_logged, C["green"], "transparent"), flex_shrink="0"),
        rx.text("Logged", size="2", color=rx.cond(s.day_logged, "var(--gray-12)", "var(--gray-11)")),
        align="center", spacing="2", cursor="pointer", on_click=s.toggle_logged, role="checkbox", id="pa-logged",
        custom_attrs={"aria-checked": s.day_logged}, title="This day is logged: what isn't here wasn't done")


NOTE_ICONS = {"journal": "notebook-pen", "people": "users", "movie": "clapperboard"}


def note_line(n: DayNote) -> rx.Component:
    icon = rx.match(n.kind, *[(k, rx.icon(v, size=15, color="var(--gray-10)")) for k, v in NOTE_ICONS.items()],
                    rx.icon("file-text", size=15, color="var(--gray-10)"))
    return rx.link(
        rx.hstack(icon, rx.text(n.title, size="2", color="var(--gray-12)", min_width="0",
                                white_space="nowrap", overflow="hidden", text_overflow="ellipsis"),
                  rx.text(n.meta, size="1", color="var(--gray-10)", white_space="nowrap", max_width="60%", flex_shrink="0",
                          overflow="hidden", text_overflow="ellipsis"),
                  align="center", spacing="2", width="100%"),
        href=n.url, is_external=True, underline="none", width="100%", padding="5px 6px", border_radius="6px",
        _hover={"background": "var(--gray-a3)"})


def where_pill() -> rx.Component:
    """Where you were that day; click it to say you were somewhere else."""
    s = HabitsState
    return rx.hstack(
        rx.cond(s.where_flag != "", rx.text(s.where_flag, size="3", line_height="1"),
                rx.icon("map-pin", size=14, color="var(--gray-10)")),
        rx.text(rx.cond(s.where != "", s.where, "Where were you?"), size="2",
                color=rx.cond(s.where != "", "var(--gray-12)", "var(--gray-10)")),
        align="center", spacing="2", padding="5px 12px", border_radius="999px", background="var(--gray-a3)",
        cursor="pointer", _hover={"background": "var(--gray-a4)"}, on_click=s.open_where, title=s.where_why,
        role="button", aria_label="Where you were")


def type_pill() -> rx.Component:
    """What kind of day it was, next to where you were; click it to say it (more than one is fine)."""
    s = HabitsState
    def option(name: str, icon: str, colour: str):
        on = s.day_types.contains(name)
        return rx.hstack(rx.icon(icon, size=15, color=colour), rx.text(name, size="2", flex="1"),
                         rx.cond(on, rx.icon("check", size=14, color=colour)),
                         align="center", spacing="2", width="100%", padding="6px 8px", border_radius="6px", cursor="pointer",
                         background=rx.cond(on, "var(--gray-a3)", "transparent"), _hover={"background": "var(--gray-a4)"},
                         on_click=s.toggle_type(name), role="menuitemcheckbox", custom_attrs={"aria-checked": on})
    shown = [rx.cond(s.day_types.contains(n), rx.icon(i, size=14, color=c)) for n, i, c in DAY_TYPES]
    return rx.popover.root(
        rx.popover.trigger(rx.hstack(
            rx.cond(s.day_types.length() > 0, rx.fragment(*shown), rx.icon("calendar-days", size=14, color="var(--gray-10)")),
            rx.text(rx.cond(s.day_types.length() > 0, s.day_types.join(" + "), "Day type"), size="2", white_space="nowrap",
                    color=rx.cond(s.day_types.length() > 0, "var(--gray-12)", "var(--gray-10)")),
            align="center", spacing="2", padding="5px 12px", border_radius="999px", background="var(--gray-a3)",
            cursor="pointer", _hover={"background": "var(--gray-a4)"}, role="button", id="pa-type", aria_label="Day type")),
        rx.popover.content(rx.vstack(*[option(*t) for t in DAY_TYPES], spacing="0", gap="2px", width="170px"),
                           side="bottom", align="start", background=C["box"], padding="6px"))


def where_dialog() -> rx.Component:
    s = HabitsState
    def pick(c) -> rx.Component:
        return rx.button(c, size="2", radius="full", variant=rx.cond(s.where_city == c, "solid", "soft"),
                         color_scheme="gray", on_click=s.save_where(c), disabled=s.where_saving)
    return rx.dialog.root(rx.dialog.content(
        rx.dialog.title(rx.cond(s.day_is_today, "Where are you?", "Where were you on " + s.day_date + "?"), size="4"),
        rx.vstack(
            rx.cond(s.where != "", rx.text(s.where + rx.cond(s.where_why != "", ", " + s.where_why, ""), size="2",
                                           color="var(--gray-11)")),
            rx.vstack(
                rx.segmented_control.root(
                    rx.segmented_control.item(rx.cond(s.day_is_today, "Only today", "Only this day"), value="day"),
                    rx.cond(~s.day_is_today, rx.segmented_control.item("Until…", value="until")),
                    rx.segmented_control.item(rx.cond(s.day_is_today, "From today on", "From then on"),
                                              value="still"),
                    value=s.w_span, on_change=s.set_w_span, size="1"),
                rx.cond(s.w_span == "until", rx.hstack(
                    rx.text("Last day there", size="2", color="var(--gray-11)"),
                    rx.input(type="date", value=s.w_until, on_change=s.set_w_until, min=s.day_iso, size="2"),
                    align="center", spacing="3")),
                spacing="3", width="100%"),
            rx.hstack(rx.foreach(s.where_recent, pick), spacing="2", wrap="wrap"),
            rx.form(rx.vstack(
                rx.hstack(rx.input(value=s.w_city, on_change=s.set_w_city, placeholder="Another city", size="2",
                                   flex="1", min_width="0", list="pa-where"),
                          rx.button("Save", type="submit", loading=s.where_saving, disabled=s.w_city == ""),
                          width="100%", spacing="2"),
                rx.cond(s.where_is_new, rx.input(value=s.w_country, on_change=s.set_w_country, size="2", width="100%",
                                                 placeholder="Its country (new city)")),
                spacing="2", width="100%"), on_submit=lambda _: s.save_where(s.w_city), width="100%"),
            rx.el.datalist(rx.foreach(s.where_cities, lambda c: rx.el.option(value=c)), id="pa-where"),
            rx.text("Pick a city to save it. Days you don't set follow your trips and longer stays in Experiences.", size="1", color="var(--gray-9)"),
            rx.cond(s.where_own, rx.button("Take it off this day", size="1", variant="ghost", color_scheme="gray",
                                           on_click=s.save_where(""), disabled=s.where_saving)),
            spacing="4", width="100%", padding_top="4px"),
        max_width="440px", background=C["box"]), open=s.where_open, on_open_change=s.set_where_open)


def day_panel() -> rx.Component:
    """Today by default; any day clicked in the calendar, or ← → from here."""
    s = HabitsState
    arrow = lambda name, delta, pid, off=False: rx.icon_button(            # noqa: E731
        rx.icon(name, size=16), size="1", variant="ghost", color_scheme="gray", id=pid,
        on_click=s.shift_day(delta), disabled=off)
    head = rx.hstack(
        arrow("chevron-left", -1, "pa-prev-day"),
        rx.vstack(rx.text(s.day_title, size="5", weight="bold", line_height="1.1"),
                  rx.text(s.day_date, size="1", color="var(--gray-10)"), spacing="0", min_width="120px"),
        arrow("chevron-right", 1, "pa-next-day", s.day_is_today),
        rx.cond(~s.day_is_today, rx.button("Today", size="1", variant="soft", color_scheme="gray",
                                           on_click=s.go_today)),
        rx.box(class_name="pa-break"),
        rx.cond(~s.day_future, where_pill()),
        rx.cond(~s.day_future, type_pill()),
        rx.spacer(),
        rx.cond(~s.day_future, logged_box()),
        log_menu(),
        align="center", spacing="3", width="100%", class_name="pa-head")
    done = rx.cond(s.day_done.length() > 0, rx.hstack(rx.foreach(s.day_done, done_chip), spacing="2", wrap="wrap"),
                   rx.text("Nothing logged", size="2", color="var(--gray-9)"))
    return card(rx.vstack(
        head,
        rx.grid(rx.vstack(done, rx.cond(s.day_notes.length() > 0,
                                        rx.vstack(rx.foreach(s.day_notes, note_line), spacing="0", width="100%")),
                          spacing="3", width="100%"),
                rx.cond(~s.day_future, the_day()),
                grid_template_columns=rx.breakpoints(initial="minmax(0, 1fr)", md="3fr 2fr"),
                gap="var(--space-4) var(--space-6)", width="100%", align_items="start"),
        spacing="4", width="100%"), width="100%", border_top="3px solid", border_top_color=C["green"])


# ── the tiles: what the page shows under the day ───────────────────────────

def tile(view: str, icon: str, colour: str, label: str, value, note, extra, bars) -> rx.Component:
    """The day in one box, and a tab: tap it and the page below is about that."""
    chosen = HabitsState.view == view
    return rx.box(
        rx.vstack(
            rx.hstack(rx.icon(icon, size=15, color=colour, flex_shrink="0"),
                      rx.text(label, size="2", weight="medium", color=rx.cond(chosen, "var(--gray-12)", "var(--gray-11)")),
                      align="center", spacing="2"),
            rx.hstack(rx.text(value, size="5", weight="bold", line_height="1", white_space="nowrap"),
                      rx.text(note, size="1", color="var(--gray-10)", white_space="nowrap"),
                      align="baseline", spacing="2", row_gap="4px", wrap="wrap"),
            extra, spacing="2", flex="1", min_width="0"),
        rx.hstack(bars, align="end", spacing="0", gap="2px", height="30px", flex_shrink="0", align_self="flex-end",
                  class_name="pa-bars"),
        class_name="pa-tile", on_click=HabitsState.show(view), id=f"pa-view-{view}", role="tab",
        custom_attrs={"aria-selected": chosen}, cursor="pointer", padding="12px 14px", border_radius="var(--radius-4)",
        background=rx.cond(chosen, colour + "1c", "transparent"), border="1px solid",
        border_color=rx.cond(chosen, colour, C["line"]), _hover={"border_color": colour},
        transition="border-color 120ms, background 120ms")


def tiles() -> rx.Component:
    s = HabitsState
    def bar(level, colour, bright):
        return rx.box(width="4px", height=level, min_height="2px", border_radius="2px",
                      background=rx.cond(level == "0%", C["line"], colour), opacity=rx.cond(bright, "1", "0.45"))
    def part(x: SleepStage):
        return rx.box(height="5px", width=x.share, min_width="2px", background=x.colour, border_radius="2px")
    return rx.grid(
        tile("habits", "sprout", C["green"], "Habits", s.done_count.to_string() + " done",
             rx.cond(s.behind.length() > 0, s.behind.length().to_string() + " behind", "all on track"), rx.fragment(),
             rx.foreach(s.habit_bars, lambda x: bar(x.level, C["green"], x.chosen))),
        tile("sleep", "moon", SLEEP, "Sleep", rx.cond(s.sleep_has, s.sleep_hours, "–"),
             rx.cond(s.sleep_has, s.sleep_times, "not logged"),
             rx.cond(s.sleep_stages.length() > 0, rx.hstack(rx.foreach(s.sleep_stages, part), spacing="0", gap="2px",
                                                            width="100%", max_width="220px")),
             rx.foreach(s.sleep_nights, lambda n: bar(n.level, SLEEP, n.chosen))),
        rx.cond(s.screen_any, tile(
            "screen", "smartphone", SCREEN, "Screen time", rx.cond(s.screen_has, s.screen_value, "–"),
            rx.cond(s.screen_has, s.screen_note, rx.cond(s.day_is_today, "tomorrow", "not received")),
            rx.cond(s.screen_parts.length() > 0, rx.hstack(rx.foreach(s.screen_parts, part), spacing="0", gap="2px",
                                                           width="100%", max_width="220px")),
            rx.foreach(s.screen_days, lambda n: bar(n.level, SCREEN, n.chosen)))),
        tile("analysis", "chart-line", C["amber"], "Analysis", s.link_count.to_string() + " links", "found", rx.fragment(),
             rx.foreach(s.link_bars, lambda x: bar(x, C["amber"], True))),
        columns="3", width="100%", role="tablist", class_name=rx.cond(s.screen_any, "pa-tiles pa-four", "pa-tiles"), gap="12px")


def checkin_dialog() -> rx.Component:
    """A note; the sleep fields open only when you want to type them."""
    s = HabitsState
    def row(label: str, control) -> rx.Component:
        return rx.hstack(rx.text(label, size="2", color="var(--gray-11)", width="90px", flex_shrink="0"),
                         control, align="center", width="100%")
    by_hand = rx.vstack(
        row("Slept", rx.hstack(rx.input(type="number", step="any", min="0", max="24", value=s.f_sleep,
                                        on_change=s.set_f_sleep, size="2", width="80px"),
                               rx.text("hours", size="2", color="var(--gray-10)"), align="center")),
        row("Woke up", rx.input(type="time", value=s.f_wake, on_change=s.set_f_wake, size="2", width="120px")),
        spacing="3", width="100%")
    closed = rx.hstack(
        rx.icon("moon", size=15, color=SLEEP),
        rx.text(rx.cond(s.sleep_has, s.sleep_hours + "  " + s.sleep_times, "No sleep logged"), size="2",
                color=rx.cond(s.sleep_has, "var(--gray-12)", "var(--gray-10)")),
        rx.spacer(),
        rx.button(rx.cond(s.sleep_has, "Change", "Add by hand"), size="1", variant="soft", color_scheme="gray",
                  on_click=s.show_by_hand),
        align="center", spacing="2", width="100%")
    return rx.dialog.root(rx.dialog.content(
        rx.dialog.title(s.day_title + ", " + s.day_date, size="4"),
        rx.vstack(
            rx.text_area(placeholder="Note (optional)", value=s.f_note, on_change=s.set_f_note, size="2",
                         width="100%", rows="2"),
            rx.cond(s.f_by_hand, by_hand, closed),
            spacing="4", width="100%", padding_top="8px"),
        rx.hstack(rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")),
                  rx.button("Save", on_click=s.save_checkin, loading=s.ci_saving),
                  justify="end", spacing="3", padding_top="18px", width="100%"),
        max_width="440px", background=C["box"]),
        open=s.ci_open, on_open_change=s.set_ci_open)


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


def habits_view() -> rx.Component:
    s = HabitsState
    return rx.vstack(
        filters(), calendar(),
        rx.grid(rx.foreach(s.rows, habit_card), columns=rx.breakpoints(initial="2", md="3", lg="4"), spacing="4",
                width="100%"),
        rx.cond(s.selected != "", detail(), overview()),
        spacing="4", width="100%")


def habits() -> rx.Component:
    from .analysis import analysis_view
    from .books import page_window              # which page? after ticking the reading habit
    from .screen import screen_view
    from .sleep import sleep_view
    return frame(
        "habits",
        page_header("habits", "Since " + HabitsState.since, rx.cond(HabitsState.sample, sample_badge())),
        page_window(),
        day_panel(),
        tiles(),
        log_dialog(), checkin_dialog(), where_dialog(), confirm_dialog(),
        rx.match(HabitsState.view, ("sleep", sleep_view()), ("screen", screen_view()), ("analysis", analysis_view()), habits_view()),
    )
