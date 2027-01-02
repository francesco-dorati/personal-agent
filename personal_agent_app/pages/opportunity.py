"""One application (/network/<id>): when, its page in Notion (the same sections for all of them, each
edited where it is), your tasks, who could help, and how it went there before."""
import reflex as rx

from ..layout import card, frame, sample_badge
from ..network_data import CATEGORIES, PRIORITIES
from ..network_state import Line, NetworkState, Opp, Section
from ..theme import C, soft
from .references import its_letters
from .supervisors import its_supervisors, supervisor_window
from .network import PEACH, bars, date_box, label, org_window, person, person_window, pill, priority_buttons, progress, small, stage_buttons, task_window, tasks

S = NetworkState
# (a name that opens here comes as ~~Name~~: a Markdown link can't tell an event where it goes)
MARKDOWN = {"a": lambda text, **props: rx.link(text, **{**props, "is_external": True, "color": PEACH, "underline": "always"}),
            "del": lambda text, **_: rx.el.span(text, on_click=S.follow(text), role="button", class_name="pa-name")}
ICONS = {"about": "info", "why": "heart", "dates": "calendar", "requirements": "list-checks", "documents": "files", "admission": "door-open",
         "people": "users", "money": "wallet", "ask": "circle-help", "links": "link", "notes": "notebook-pen", "original": "scroll-text"}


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
            rx.vstack(rx.heading(rx.cond(o.org != "", rx.text.span(o.org_short, cursor="pointer", title="Who you know there, your applications", on_click=S.open_org_named(o.org)), o.detail), " ", rx.text.span(o.kind, color=o.kind_colour), size="6", weight="bold", line_height="1.2"),
                      rx.hstack(rx.cond((o.org != "") & (o.detail != ""), rx.text(o.detail, size="2")),
                                rx.cond((o.org != "") & (o.org != o.org_short), rx.text(o.org, size="2", color="var(--gray-11)")),
                                rx.cond(o.place != "", rx.text(o.place, size="2", color="var(--gray-10)")), column_gap="12px", row_gap="0", wrap="wrap"),
                      spacing="1", min_width="0", flex="1"),
            rx.box(class_name="pa-break"), rx.cond(S.sample, sample_badge()),
            rx.button(rx.icon("pencil", size=14), "Modify", size="2", on_click=S.start_edit),
            rx.cond(o.link != "", rx.link(rx.button(rx.icon("external-link", size=14), "Its website", variant="soft", color_scheme="orange", size="2"),
                                          href=o.link, is_external=True)),
            rx.cond(o.url != "", rx.link(rx.button("Notion", variant="soft", color_scheme="gray", size="2"), href=o.url, is_external=True)),
            rx.icon_button(rx.icon("trash-2", size=15), variant="soft", color_scheme="gray", loading=S.busy, title="Delete", aria_label="Delete",
                           on_click=S.set_deleting(True)),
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
        big(o.round, o.date_label, o.away, rx.cond(o.soon, C["amber"], "var(--gray-12)"), o.round != ""),
        big("Final deadline", o.deadline_label, rx.cond(o.missed, "passed", rx.cond(~o.yours, o.away, "")), rx.cond(o.missed, C["red"], "var(--gray-12)"),
            o.deadline != ""),
        big("Sent", o.applied, "", C["azure"], o.applied != ""),
        big("Ready", o.ready.to_string() + " of " + o.needed.to_string(), rx.cond(o.ready == o.needed, "everything", (o.needed - o.ready).to_string() + " missing"),
            ready, o.needed > 0),
        big("Starts", o.starts_label, "", show=o.starts_label != ""),
        big("Priority", o.rank, "", o.rank_colour, o.rank != ""),
        rx.cond(o.effort > 0, card(rx.vstack(small("How hard to get in"), rx.hstack(rx.text(o.hard, size="5", weight="bold", line_height="1.2"), bars(o.effort),
                                                                                  align="center", spacing="3"), spacing="1"), padding="14px 16px", min_width="0")),
        big("Fit", o.fit, "", rx.cond(o.fit == "High", C["amber"], "var(--gray-12)"), o.fit != ""),
        gap="12px", width="100%", grid_template_columns="repeat(auto-fit, minmax(min(46%, 150px), 1fr))")


