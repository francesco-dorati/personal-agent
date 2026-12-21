"""To review: what the assistant proposed for your workspace (the Assistant Queue), grouped
by the conversation it came from. Approve writes a change to Notion at once (approve, then
apply, on the server); Decline writes nothing. To change a proposal first, open its row in
Notion and edit it there: the preview here then shows your version (✎)."""
import reflex as rx

from ..layout import card, frame, page_header, sample_badge
from ..state import Batch, DoneItem, Field, ReviewItem, ReviewState
from ..theme import C

OP_SCHEMES = (("Create", "grass"), ("Update", "blue"), ("Set inactive", "amber"))


def op_badge(op) -> rx.Component:
    return rx.match(op, *[(o, rx.badge(o, color_scheme=s, variant="soft", radius="full")) for o, s in OP_SCHEMES],
                    rx.badge(op, color_scheme="gray", variant="soft", radius="full"))


def field_row(f: Field) -> rx.Component:
    """One property: its name, then the new value (the old one struck through, for an update)."""
    return rx.hstack(
        rx.text(f.key, size="2", color="var(--gray-10)", width="130px", flex_shrink="0"),
        rx.hstack(
            rx.cond(f.before != "", rx.text(f.before, size="2", color="var(--gray-9)",
                                            text_decoration="line-through")),
            rx.cond(f.before != "", rx.icon("arrow-right", size=13, color="var(--gray-9)")),
            rx.text(f.value, size="2", color="var(--gray-12)", style={"word-break": "break-word"}),
            rx.cond(f.edited, rx.badge("your edit", color_scheme="orange", variant="soft", radius="full", size="1")),
            align="center", spacing="2", wrap="wrap", flex="1", min_width="0"),
        align="start", spacing="3", width="100%")


MARKDOWN_SMALL = {
    "h1": lambda text: rx.text(text, size="2", weight="bold", margin_top="6px"),
    "h2": lambda text: rx.text(text, size="2", weight="bold", margin_top="6px"),
    "h3": lambda text: rx.text(text, size="2", weight="bold", margin_top="6px"),
    "p": lambda text: rx.text(text, size="2", color="var(--gray-11)"),
}


def item(i: ReviewItem) -> rx.Component:
    s = ReviewState
    busy = s.busy.contains(i.n)
    body = rx.cond(i.body != "", rx.el.details(
        rx.el.summary(rx.text("Page text · " + i.body_count, size="1", color="var(--gray-10)", as_="span"),
                      cursor="pointer"),
        rx.box(rx.markdown(i.body, component_map=MARKDOWN_SMALL), padding="4px 12px",
               border_left=f"2px solid {C['line']}", margin_top="6px", font_size="14px"),
        width="100%"))
    warnings = rx.foreach(i.warnings, lambda w: rx.hstack(
        rx.icon("triangle-alert", size=14, color=C["amber"], flex_shrink="0", margin_top="2px"),
        rx.text(w, size="1", color=C["amber"]), align="start", spacing="2"))
    actions = rx.hstack(
        rx.cond(i.url != "", rx.link(rx.hstack(rx.icon("pencil", size=13), rx.text("Edit in Notion", size="1"),
                                               spacing="1", align="center"),
                                     href=i.url, is_external=True, color="var(--gray-10)", underline="none",
                                     _hover={"color": "var(--gray-12)"})),
        rx.spacer(),
        rx.button("Decline", size="1", variant="soft", color_scheme="gray", disabled=busy,
                  on_click=s.reject_some([i.n], "#" + i.n.to_string())),
        rx.button(rx.icon("check", size=14), "Approve", size="1", color_scheme="grass", loading=busy,
                  on_click=s.approve_one(i.n, i.name, i.needs_confirm)),
        align="center", spacing="2", width="100%")
    return rx.vstack(
        rx.hstack(op_badge(i.op), rx.text(i.db, size="1", color="var(--gray-10)"),
                  rx.cond(i.edited, rx.badge("edited by you", color_scheme="orange", variant="soft", radius="full")),
                  rx.spacer(), rx.text("#" + i.n.to_string(), size="1", color="var(--gray-9)"),
                  align="center", spacing="2", width="100%"),
        rx.text(i.name, size="3", weight="bold"),
        rx.vstack(rx.foreach(i.fields, field_row), spacing="1", width="100%"),
        body, warnings, actions,
        spacing="2", width="100%", padding="14px 16px", border_radius="10px", background="var(--gray-a2)",
        opacity=rx.cond(busy, "0.6", "1"))


