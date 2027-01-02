"""To review: what the assistant proposed for your workspace (the Assistant Queue), grouped
by the conversation it came from. A change opens as the page it's about, as it would be: what's new in
green, what changes in yellow (point at it, or tap it, to see what it said), what goes in red. Approve writes a change to Notion at once (approve, then
apply, on the server); Decline writes nothing. To change a proposal first, open its row in
Notion and edit it there: the page here then shows your version."""
import reflex as rx

from ..layout import card, frame, page_header, sample_badge
from ..state import Batch, DiffLine, DiffProp, DiffSection, DoneItem, Field, ReviewItem, ReviewState
from ..theme import C, soft

OP_SCHEMES = (("Delete", "red"), ("Create", "grass"), ("Update", "blue"), ("Set inactive", "amber"))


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


COLOURS = {"added": C["green"], "changed": C["amber"], "removed": C["red"]}


def marked(state, before, *children, **props) -> rx.Component:
    """Something on the page, in the colour of what happens to it. What it said before shows on hover, or on a tap."""
    return rx.box(
        *children,
        rx.cond(before != "", rx.box(rx.text("Before", size="1", color="var(--gray-10)"),
                                     rx.text(before, size="2", color="var(--gray-12)", overflow_wrap="anywhere"), class_name="pa-was")),
        class_name=rx.match(state, ("added", "pa-diff pa-added"), ("changed", "pa-diff pa-changed"), ("removed", "pa-diff pa-removed"), "pa-diff"),
        tab_index=rx.cond(before != "", 0, -1), min_width="0", **props)


def diff_line(x: DiffLine) -> rx.Component:
    mark = rx.match(x.kind,
                    ("box", rx.icon(rx.cond(x.done, "square-check", "square"), size=15, color=rx.cond(x.done, C["green"], "var(--gray-9)"), flex_shrink="0", margin_top="3px")),
                    ("item", rx.box(width="5px", height="5px", border_radius="50%", background="var(--gray-9)", flex_shrink="0", margin="8px 5px 0")),
                    rx.fragment())
    words = rx.text(x.text, size="2", line_height="1.5", weight=rx.cond(x.kind == "sub", "bold", "regular"), overflow_wrap="anywhere", min_width="0",
                    text_decoration=rx.cond(x.state == "removed", "line-through", "none"))
    link = rx.cond((x.url != "") & (x.state != "removed"), rx.link(rx.icon("external-link", size=12), href=x.url, is_external=True, color="var(--gray-10)",
                                                                   display="flex", margin_top="4px", title=x.url))
    return marked(x.state, x.before, rx.hstack(mark, words, link, align="start", spacing="2"))


def gone(lines, title: str, many) -> rx.Component:
    """What isn't there any more; closed when it's a lot."""
    shown = ~many | ReviewState.shown_gone.contains(title)
    return rx.cond(lines.length() > 0, rx.vstack(
        rx.cond(many, rx.text(rx.cond(shown, "Hide the ", "Show the ") + lines.length().to_string() + rx.cond(lines.length() == 1, " removed line", " removed lines"), size="1", color=C["red"], cursor="pointer",
                              padding_left="9px", on_click=ReviewState.toggle_gone(title))),
        rx.cond(shown, rx.vstack(rx.foreach(lines, diff_line), spacing="0", width="100%")), spacing="1", width="100%"))


def diff_section(x: DiffSection) -> rx.Component:
    return rx.vstack(
        rx.cond(x.title != "", marked(x.state, "", rx.text(x.title, size="3", weight="bold"), width="fit-content")),
        rx.foreach(x.lines, diff_line), gone(x.gone, x.title, x.many), spacing="0", width="100%")