# ── its page: one card for each section ───────────────────────────────────

def quiet(icon: str, title: str, on_click, **kw) -> rx.Component:
    return rx.icon_button(rx.icon(icon, size=14), variant="ghost", color_scheme="gray", size="1", type="button", title=title, aria_label=title,
                          on_click=on_click, flex_shrink="0", **kw)


def line_form(x: Line, shape) -> rx.Component:
    """The line, being changed. Enter saves it."""
    return rx.form(rx.vstack(
        rx.input(name="words", default_value=x.label, size="2", width="100%", auto_focus=True, aria_label="Text", placeholder="Its name"),
        rx.cond(shape == "links", rx.input(name="url", default_value=x.url, size="2", width="100%", aria_label="Address", placeholder="https://")),
        rx.hstack(rx.button("Save", size="1", type="submit"), rx.button("Cancel", size="1", type="button", variant="soft", color_scheme="gray", on_click=S.stop_editing),
                  rx.spacer(), rx.button(rx.icon("trash-2", size=13), "Remove", size="1", type="button", variant="ghost", color_scheme="gray",
                                         on_click=S.remove_line(x.key)), width="100%", align="center"),
        spacing="2", width="100%"), on_submit=lambda form: S.save_line(x.key, form), width="100%", padding="6px 0", key=x.key + x.label)


def tick(x: Line) -> rx.Component:
    return rx.el.button(
        rx.cond(x.done, rx.icon("circle-check", size=18, color=C["green"]), rx.icon("circle", size=18, color=C["amber"])),
        type="button", on_click=S.tick_line(x.key, ~x.done), aria_pressed=x.done, aria_label=x.text,
        style={"display": "flex", "flexShrink": "0", "cursor": "pointer", "background": "none", "border": "none", "padding": "1px"})


def one_line(x: Line, shape) -> rx.Component:
    link = rx.link(rx.hstack(rx.icon("external-link", size=14, color=PEACH, flex_shrink="0"), rx.box(
        rx.text(x.text, size="2", weight="medium", color="var(--gray-12)", line_height="1.35", overflow_wrap="anywhere")),
        spacing="2", align="center"), href=x.url, is_external=True, underline="hover", flex="1", min_width="0", title=x.url)
    someone = rx.hstack(
        rx.cond(x.who != "", rx.center(rx.text(x.initials, size="1", weight="bold", color=C["azure"]), width="30px", height="30px", border_radius="50%",
                                       background=soft(C["azure"], "22"), flex_shrink="0")),
        rx.vstack(rx.text(x.text, size="2", weight="medium", line_height="1.35", color=rx.cond(x.done, "var(--gray-10)", "var(--gray-12)")),
                  rx.cond(x.sub != "", small(x.sub)), spacing="0", min_width="0"),
        align="center", spacing="2", flex="1", min_width="0", cursor=rx.cond(x.who != "", "pointer", "default"),
        on_click=rx.cond(x.who != "", S.open_named(x.kind, x.who), rx.noop()))
    words = rx.text(x.text, size="2", line_height="1.45", flex="1", min_width="0", overflow_wrap="anywhere", cursor="text",
                    color=rx.cond(x.tick & x.done, "var(--gray-10)", "var(--gray-12)"), on_click=S.edit_line(x.key), title="Click to change it")
    shown = rx.hstack(
        rx.cond(x.tick, tick(x)),
        rx.cond(~x.tick & (shape != "links") & (shape != "people"), rx.box(width="5px", height="5px", border_radius="50%", background=PEACH, flex_shrink="0", margin_top="8px")),
        rx.cond((shape == "links") & (x.url != ""), link, rx.cond(shape == "people", someone, words)),
        rx.cond((shape != "links") & (x.url != ""), rx.link(rx.icon("external-link", size=13), href=x.url, is_external=True, color=PEACH, display="flex", title=x.url)),
        rx.cond((shape != "people") & (x.who != ""), quiet("user-round", "Open", S.open_named(x.kind, x.who))),
        rx.cond((shape == "people") & (x.who == "") & (S.o.area == "university"), rx.button(rx.icon("graduation-cap", size=13), "Possible supervisor", size="1", variant="ghost",
                                                                                            color_scheme="orange", on_click=S.line_to_supervisor(x.key), loading=S.busy, flex_shrink="0")),
        rx.cond((shape == "people") & (x.who == "") & (S.o.area != "university"), rx.button(rx.icon("user-plus", size=13), "Add to People", size="1", variant="ghost", color_scheme="orange",
                                                                on_click=S.add_person(x.key), loading=S.busy, flex_shrink="0")),
        quiet("pencil", "Change", S.edit_line(x.key), class_name="pa-quiet"),
        align=rx.cond(shape == "people", "center", "start"), spacing="3", width="100%", padding="4px 0", class_name="pa-line")
    return rx.cond(S.line == x.key, line_form(x, shape), shown)


