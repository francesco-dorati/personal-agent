"""Direction (/direction): for once a month, or when an answer arrives. The ways ahead on one line of
time, the decisions between them, and the goals that need a look."""
import reflex as rx

from ..direction_data import PROGRESS
from ..direction_state import Decision, DirectionState, Goal, Lane, Mark, Tick
from ..layout import delete_button, card, frame, page_header, sample_badge
from ..theme import C, soft
from .network import date_box, label, small, window_head

S = DirectionState
SAND = C["sand"]


def title(text, note="") -> rx.Component:
    return rx.hstack(rx.text(text, size="4", weight="bold"), small(note), align="baseline", spacing="3", wrap="wrap")


# ── the paths ahead ───────────────────────────────────────────────────────

NAMES = "150px"


def track(*children) -> rx.Component:
    return rx.box(rx.box(position="absolute", left=S.today_at, top="-6px", bottom="-6px", width="1px", background=soft(SAND, "90")),
                  *children, position="relative", flex="1", min_width="0", height="26px")


def lane(x: Lane) -> rx.Component:
    def mark(m: Mark) -> rx.Component:
        return rx.box(position="absolute", left=m.at, top="7px", width="12px", height="12px", border_radius="50%", background=x.colour, title=m.title,
                      transform="translateX(-50%)", cursor="pointer", border=f"2px solid {C['box']}", on_click=S.see_application(m.id),
                      _hover={"transform": "translateX(-50%) scale(1.3)"})
    return rx.hstack(
        rx.vstack(rx.hstack(rx.text(x.title, size="2", weight="medium", line_height="1.2"), rx.cond(x.count > 0, small(x.count)), spacing="2", align="baseline"),
                  small(x.note, line_height="1.2"), spacing="0", width=NAMES, flex_shrink="0", class_name="pa-lane"),
        track(rx.cond(x.width != "0%", rx.box(position="absolute", left=x.left, width=x.width, top="4px", height="18px", border_radius="5px",
                                               background=rx.cond(x.open, "transparent", x.colour), border="1.5px solid", border_color=x.colour,
                                               border_style=rx.cond(x.open, "dashed", "solid"), opacity=rx.cond(x.open, "0.75", "0.55"))),
              rx.foreach(x.marks, mark)),
        align="center", spacing="3", width="100%")


def paths() -> rx.Component:
    def tick(t: Tick) -> rx.Component:
        return small(t.label, position="absolute", left=t.at, white_space="nowrap")

    def goal(m: Mark) -> rx.Component:
        return rx.box(rx.icon("flag", size=15, color=C["green"], fill=soft(C["green"], "60")), position="absolute", left=m.at, top="5px", title=m.title,
                      cursor="pointer", on_click=S.open_goal(m.id))
    return card(rx.vstack(
        rx.hstack(title("The ways ahead"), rx.spacer(), rx.link(small("Applications", color=C["peach"]), href="/network"), width="100%", align="center"),
        rx.box(rx.vstack(
            rx.hstack(rx.box(width=NAMES, flex_shrink="0"), rx.box(rx.foreach(S.ticks, tick), position="relative", flex="1", height="16px"), spacing="3", width="100%"),
            rx.foreach(S.now, lane),
            rx.cond(S.ways.length() > 0, rx.text("Could come next", size="1", weight="bold", color="var(--gray-11)", padding_top="6px")),
            rx.foreach(S.ways, lane),
            rx.cond(S.goal_marks.length() > 0, rx.hstack(rx.text("Goals", size="2", weight="medium", width=NAMES, flex_shrink="0"),
                                                         track(rx.foreach(S.goal_marks, goal)), align="center", spacing="3", width="100%", padding_top="4px")),
            spacing="3", width="100%", min_width="620px"), overflow_x="auto", width="100%", padding_bottom="4px"),
        small("Full: what you're doing now. Dashed: from when it could start. A dot is a date to apply by: tap it."),
        spacing="4", width="100%"), width="100%")


# ── decisions ─────────────────────────────────────────────────────────────

def option(text) -> rx.Component:
    return rx.box(rx.text(text, size="1"), padding="4px 11px", border_radius="8px", background="var(--gray-a3)")


def decision(q: Decision) -> rx.Component:
    colour = rx.cond(q.late, C["red"], rx.cond(q.soon, C["amber"], "var(--gray-10)"))
    return card(rx.vstack(
        rx.hstack(rx.text(q.name, size="3", weight="bold", line_height="1.3", flex="1", min_width="0"),
                  rx.cond(q.by != "", rx.vstack(rx.text(q.by_label, size="2", weight="medium", color=colour, white_space="nowrap"),
                                                small(q.away, color=colour, white_space="nowrap"), spacing="0", align="end"),
                          small(rx.cond(q.parked, "parked", rx.cond(q.exploring, "exploring", "no date")), white_space="nowrap",
                                color=rx.cond(q.parked | q.exploring, "var(--gray-10)", C["amber"]))),
                  align="start", spacing="3", width="100%"),
        rx.cond(q.options.length() > 0, rx.hstack(rx.foreach(q.options, option), spacing="2", wrap="wrap")),
        rx.cond(q.leaning != "", rx.hstack(rx.icon("arrow-right", size=15, color=SAND, flex_shrink="0", margin_top="2px"), rx.text(q.leaning, size="2"),
                                           align="start", spacing="2"), small("No leaning yet")),
        rx.spacer(),
        rx.cond(q.needs.length() > 0, rx.hstack(rx.icon("hourglass", size=13, color="var(--gray-10)", flex_shrink="0", margin_top="2px"),
                                                small("Waits for: " + q.needs.join(", ")), align="start", spacing="2")),
        spacing="3", width="100%", height="100%"), cursor="pointer", min_width="0", _hover={"border_color": SAND}, on_click=S.open_question(q.id))