def diff_prop(p: DiffProp) -> rx.Component:
    return marked(p.state, p.before, rx.vstack(
        rx.text(p.name, size="1", color="var(--gray-10)"),
        rx.hstack(rx.cond(p.url != "", rx.link(rx.text(p.value, size="2", truncate=True), href=p.url, is_external=True, color="var(--gray-12)", underline="always",
                                               min_width="0", max_width="100%", overflow="hidden"),
                          rx.text(p.value, size="2", overflow_wrap="anywhere", text_decoration=rx.cond(p.state == "removed", "line-through", "none"))),
                  rx.cond(p.edited, rx.badge("your edit", color_scheme="orange", variant="soft", radius="full", size="1")), spacing="2", align="center", width="100%"),
        spacing="0", width="100%"))


def legend() -> rx.Component:
    def one(text: str, state: str) -> rx.Component:
        return rx.hstack(rx.box(width="10px", height="10px", border_radius="3px", background=soft(COLOURS[state], "55"), border=f"1px solid {COLOURS[state]}"),
                         rx.text(text, size="1", color="var(--gray-10)"), align="center", spacing="1")
    return rx.hstack(one("New", "added"), one("Changed: point at it, or tap, to see before", "changed"), one("Removed", "removed"), column_gap="14px", row_gap="2px", wrap="wrap")


def whole_page(i: ReviewItem) -> rx.Component:
    """The page as it would be."""
    p = ReviewState.page
    old_way = rx.vstack(                                         # a server that can't show the page yet
        rx.text(ReviewState.page_problem, size="1", color=C["amber"]), rx.vstack(rx.foreach(i.fields, field_row), spacing="1", width="100%"),
        rx.cond(i.body != "", rx.box(rx.markdown(i.body, component_map=MARKDOWN_SMALL), padding="4px 12px", border_left=f"2px solid {C['line']}", font_size="14px")),
        spacing="3", width="100%")
    return rx.cond(p.n == i.n, rx.vstack(
        rx.cond(p.is_new, rx.text("This page doesn't exist yet. It would be added as you see it.", size="1", color=C["green"]), legend()),
        rx.box(
            rx.text(p.title, size="6", weight="bold", line_height="1.2", padding_left="9px"),
            rx.grid(rx.foreach(p.props, diff_prop), gap="6px 12px", width="100%", padding="14px 0 18px",
                    grid_template_columns="repeat(auto-fill, minmax(min(100%, 210px), 1fr))"),
            rx.vstack(rx.foreach(p.sections, diff_section), spacing="4", width="100%"),
            rx.cond(p.gone.length() > 0, rx.box(gone(p.gone, "·", p.many), padding_top="16px")),
            width="100%", padding="20px 18px", border_radius="10px", background=C["box"], border=f"1px solid {C['line']}"),
        spacing="3", width="100%"),
        rx.cond(ReviewState.page_problem != "", old_way, rx.hstack(rx.spinner(size="1"), rx.text("Reading the page…", size="1", color="var(--gray-10)"),
                                                                    align="center", spacing="2")))