def add_line(x: Section) -> rx.Component:
    return rx.form(rx.hstack(
        rx.icon("plus", size=14, color="var(--gray-9)", flex_shrink="0"),
        rx.el.input(name="words", placeholder=x.hint, auto_complete="off", list=rx.cond(x.shape == "people", "pa-people", ""), class_name="pa-add",
                    aria_label="Add to " + x.title),
        align="center", spacing="2", width="100%"), on_submit=lambda form: S.add_line(x.at, form), reset_on_submit=True, width="100%")


def as_text(x: Section) -> rx.Component:
    """The whole section, as text."""
    return rx.vstack(
        rx.cond(x.key == "", rx.input(value=S.p_title, on_change=lambda v: S.set_part("p_title", v), size="2", width="100%", aria_label="Title")),
        rx.text_area(value=S.p_text, on_change=lambda v: S.set_part("p_text", v), rows=rx.cond(x.long, "18", "8"), width="100%", placeholder=x.hint,
                     auto_focus=True, aria_label="Text"),
        rx.hstack(rx.button("Save", size="2", on_click=S.save_part), rx.button("Cancel", size="2", variant="soft", color_scheme="gray", on_click=S.stop_editing),
                  rx.select.root(rx.select.trigger(placeholder="@ Name someone", variant="ghost"), rx.select.content(rx.foreach(S.names, lambda n: rx.select.item(n, value=n))),
                                 value="", on_change=S.name_in_part),
                  rx.spacer(), rx.button(rx.icon("trash-2", size=14), "Remove the section", size="2", variant="ghost", color_scheme="gray", on_click=S.remove_part(x.at)),
                  width="100%", align="center", wrap="wrap", spacing="4"),
        small("- starts a list, - [ ] a box to tick, ## a new section. @Name links someone you have."), spacing="3", width="100%")


def section(x: Section) -> rx.Component:
    shown = ~x.long | S.open_parts.contains(x.title)
    text = rx.vstack(
        rx.cond(x.show == "", rx.text(x.hint, size="2", color="var(--gray-9)", cursor="text", on_click=S.edit_part(x.at)),
                rx.cond(shown, rx.box(rx.markdown(x.show, component_map=MARKDOWN), font_size="14px", line_height="1.55", color="var(--gray-12)", width="100%",
                                      class_name="pa-prose"), rx.text(x.start, size="2", color="var(--gray-11)"))),
        rx.cond(x.long, rx.text(rx.cond(shown, "Show less", "Read it all"), size="1", color=PEACH, cursor="pointer", on_click=S.toggle_part(x.title))),
        spacing="1", width="100%")
    return card(rx.vstack(
        rx.hstack(rx.match(x.key, *[(k, rx.icon(i, size=16, color=PEACH, flex_shrink="0")) for k, i in ICONS.items()],
                           rx.icon("text", size=16, color=PEACH, flex_shrink="0")),
                  rx.text(x.title, size="3", weight="bold", min_width="0"),
                  rx.cond(x.total > 0, small(x.done.to_string() + " of " + x.total.to_string())), rx.spacer(),
                  rx.cond(S.part != x.at, quiet("pencil", "Edit " + x.title, S.edit_part(x.at))), width="100%", align="center", spacing="2"),
        rx.cond(S.part == x.at, as_text(x), rx.cond(x.shape == "text", text, rx.vstack(
            rx.foreach(x.lines, lambda r: one_line(r, x.shape)), add_line(x), spacing="0", width="100%"))),
        spacing="2", width="100%"), width="100%", min_width="0", padding="14px 16px",
        grid_column=rx.cond((x.shape == "text") | (S.part == x.at) | (x.key == "admission"), "1 / -1", "auto"))