def decisions() -> rx.Component:
    return rx.vstack(
        title("To decide", S.open_.length()),
        rx.cond(S.loop.length() > 0, rx.hstack(
            rx.icon("refresh-cw", size=16, color=C["amber"], flex_shrink="0", margin_top="2px"),
            rx.vstack(rx.text(S.loop.length().to_string() + " of these wait on each other, so none can go first", size="2", weight="medium"),
                      small("Open the one you could answer today, and take away what it waits for: " + S.loop.join(" · ")), spacing="0"),
            align="start", spacing="3", padding="12px 16px", width="100%", border_radius="var(--radius-4)", background=soft(C["amber"], "14"),
            border=f"1px solid {soft(C['amber'], '50')}")),
        rx.cond(S.open_.length() > 0, rx.grid(rx.foreach(S.open_, decision), gap="var(--space-4)", width="100%",
                                              grid_template_columns="repeat(auto-fill, minmax(min(100%, 380px), 1fr))"),
                rx.text("Nothing open", size="2", color="var(--gray-10)")),
        rx.cond(S.decided.length() > 0, rx.vstack(
            rx.hstack(small("Already decided"), small(S.decided.length()), rx.icon(rx.cond(S.decided_open, "chevron-up", "chevron-down"), size=14),
                      align="center", spacing="2", cursor="pointer", on_click=S.toggle_decided),
            rx.cond(S.decided_open, rx.vstack(rx.foreach(S.decided, lambda q: rx.hstack(
                rx.icon("check", size=14, color=C["green"], flex_shrink="0"), rx.text(q.name, size="2"), rx.text(q.answer, size="2", weight="medium"),
                small(q.on), column_gap="10px", row_gap="0", wrap="wrap", align="center", cursor="pointer", on_click=S.open_question(q.id))), spacing="2")),
            spacing="2", width="100%")),
        spacing="3", width="100%")


def question_window() -> rx.Component:
    q = S.q
    return rx.dialog.root(rx.dialog.content(rx.vstack(
        window_head(q.name, rx.cond(q.summary != "", rx.text(q.summary, size="2", color="var(--gray-11)")), q.url, delete_button("Open Questions", q.id, q.name)),
        rx.cond(q.options.length() > 0, rx.vstack(label("Options"), rx.hstack(rx.foreach(q.options, lambda t: rx.box(
            rx.text(t, size="2"), padding="6px 12px", border_radius="8px", background="var(--gray-a3)", cursor="pointer",
            _hover={"background": "var(--gray-a4)"}, on_click=S.set_answer(t))), spacing="2", wrap="wrap"), spacing="1")),
        rx.cond(q.answer != "",
                rx.vstack(label("Decided " + q.on), rx.text(q.answer, size="3", weight="medium"),
                          rx.cond(q.again != "", small("Look again if: " + q.again)), spacing="1"),
                rx.vstack(
                    rx.vstack(label("Which way I lean"), rx.text_area(default_value=q.leaning, key=q.id + q.leaning, on_blur=lambda v: S.set_field("Current Leaning", v),
                                                                     rows="3", width="100%", placeholder="And why"), spacing="1", width="100%"),
                    rx.vstack(label("Decide by"), date_box(q.by, q.id, lambda v, left: S.set_date("Decide By", v, left)), spacing="1"),
                    rx.cond(q.needs.length() > 0, rx.vstack(label("Waits for"), rx.foreach(q.needs, lambda n: rx.hstack(
                        rx.text(n, size="2", cursor="pointer", _hover={"text_decoration": "underline"}, on_click=S.open_named(n)),
                        rx.icon_button(rx.icon("x", size=13), size="1", variant="ghost", color_scheme="gray", on_click=S.free(n),
                                       title="It doesn't have to wait for this", aria_label="It doesn't have to wait for this"), align="center", spacing="3")),
                        spacing="1", width="100%")),
                    rx.cond(q.opps.length() > 0, rx.vstack(label("Applications that depend on it"), rx.foreach(q.opps, lambda n: rx.text(
                        n, size="2", color=C["peach"], cursor="pointer", _hover={"text_decoration": "underline"}, on_click=S.see_applications(n))), spacing="1")),
                    rx.vstack(rx.text("I've decided", size="2", weight="bold"), rx.hstack(
                        rx.input(value=S.answer, on_change=S.set_answer, placeholder="What, and why", flex="1", min_width="0"),
                        rx.button("Close it", on_click=S.decide, loading=S.busy), spacing="2", width="100%"), spacing="2", width="100%", padding="12px 14px",
                        border_radius="10px", background="var(--gray-a2)"),
                    spacing="4", width="100%")),
        spacing="4", width="100%"), max_width="560px", background=C["box"], on_open_auto_focus=rx.prevent_default),
        open=S.q_open, on_open_change=S.set_q_open)