def item(i: ReviewItem) -> rx.Component:
    s = ReviewState
    busy, opened = s.busy.contains(i.n), s.open_n == i.n
    warnings = rx.foreach(i.warnings, lambda w: rx.hstack(
        rx.icon("triangle-alert", size=14, color=C["amber"], flex_shrink="0", margin_top="2px"),
        rx.text(w, size="1", color=C["amber"]), align="start", spacing="2"))
    buttons = rx.hstack(
        rx.text("#" + i.n.to_string(), size="1", color="var(--gray-10)", white_space="nowrap", title="Its number in the Assistant Queue"),
        rx.button("Decline", size="1", variant="soft", color_scheme="gray", disabled=busy,
                  on_click=s.reject_some([i.n], "#" + i.n.to_string())),
        rx.button(rx.icon("check", size=14), "Approve", size="1", color_scheme="grass", loading=busy,
                  on_click=s.approve_one(i.n, i.name, i.needs_confirm)), align="center", spacing="2", flex_shrink="0")
    head = rx.hstack(
        rx.icon(rx.cond(opened, "chevron-down", "chevron-right"), size=16, color="var(--gray-10)", flex_shrink="0"),
        rx.vstack(rx.text(i.name, size="3", weight="bold", line_height="1.3"),
                  rx.hstack(op_badge(i.op), rx.text(i.db, size="1", color="var(--gray-10)"),
                            rx.cond((i.counts != "") & (i.op != "Create") & (i.op != "Delete"), rx.text(i.counts, size="1", color="var(--gray-11)")),
                            rx.cond(i.edited, rx.badge("edited by you", color_scheme="orange", variant="soft", radius="full")),
                            align="center", column_gap="8px", row_gap="2px", wrap="wrap"),
                  spacing="1", min_width="0"),
        align="center", spacing="3", flex="1", min_width="0", cursor="pointer", on_click=s.open_change(i.n), role="button", aria_expanded=opened)
    return rx.vstack(
        rx.hstack(head, buttons, align="center", spacing="3", width="100%", class_name="pa-head"),
        warnings,
        rx.cond(opened, rx.vstack(whole_page(i), rx.hstack(
            rx.cond(i.url != "", rx.link(rx.hstack(rx.icon("pencil", size=13), rx.text("Edit in Notion first", size="1"), spacing="1", align="center"),
                                         href=i.url, is_external=True, color="var(--gray-10)", underline="none", _hover={"color": "var(--gray-12)"})),
            width="100%", align="center"), spacing="3", width="100%")),
        spacing="3", width="100%", padding="12px 14px", border_radius="10px", background="var(--gray-a2)",
        opacity=rx.cond(busy, "0.6", "1"))


def batch(b: Batch) -> rx.Component:
    s = ReviewState
    many, why = b.size > 1, s.shown_why.contains(b.id)
    return card(rx.vstack(
        rx.hstack(
            rx.vstack(rx.text(b.summary, size="4", weight="bold", line_height="1.35"),
                      rx.hstack(rx.text(b.when + rx.cond(b.by != "", " · by " + b.by, "") + " · " + b.size.to_string() + rx.cond(many, " changes", " change"),
                                        size="1", color="var(--gray-10)"),
                                rx.cond(b.reason != "", rx.text(rx.cond(why, "Hide why", "Why"), size="1", color=C["peach"], cursor="pointer",
                                                                on_click=s.toggle_why(b.id))), spacing="3", align="center"),
                      spacing="1", flex="1", min_width="0"),
            rx.cond(many, rx.hstack(
                rx.button("Decline all", size="1", variant="soft", color_scheme="gray",
                          on_click=s.reject_some(b.ids, "all " + b.size.to_string())),
                rx.button(rx.icon("check-check", size=14), "Approve all", size="1", color_scheme="grass",
                          on_click=s.approve_batch(b.ids)),
                spacing="2", flex_shrink="0")),
            align="start", width="100%", spacing="4", class_name="pa-head"),
        rx.cond((b.reason != "") & why, rx.box(
            rx.text(b.reason, size="2", color="var(--gray-11)", style={"white-space": "pre-wrap"}),
            padding="10px 12px", border_radius="8px", border=f"1px solid {C['line']}", width="100%",
            max_height="160px", overflow_y="auto")),
        rx.vstack(rx.foreach(b.changes, item), spacing="2", width="100%"),
        spacing="4", width="100%"), width="100%", border_top="3px solid", border_top_color=C["amber"])


def done_line(d: DoneItem) -> rx.Component:
    return rx.link(rx.hstack(
        rx.icon("circle-check", size=14, color=C["green"]),
        rx.text(d.op + " " + d.db + ": " + d.name, size="2", color="var(--gray-11)", flex="1", min_width="0",
                white_space="nowrap", overflow="hidden", text_overflow="ellipsis"),
        rx.cond(d.n > 0, rx.text("#" + d.n.to_string(), size="1", color="var(--gray-9)", white_space="nowrap")),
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