def order() -> rx.Component:
    return rx.cond(~S.in_order & ~S.reading, rx.hstack(
        rx.icon("list-tree", size=16, color=C["amber"], flex_shrink="0"),
        rx.text("In Notion this page is still written its own way. Here it's already sorted into sections; the first change you make sorts it there too. "
                "No line is dropped.", size="2", color="var(--gray-11)", flex="1", min_width="220px"),
        rx.button("Sort it in Notion now", size="2", variant="soft", color_scheme="orange", on_click=S.put_in_order, loading=S.writing),
        width="100%", align="center", wrap="wrap", spacing="3", padding="10px 14px", border_radius="10px", background=soft(C["amber"], "14")))


def more_parts() -> rx.Component:
    return rx.hstack(
        small("Add a section:"),
        rx.foreach(S.could_have, lambda n: rx.button(rx.icon("plus", size=12), n.title, size="1", variant="soft", color_scheme="gray", on_click=S.add_part(n.key))),
        rx.form(rx.el.input(name="name", placeholder="Your own…", auto_complete="off", class_name="pa-add", aria_label="Your own section", style={"width": "110px"}),
                on_submit=S.add_own_part, reset_on_submit=True, width="auto"),
        width="100%", align="center", wrap="wrap", spacing="2", row_gap="8px")


def saving() -> rx.Component:
    """Stays in sight at the bottom while there's something to say."""
    return rx.cond(S.writing | S.can_undo, rx.hstack(
        rx.cond(S.writing, rx.hstack(rx.spinner(size="1"), small("Saving to Notion…"), align="center", spacing="2"), small("Saved in Notion")),
        rx.cond(S.can_undo, rx.button(rx.icon("undo-2", size=13), "Undo", size="1", variant="ghost", color_scheme="gray", on_click=S.undo)),
        align="center", spacing="4", padding="8px 14px", border_radius="999px", background=C["box"], border="1px solid var(--gray-6)",
        position="sticky", bottom="16px", z_index="5", align_self="center"))


def page_text() -> rx.Component:
    return rx.vstack(
        rx.el.datalist(rx.foreach(S.people_groups, lambda g: rx.fragment(rx.foreach(g.people, lambda p: rx.el.option(value=p.name)))), id="pa-people"),
        order(),
        rx.cond(S.reading, rx.hstack(rx.spinner(size="1"), small("Reading its page in Notion…"), align="center", spacing="2")),
        rx.grid(rx.foreach(S.sections, section), gap="var(--space-3)", width="100%", align_items="stretch", grid_auto_flow="dense",
                grid_template_columns="repeat(auto-fit, minmax(min(100%, 280px), 1fr))"),
        rx.cond(~S.reading, more_parts()), saving(),
        spacing="3", width="100%", min_width="0")


def delete_window() -> rx.Component:
    return rx.alert_dialog.root(rx.alert_dialog.content(
        rx.alert_dialog.title("Delete " + S.o.name + "?", size="4"),
        rx.alert_dialog.description("It goes to Notion's trash, where you can restore it for 30 days. Its tasks and people stay.",
                                    size="2", color="var(--gray-11)"),
        rx.hstack(rx.alert_dialog.cancel(rx.button("Cancel", variant="soft", color_scheme="gray")),
                  rx.alert_dialog.action(rx.button("Delete", color_scheme="red", on_click=S.delete)),
                  justify="end", spacing="3", padding_top="16px", width="100%"),
        max_width="420px", background=C["box"]), open=S.deleting, on_open_change=S.set_deleting)


