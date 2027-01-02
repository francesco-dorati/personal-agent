"""One possible supervisor (/network/supervisor/<id>): who they are, what they ask for, the applications, their papers with your scores,
and the page in Notion, for all the rest."""
import reflex as rx

from ..layout import delete_button, bars, card, frame, sample_badge
from ..network_state import NetworkState
from ..theme import C
from .network import org_window, person_window, task_window
from .papers import average, grid, new, paper_window, priority, small
from .students import its_students, student_window
from .supervisors import states, supervisor_window, tag, wrote

S = NetworkState
PEACH = C["peach"]


def block(title: str, *body, right=None) -> rx.Component:
    return card(rx.vstack(rx.hstack(rx.text(title, size="3", weight="bold"), rx.spacer(), right or rx.fragment(), width="100%", align="center"), *body, spacing="3", width="100%"), width="100%", min_width="0")


def words(text, none: str) -> rx.Component:
    return rx.cond(text != "", rx.text(text, size="2", line_height="1.6", white_space="pre-line", overflow_wrap="anywhere"), small(none))


def head() -> rx.Component:
    v = S.v
    return rx.vstack(
        rx.link(rx.hstack(rx.icon("arrow-left", size=14), rx.text("Opportunities", size="2"), spacing="1", align="center"), href="/network", id="pa-back", color="var(--gray-11)", underline="none", _hover={"color": PEACH}),
        rx.hstack(
            rx.vstack(rx.heading(v.name, size="6", weight="bold", line_height="1.2"),
                      rx.flex(rx.cond(v.place != "", rx.text(v.place, size="2", cursor=rx.cond(v.org != "", "pointer", "default"), title="Who you know there, your applications", on_click=S.open_org_named(v.org))), rx.cond(v.lab != "", rx.text(v.lab, size="2", color="var(--gray-11)")), column_gap="12px", wrap="wrap"),
                      rx.cond(v.works != "", rx.text(v.works, size="2", color="var(--gray-11)")), spacing="1", min_width="0", flex="1"),
            rx.box(class_name="pa-break"), rx.cond(S.sample, sample_badge()),
            rx.button(rx.icon("pencil", size=14), "Modify", size="2", on_click=S.open_supervisor(v.id)),
            rx.cond(v.link != "", rx.link(rx.button(rx.icon("external-link", size=14), "Website", variant="soft", color_scheme="orange", size="2"), href=v.link, is_external=True)),
            rx.cond(v.email != "", rx.link(rx.button(rx.icon("mail", size=14), "Email", variant="soft", color_scheme="gray", size="2"), href="mailto:" + v.email, title=v.email)),
            rx.cond(v.url != "", rx.link(rx.button("Notion", variant="soft", color_scheme="gray", size="2"), href=v.url, is_external=True)),
            delete_button("Supervisors", v.id, v.name, variant="soft"),
            align="center", spacing="3", width="100%", class_name="pa-head"),
        spacing="3", width="100%")


def numbers() -> rx.Component:
    v = S.v

    def big(title: str, *body, show=True) -> rx.Component:
        return rx.cond(show, card(rx.vstack(small(title), *body, spacing="2"), padding="12px 16px", min_width="0"))

    def value(text, colour="var(--gray-12)") -> rx.Component:
        return rx.text(text, size="4", weight="bold", color=colour, line_height="1.3")
    return rx.flex(
        big("Where you are", rx.flex(states(v), rx.cond(v.wrote != "", small(v.wrote, color=rx.cond(v.quiet, C["amber"], "var(--gray-10)"))), wrote(v), align="center", gap="12px", wrap="wrap")),
        big("Your priority", priority(v.id, v.priority)),
        big("Match", value(v.match_label, v.match_colour), show=v.match_label != ""),
        big("To get in", rx.hstack(value(v.hard_label), bars(v.effort), align="center", spacing="3"), show=v.effort > 0),
        big("Takes MPhils", rx.match(v.mphils, ("YES", value("Yes", C["green"])), ("ASK", value("Ask", C["amber"])), value("No", C["red"])), show=v.mphils != ""),
        big("Would do it", value(v.would, C["green"]), show=v.would != ""),
        gap="12px", wrap="wrap", width="100%")


def more() -> rx.Component:
    """The page in Notion, as it is; you or an agent can write there."""
    return block("More about them", rx.cond(
        S.v_editing,
        rx.vstack(rx.text_area(value=S.v_draft, on_change=S.set_v_draft, rows="14", width="100%", placeholder="What the group does, who's in it, what former students do now…", aria_label="More about them"),
                  rx.hstack(rx.button("Save", size="2", on_click=S.save_supervisor_text, loading=S.v_writing), rx.button("Cancel", size="2", variant="soft", color_scheme="gray", on_click=S.edit_supervisor_text(False)), spacing="2"),
                  spacing="3", width="100%"),
        rx.cond(S.v_text != "", rx.box(rx.markdown(S.v_text), class_name="pa-md", width="100%", font_size="14px"),
                small(rx.cond(S.v_reading, "Reading its page in Notion…", "Nothing yet: what the group does, who's in it, what former students do now.")))),
        right=rx.cond(~S.v_editing & ~(S.v_reading & (S.v_text == "")), rx.icon_button(rx.icon("pencil", size=14), variant="ghost", color_scheme="gray", size="1", title="Change", aria_label="Change more about them",
                                                                                       on_click=S.edit_supervisor_text(True))))


def its_papers() -> rx.Component:
    return rx.vstack(
        rx.hstack(rx.text("Papers", size="4", weight="bold"), rx.cond(S.v_papers.length() > 0, small(S.v_papers.length())), rx.spacer(),
                  rx.cond(S.v.would != "", average("Would do it", S.v.would, C["green"])), new(S.v.id), align="center", spacing="3", width="100%"),
        rx.cond(S.v_papers.length() > 0, grid(S.v_papers, prof=False), rx.text("None yet. Two or three are enough to know if you'd like the work.", size="2", color="var(--gray-10)")),
        spacing="3", width="100%")


def supervisor() -> rx.Component:
    v = S.v
    left = rx.vstack(block("Why them", words(v.why, "Nothing yet")), more(), spacing="4", width="100%", min_width="0")
    right = rx.vstack(
        block("Places and requirements", words(v.openings, "Nothing found yet")),
        block("How to apply to them", words(v.notes, "Nothing found yet")),
        rx.cond(v.opps.length() > 0, block("For", rx.flex(rx.foreach(v.opps, tag), wrap="wrap", gap="6px", width="100%"))),
        rx.cond(v.person != "", rx.button(rx.icon("user-round", size=14), "In People", size="2", variant="soft", color_scheme="blue", on_click=S.open_person(v.person))),
        rx.cond(v.could_know, rx.button(rx.icon("user-plus", size=14), "Add to People", size="2", variant="soft", color_scheme="orange", disabled=S.busy, on_click=S.supervisor_to_people(v.id))),
        spacing="4", width="100%", min_width="0")
    return frame("network", head(), numbers(), rx.grid(left, right, gap="var(--space-4)", width="100%", align_items="start",
                                                       grid_template_columns=rx.breakpoints(initial="minmax(0, 1fr)", md="minmax(0, 1fr) minmax(0, 1fr)")),
                 its_students(), its_papers(), student_window(), person_window(), org_window(), task_window(), supervisor_window(), paper_window())