def batch(b: Batch) -> rx.Component:
    s = ReviewState
    many = b.size > 1
    return card(rx.vstack(
        rx.hstack(
            rx.vstack(rx.text(b.when + rx.cond(b.by != "", " · by " + b.by, ""), size="1", color="var(--gray-10)"),
                      rx.text(b.size.to_string() + rx.cond(many, " changes", " change"), size="3", weight="bold"),
                      spacing="0"),
            rx.spacer(),
            rx.cond(many, rx.hstack(
                rx.button("Decline all", size="1", variant="soft", color_scheme="gray",
                          on_click=s.reject_some(b.ids, "all " + b.size.to_string())),
                rx.button(rx.icon("check-check", size=14), "Approve all", size="1", color_scheme="grass",
                          on_click=s.approve_batch(b.ids)),
                spacing="2")),
            align="center", width="100%"),
        rx.cond(b.reason != "", rx.box(
            rx.text(b.reason, size="2", color="var(--gray-11)", style={"white-space": "pre-wrap"}),
            padding="10px 12px", border_radius="8px", border=f"1px solid {C['line']}", width="100%",
            max_height="120px", overflow_y="auto")),
        rx.vstack(rx.foreach(b.changes, item), spacing="3", width="100%"),
        spacing="4", width="100%"), width="100%", border_top="3px solid", border_top_color=C["amber"])


def done_line(d: DoneItem) -> rx.Component:
    return rx.link(rx.hstack(
        rx.icon("circle-check", size=14, color=C["green"]),
        rx.text(d.op + " " + d.db + ": " + d.name, size="2", color="var(--gray-11)", flex="1", min_width="0",
                white_space="nowrap", overflow="hidden", text_overflow="ellipsis"),
        rx.text(d.when, size="1", color="var(--gray-9)", white_space="nowrap"),
        align="center", spacing="2", width="100%"),
        href=d.url, is_external=True, underline="none", width="100%", padding="5px 6px", border_radius="6px",
        _hover={"background": "var(--gray-a3)"})


def ask_dialog() -> rx.Component:
    s = ReviewState
    return rx.alert_dialog.root(rx.alert_dialog.content(
        rx.alert_dialog.title(s.ask_title, size="4"),
        rx.alert_dialog.description(s.ask_text, size="2", color="var(--gray-11)"),
        rx.cond(s.ask_action == "reject",
                rx.input(placeholder="Why (optional)", value=s.ask_reason, on_change=s.set_ask_reason, size="2",
                         margin_top="12px")),
        rx.hstack(
            rx.alert_dialog.cancel(rx.button("Cancel", variant="soft", color_scheme="gray")),
            rx.alert_dialog.action(rx.button(rx.cond(s.ask_action == "reject", "Decline", "Approve"),
                                             color_scheme=rx.cond(s.ask_action == "reject", "red", "grass"),
                                             on_click=s.ask_yes)),
            justify="end", spacing="3", padding_top="16px", width="100%"),
        max_width="420px", background=C["box"]),
        open=s.ask_open, on_open_change=s.set_ask_open)


def review() -> rx.Component:
    s = ReviewState
    empty = card(rx.center(rx.vstack(
        rx.icon("inbox", size=28, color="var(--gray-9)"),
        rx.text("Nothing waiting", size="3", weight="bold"),
        rx.text("When the assistant proposes a change, it shows up here to approve or decline.", size="2",
                color="var(--gray-10)", text_align="center"),
        align="center", spacing="2"), padding="40px"), width="100%")
    return frame(
        "review",
        page_header("review", s.subtitle, rx.cond(s.sample, sample_badge())),
        ask_dialog(),
        rx.cond(s.count > 0, rx.vstack(rx.foreach(s.batches, batch), spacing="5", width="100%"), empty),
        rx.cond(s.done.length() > 0, card(rx.vstack(
            rx.text("Applied lately", size="3", weight="bold"),
            rx.vstack(rx.foreach(s.done, done_line), spacing="0", width="100%"),
            spacing="2", width="100%"), width="100%")),
    )