def edit_window() -> rx.Component:
    """Everything about it, in one form."""
    def text(title: str, name: str, **kw) -> rx.Component:
        return rx.vstack(label(title), rx.input(value=S.e[name], on_change=lambda v: S.set_e(name, v), width="100%", **kw), spacing="1", width="100%",
                         min_width="0")

    def pick(title: str, name: str, options: dict) -> rx.Component:
        return rx.vstack(label(title), rx.select.root(
            rx.select.trigger(width="100%"),
            rx.select.content(rx.select.item("Not said", value="none"), *[rx.select.item(t, value=k) for k, t in options.items()]),
            value=rx.cond(S.e[name] == "", "none", S.e[name]), on_change=lambda v: S.set_e(name, v)), spacing="1", width="100%")

    def two(*children) -> rx.Component:
        return rx.grid(*children, columns=rx.breakpoints(initial="1", sm="2"), gap="12px", width="100%")
    return rx.dialog.root(rx.dialog.content(
        rx.el.datalist(rx.foreach(S.countries, lambda x: rx.el.option(value=x)), id="pa-countries"),
        rx.el.datalist(rx.foreach(S.org_names, lambda x: rx.el.option(value=x)), id="pa-orgs"),
        rx.dialog.title("Modify", size="5"),
        rx.vstack(
            text("Name", "name", size="3"),
            two(text("Where", "org", list="pa-orgs"), pick("Kind", "category", CATEGORIES), text("Country", "place", list="pa-countries"), text("Pay", "pay"),
                text("I want to send it by", "apply_by", type="date"), text("Final deadline", "deadline", type="date"),
                text("Starts", "starts", type="date"), text("Its website", "link", placeholder="https://"),
                pick("Priority", "priority", {k: t for k, t, *_ in PRIORITIES}),
                pick("Fit", "fit", {"HIGH": "High", "MEDIUM": "Medium", "LOW": "Low"}),
                pick("How hard to get in", "hard", {"EASY": "Easy", "MEDIUM": "Medium", "HARD": "Hard"})),
            text("People, separated by commas (new ones are added)", "people"),
            rx.vstack(label("Notes"), rx.text_area(value=S.e["notes"], on_change=lambda v: S.set_e("notes", v), rows="3", width="100%"), spacing="1", width="100%"),
            spacing="4", width="100%"),
        rx.hstack(rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")), rx.spacer(),
                  rx.button("Save", on_click=S.save_edit, loading=S.busy), width="100%", padding_top="18px"),
        max_width="600px", background=C["box"], on_open_auto_focus=rx.prevent_default), open=S.editing, on_open_change=S.set_editing)


def when() -> rx.Component:
    o = S.o
    return block("Where it is", stage_buttons(), priority_buttons(), rx.grid(
        rx.vstack(label("I want to send it by"), date_box(o.apply_by, o.id, lambda v, left: S.set_date("Apply By", v, left), width="100%"), spacing="1"),
        rx.vstack(label("Final deadline"), date_box(o.deadline, o.id + "d", lambda v, left: S.set_date("Deadline", v, left), width="100%"), spacing="1"),
        columns="2", gap="12px", width="100%"),
        rx.cond(o.pay != "", rx.vstack(label("Pay"), rx.text(o.pay, size="2"), spacing="1")))


def todo() -> rx.Component:
    return card(tasks(S.todo, "", rx.button(rx.icon("list-checks", size=13), "Add the usual ones", size="1", variant="ghost", color_scheme="gray",
                                            on_click=S.add_checklist, loading=S.busy)), width="100%")


def notes() -> rx.Component:
    o = S.o
    return block("In a line", rx.text_area(default_value=o.notes, key=o.id + o.notes + "n", on_blur=lambda v: S.set_field("Notes", v), size="2", rows="3", width="100%",
                                       placeholder="Shows on its card"))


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
    left = page_text()
    right = rx.vstack(when(), its_letters(), todo(), helpers(), decides(), happened(), before(), notes(), spacing="4", width="100%", min_width="0")
    return frame("network", head(), numbers(), its_supervisors(),
                 rx.grid(left, right, gap="var(--space-4)", width="100%", align_items="start",
                         grid_template_columns=rx.breakpoints(initial="minmax(0, 1fr)", md="minmax(0, 3fr) minmax(0, 2fr)")),
                 person_window(), org_window(), edit_window(), delete_window(), task_window(), supervisor_window())
