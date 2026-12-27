"""One application (/network/<id>): when, what it asks for and what's missing, what you wrote about it in
Notion, your tasks, who could help, and how it went there before."""
import reflex as rx

from ..layout import card, frame, sample_badge
from ..network_state import Check, CheckList, Fact, NetworkState, Opp, Part, Person, Talk
from ..theme import C, soft
from .network import PEACH, date_box, label, org_window, person, person_window, pill, progress, small, stage_buttons, tasks

S = NetworkState


def block(title: str, *body, right=None, **props) -> rx.Component:
    return card(rx.vstack(rx.hstack(rx.text(title, size="3", weight="bold"), rx.spacer(), right or rx.fragment(), width="100%", align="center"),
                          *body, spacing="3", width="100%"), width="100%", min_width="0", **props)


def head() -> rx.Component:
    o = S.o
    return rx.vstack(
        rx.link(rx.hstack(rx.icon("arrow-left", size=14), rx.text("Opportunities", size="2"), spacing="1", align="center"), href="/network", id="pa-back",
                color="var(--gray-11)", underline="none", _hover={"color": PEACH}),
        rx.hstack(
            rx.cond(o.flag != "", rx.text(o.flag, font_size="40px", line_height="1", title=o.place)),
            rx.vstack(rx.heading(o.short, size="7", weight="bold", line_height="1.2"),
                      rx.hstack(rx.text(o.kind, size="2", weight="medium", color=o.kind_colour), rx.cond(o.org != "", rx.text(o.org, size="2", color="var(--gray-11)")),
                                rx.cond(o.place != "", rx.text(o.place, size="2", color="var(--gray-10)")), column_gap="12px", row_gap="0", wrap="wrap"),
                      spacing="1", min_width="0", flex="1"),
            rx.box(class_name="pa-break"), rx.cond(S.sample, sample_badge()),
            rx.cond(o.link != "", rx.link(rx.button(rx.icon("external-link", size=14), "Its website", variant="soft", color_scheme="orange", size="2"),
                                          href=o.link, is_external=True)),
            rx.cond(o.url != "", rx.link(rx.button("Notion", variant="soft", color_scheme="gray", size="2"), href=o.url, is_external=True)),
            align="center", spacing="4", width="100%", class_name="pa-head"),
        spacing="3", width="100%")


def big(title: str, value, note, colour="var(--gray-12)", show=True) -> rx.Component:
    return rx.cond(show, card(rx.vstack(small(title), rx.text(value, size="5", weight="bold", color=colour, line_height="1.2"),
                                        rx.cond(note != "", small(note)), spacing="1"), padding="14px 16px", min_width="0"))


def numbers() -> rx.Component:
    o = S.o
    ready = rx.cond(o.ready == o.needed, C["green"], "var(--gray-12)")
    return rx.grid(
        big("Your day", o.date_label, o.away, rx.cond(o.late, C["red"], rx.cond(o.soon, C["amber"], C["green"])), o.yours & (o.date != "")),
        big("Official deadline", o.deadline_label, rx.cond(o.missed, "passed", rx.cond(~o.yours, o.away, "")), rx.cond(o.missed, C["red"], "var(--gray-12)"),
            o.deadline != ""),
        big("Sent", o.applied, "", C["azure"], o.applied != ""),
        big("Ready", o.ready.to_string() + " of " + o.needed.to_string(), rx.cond(o.ready == o.needed, "everything", (o.needed - o.ready).to_string() + " missing"),
            ready, o.needed > 0),
        big("Starts", o.starts_label, "", show=o.starts_label != ""),
        big("Fit", o.fit, rx.cond(o.hard != "", o.hard + " to get in", ""), rx.cond(o.fit == "High", C["amber"], "var(--gray-12)"), o.fit != ""),
        gap="12px", width="100%", grid_template_columns="repeat(auto-fit, minmax(min(46%, 150px), 1fr))")


def requirements() -> rx.Component:
    def one(x: Check) -> rx.Component:
        return rx.hstack(rx.cond(x.done, rx.icon("circle-check", size=17, color=C["green"], flex_shrink="0"),
                                 rx.icon("circle", size=17, color=C["amber"], flex_shrink="0")),
                         rx.text(x.text, size="2", color=rx.cond(x.done, "var(--gray-10)", "var(--gray-12)"), weight=rx.cond(x.done, "regular", "medium")),
                         align="center", spacing="3")

    def group(c: CheckList) -> rx.Component:
        return rx.vstack(label(c.title), rx.foreach(c.lines, one), spacing="2", width="100%")
    return rx.cond(S.checks.length() > 0, block(
        "What it asks for", progress(S.o.ready, S.o.needed, C["green"]),
        rx.grid(rx.foreach(S.checks, group), gap="20px", width="100%", grid_template_columns="repeat(auto-fit, minmax(min(100%, 230px), 1fr))"),
        right=rx.link(small("Tick them in Notion"), href=S.o.url, is_external=True)))