# ── goals ─────────────────────────────────────────────────────────────────

def goal(g: Goal) -> rx.Component:
    return rx.hstack(
        rx.box(width="9px", height="9px", border_radius="50%", background=g.colour, flex_shrink="0"),
        rx.vstack(rx.text(g.name, size="2", weight="medium"),
                  small(rx.cond(g.why != "", g.why, g.success), color=rx.cond(g.late, C["red"], rx.cond(g.why != "", C["amber"], "var(--gray-10)"))),
                  spacing="0", flex="1", min_width="0"),
        rx.cond(g.target != "", rx.vstack(rx.text(g.target_label, size="2", white_space="nowrap"), small(g.away, white_space="nowrap"), spacing="0", align="end")),
        align="center", spacing="3", width="100%", padding="9px 10px", border_radius="8px", cursor="pointer", _hover={"background": "var(--gray-a3)"},
        on_click=S.open_goal(g.id))


def goals() -> rx.Component:
    def block(name: str, found) -> rx.Component:
        return rx.cond(found.length() > 0, rx.vstack(small(name, padding_x="10px"), rx.vstack(rx.foreach(found, goal), spacing="0", width="100%"), spacing="1", width="100%"))
    return card(rx.vstack(rx.box(title("Goals"), padding_x="10px"), block("Need a look", S.attention), block("On track", S.fine), block("Not started", S.later),
                          spacing="3", width="100%"), padding="16px 10px", width="100%")


def goal_window() -> rx.Component:
    g = S.g

    def progress(k: str) -> rx.Component:
        text, colour = PROGRESS[k]
        on = g.progress == k
        return rx.el.button(text, type="button", on_click=S.set_goal("Progress", k), aria_pressed=on, style={
            "flex": "1", "padding": "8px 6px", "borderRadius": "8px", "cursor": "pointer", "fontSize": "13px", "fontWeight": rx.cond(on, "600", "400"),
            "color": rx.cond(on, colour, "var(--gray-11)"), "background": rx.cond(on, soft(colour, "26"), "var(--gray-a2)"),
            "border": rx.cond(on, f"1px solid {soft(colour, '80')}", "1px solid transparent")})
    return rx.dialog.root(rx.dialog.content(rx.vstack(
        window_head(g.name, rx.cond(g.success != "", rx.text(g.success, size="2", color="var(--gray-11)")), g.url, delete_button("Goals", g.id, g.name)),
        rx.cond(g.why != "", rx.text(g.why, size="2", color=rx.cond(g.late, C["red"], C["amber"]))),
        rx.vstack(label("How it's going"), rx.hstack(*[progress(k) for k in PROGRESS], spacing="1", width="100%"), spacing="1", width="100%"),
        rx.vstack(label("Target date"), date_box(g.target, g.id, lambda v, left: S.set_date("Target Date", v, left)), spacing="1"),
        rx.cond(g.habits.length() > 0, small("Habits: " + g.habits.join(", "))), rx.cond(g.priorities.length() > 0, small("For: " + g.priorities.join(", "))),
        rx.hstack(rx.button(rx.icon("eye", size=14), "Still right", variant="soft", color_scheme="gray", on_click=S.set_goal("", ""), title="I looked at it: nothing to change"),
                  rx.spacer(), rx.button(rx.icon("check", size=14), "Achieved", color_scheme="grass", variant="soft", on_click=S.set_goal("Status", "ACHIEVED")), width="100%"),
        spacing="4", width="100%"), max_width="500px", background=C["box"], on_open_auto_focus=rx.prevent_default), open=S.goal_open, on_open_change=S.set_goal_open)


def about_link() -> rx.Component:
    return rx.link(card(rx.hstack(
        rx.icon("id-card", size=18, color=SAND), rx.vstack(rx.text("About me", size="3", weight="bold"),
                                                           small("Your priorities, limits and preferences: does a way ahead fit them?"), spacing="0"),
        rx.spacer(), rx.icon("chevron-right", size=16, color="var(--gray-9)"), align="center", spacing="3", width="100%"),
        _hover={"border_color": SAND}), href="/about", underline="none", color="var(--gray-12)", width="100%")


def direction() -> rx.Component:
    return frame(
        "direction", page_header("direction", "Where am I going?", rx.cond(S.sample, sample_badge())),
        rx.cond(S.missing, rx.text("Couldn't find Open Questions or Goals in Notion: refresh the app", size="2", color=C["amber"])),
        paths(), decisions(), goals(), about_link(), question_window(), goal_window())