def facts() -> rx.Component:
    def one(title, value) -> rx.Component:
        return rx.vstack(small(title), rx.text(value, size="2", weight="medium"), spacing="0", min_width="0")
    o = S.o
    return rx.cond((S.facts.length() > 0) | (o.pay != ""), block("In short", rx.grid(
        rx.foreach(S.facts, lambda f: one(f.label, f.value)), rx.cond(o.pay != "", one("Pay", o.pay)),
        gap="14px", width="100%", grid_template_columns="repeat(auto-fit, minmax(min(100%, 200px), 1fr))")))


def part(x: Part) -> rx.Component:
    shown = ~x.long | S.open_parts.contains(x.title)
    return rx.vstack(
        rx.cond(x.title != "", rx.text(x.title, size="2", weight="bold")),
        rx.cond(shown, rx.box(rx.markdown(x.text), font_size="14px", line_height="1.55", color="var(--gray-11)", width="100%", class_name="pa-prose"),
                rx.text(x.start, size="2", color="var(--gray-11)")),
        rx.cond(x.long, rx.text(rx.cond(shown, "Show less", "Read it all"), size="1", color=PEACH, cursor="pointer", on_click=S.toggle_part(x.title))),
        spacing="1", width="100%", class_name="pa-part")


def written() -> rx.Component:
    return rx.cond(S.parts.length() > 0, block("What you know about it", rx.foreach(S.parts, part)),
                   rx.cond(S.reading, block("What you know about it", rx.hstack(rx.spinner(size="1"), small("Reading its page in Notion…"), align="center", spacing="2")),
                           rx.cond(S.checks.length() == 0, block("What you know about it", rx.text(
                               "Its page in Notion is empty. What you write there shows here: requirements as a to-do list, fees, why it's worth it.",
                               size="2", color="var(--gray-10)")))))


def when() -> rx.Component:
    o = S.o
    return block("Where it is", stage_buttons(), rx.grid(
        rx.vstack(label("I want to send it by"), date_box(o.apply_by, o.id, lambda v, left: S.set_date("Apply By", v, left), width="100%"), spacing="1"),
        rx.vstack(label("Official deadline"), date_box(o.deadline, o.id + "d", lambda v, left: S.set_date("Deadline", v, left), width="100%"), spacing="1"),
        columns="2", gap="12px", width="100%"))


def todo() -> rx.Component:
    return card(tasks(S.todo, "", rx.button(rx.icon("list-checks", size=13), "Add the usual ones", size="1", variant="ghost", color_scheme="gray",
                                            on_click=S.add_checklist, loading=S.busy)), width="100%")


def notes() -> rx.Component:
    o = S.o
    return block("Notes", rx.text_area(default_value=o.notes, key=o.id + o.notes + "n", on_blur=lambda v: S.set_field("Notes", v), size="2", rows="3", width="100%",
                                       placeholder="Who to ask, what to remember…"))


def helpers() -> rx.Component:
    return block("Who could help", rx.cond(
        S.near.length() > 0, rx.vstack(rx.foreach(S.near, person), spacing="0", width="100%"),
        rx.text(rx.cond(S.o.org_short != "", "You don't know anyone at " + S.o.org_short + " yet", "Nobody yet"), size="2", color="var(--gray-10)")))


def before() -> rx.Component:
    def one(x: Opp) -> rx.Component:
        return rx.hstack(rx.vstack(rx.text(x.short, size="2", line_height="1.3"), rx.cond(x.applied != "", small("sent " + x.applied)), spacing="0", flex="1", min_width="0"),
                         pill(x.stage_label, x.colour), align="center", spacing="3", width="100%", cursor="pointer", padding="6px 8px", border_radius="8px",
                         _hover={"background": "var(--gray-a3)"}, on_click=S.open_opp(x.id))
    return rx.cond(S.before.length() > 0, block("Also there", rx.vstack(rx.foreach(S.before, one), spacing="0", width="100%", max_height="320px", overflow_y="auto"),
                                                right=rx.cond(S.before_sent > 0, small("you sent " + S.before_sent.to_string() + " before"))))


def happened() -> rx.Component:
    return rx.cond(S.o_talks.length() > 0, block("What happened", rx.foreach(S.o_talks, lambda t: rx.hstack(
        rx.text(t.title, size="2", flex="1", min_width="0"), small(t.when, white_space="nowrap"), width="100%", align="center"))))


def decides() -> rx.Component:
    return rx.cond(S.o_questions.length() > 0, block("It depends on", rx.foreach(S.o_questions, lambda q: rx.link(rx.hstack(
        rx.icon("signpost", size=15, color=C["sand"], flex_shrink="0"), rx.text(q, size="2"), align="center", spacing="2"),
        href="/direction", underline="hover", color="var(--gray-12)"))))


def opportunity() -> rx.Component:
    left = rx.vstack(requirements(), facts(), written(), spacing="4", width="100%", min_width="0")
    right = rx.vstack(when(), todo(), helpers(), decides(), happened(), before(), notes(), spacing="4", width="100%", min_width="0")
    return frame("network", head(), numbers(),
                 rx.grid(left, right, gap="var(--space-4)", width="100%", align_items="start",
                         grid_template_columns=rx.breakpoints(initial="minmax(0, 1fr)", md="minmax(0, 3fr) minmax(0, 2fr)")),
                 person_window(), org_window())
