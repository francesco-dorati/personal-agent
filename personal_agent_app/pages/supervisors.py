"""Possible supervisors: all of them (University › Supervisors), the ones of an application on its page, and the window of one."""
import reflex as rx

from ..layout import delete_button, bars, card
from ..network_state import NetworkState, Student, Opp, Supervisor, SupervisorGroup
from ..supervisors_data import HARD, MATCH, MPHILS, PRIORITY, SORTS, STATES
from ..theme import C, soft
from .papers import small, universities

S = NetworkState
PEACH = C["peach"]
STOP = rx.stop_propagation


def states(s: Supervisor | Student) -> rx.Component:
    """Where you are with them: tap to change it."""
    return rx.dropdown_menu.root(
        rx.dropdown_menu.trigger(rx.el.button(
            rx.match(s.state, *[(k, rx.hstack(rx.box(width="8px", height="8px", border_radius="50%", background=c), rx.text(t, size="1", weight="medium"), align="center", spacing="2")) for k, t, c in STATES], rx.text("Found", size="1")),
            rx.icon("chevron-down", size=12, color="var(--gray-10)"), type="button", disabled=S.busy, aria_label="Where you are with " + s.name, on_click=STOP,
            style={"display": "inline-flex", "alignItems": "center", "gap": "8px", "padding": "6px 11px", "borderRadius": "9px", "border": "none", "cursor": "pointer", "color": "var(--gray-12)",
                   "background": "var(--gray-a3)"})),
        rx.dropdown_menu.content(*[rx.dropdown_menu.item(rx.box(width="8px", height="8px", border_radius="50%", background=c), t, on_click=S.set_supervisor(s.id, k)) for k, t, c in STATES], on_click=STOP))


def wrote(s: Supervisor | Student) -> rx.Component:
    """Tap it when you've sent an email: it keeps the day."""
    return rx.button(rx.icon("mail-check", size=13), "I wrote today", size="1", variant="ghost", color_scheme="gray", disabled=S.busy, aria_label="Wrote today to " + s.name,
                     title="You've sent an email today: it keeps the date, and they're Contacted", on_click=S.wrote_today(s.id))


def facts(s: Supervisor) -> rx.Component:
    """How close, how hard, and if they take MPhils."""
    return rx.cond((s.match_label != "") | (s.effort > 0) | (s.mphils != "") | (s.would != ""), rx.flex(
        rx.cond(s.match_label != "", small(s.match_label + " match", color=s.match_colour, weight="medium")),
        rx.cond(s.effort > 0, rx.hstack(bars(s.effort), small(s.hard_label), align="center", spacing="2", title="How hard it is to get in")),
        rx.match(s.mphils, ("YES", small("Takes MPhils", color=C["green"])), ("ASK", small("Ask about MPhils", color=C["amber"])), ("NO", small("No MPhils", color=C["red"])), rx.fragment()),
        rx.cond(s.would != "", small("Would do it " + s.would, color=C["green"], weight="medium", title="The average of your scores on their papers")),
        wrap="wrap", column_gap="16px", row_gap="4px", align="center"))


def tag(o: Opp) -> rx.Component:
    """An application they're for."""
    return rx.box(rx.text(rx.cond(o.detail != "", o.kind + " " + o.detail, o.kind), size="1", color=o.kind_colour, truncate=True), padding="2px 9px", border_radius="999px", max_width="100%",
                  border="1px solid", border_color=o.kind_colour, cursor="pointer", title=o.name, _hover={"background": "var(--gray-a3)"}, on_click=S.open_opp(o.id).stop_propagation)


def said(icon: str, colour: str, title: str, text) -> rx.Component:
    """What they ask for, with its name in front."""
    return rx.cond(text != "", rx.hstack(rx.icon(icon, size=14, color=colour, flex_shrink="0", margin_top="2px"), rx.text(rx.text.span(title + " ", color="var(--gray-10)"), text, size="2", color="var(--gray-12)",
                   line_height="1.4", white_space="pre-line", overflow_wrap="anywhere"), align="start", spacing="2"))


def one(s: Supervisor, tags: bool = True) -> rx.Component:
    """What they do, why them, if they have places, and where you are with them."""
    return card(rx.vstack(
        rx.hstack(
            rx.vstack(rx.text(s.name, size="3", weight="bold", line_height="1.25"), rx.cond(s.place != "", rx.text(s.place, size="1", weight="medium", color="var(--gray-11)")), rx.cond(s.lab != "", small(s.lab)), rx.cond(s.works != "", rx.text(s.works, size="2", color="var(--gray-11)", line_height="1.4")),
                      spacing="1", min_width="0", flex="1"),
            rx.cond(s.rank != "", rx.box(rx.text(s.rank, size="1", weight="medium", color=s.rank_colour), padding="1px 9px", border_radius="999px", border="1px solid", border_color=s.rank_colour, title="Your priority")),
            rx.cond(s.email != "", rx.link(rx.icon("mail", size=15), href="mailto:" + s.email, color="var(--gray-11)", title=s.email, display="flex", padding_top="3px", on_click=STOP)),
            rx.cond(s.link != "", rx.link(rx.icon("external-link", size=15), href=s.link, is_external=True, color="var(--gray-11)", title="Website", display="flex", padding_top="3px", on_click=STOP)),
            align="start", spacing="3", width="100%"),
        facts(s),
        rx.cond(s.why != "", rx.text(s.why, size="2", line_height="1.5", style={"display": "-webkit-box", "WebkitLineClamp": "4", "WebkitBoxOrient": "vertical", "overflow": "hidden"})),
        said("door-open", C["green"], "Places:", s.openings), said("list-checks", C["amber"], "To apply:", s.notes),
        rx.cond(tags & (s.opps.length() > 0), rx.flex(rx.foreach(s.opps, tag), wrap="wrap", gap="6px", width="100%")),
        rx.spacer(),
        rx.flex(states(s),
                rx.cond(s.wrote != "", small(s.wrote, color=rx.cond(s.quiet, C["amber"], "var(--gray-10)"), title=rx.cond(s.quiet, "No answer for a while: write again, or set No reply", "Last contact"))),
                rx.cond(s.person != "", rx.button(rx.icon("user-round", size=13), "In People", size="1", variant="ghost", color_scheme="blue", on_click=S.open_person(s.person).stop_propagation)),
                rx.cond(s.could_know, rx.button(rx.icon("user-plus", size=13), "Add to People", size="1", variant="soft", color_scheme="orange", disabled=S.busy,
                                                on_click=S.supervisor_to_people(s.id).stop_propagation)),
                wrap="wrap", align="center", column_gap="14px", row_gap="8px", width="100%"),
        spacing="3", width="100%", height="100%"),
        class_name="pa-sup", padding="14px 16px", min_width="0", height="100%", cursor="pointer", opacity=rx.cond((s.state == "DECLINED") | (s.state == "NO-REPLY"), "0.6", "1"), _hover={"border_color": "var(--gray-7)"},
        on_click=S.open_supervisor_page(s.id))


def grid(found, tags: bool = True) -> rx.Component:
    return rx.grid(rx.foreach(found, lambda s: one(s, tags)), gap="12px", width="100%", grid_template_columns="repeat(auto-fill, minmax(min(100%, 390px), 1fr))")


def new() -> rx.Component:
    return rx.button(rx.icon("plus", size=14), "Supervisor", size="2", variant="soft", color_scheme="gray", on_click=S.open_supervisor(""))


def supervisors(kinds: rx.Component) -> rx.Component:
    def pick(key: str, title: str) -> rx.Component:
        on = S.s_state == key
        return rx.cond((S.s_counts[key] > 0) | on | (key == ""), rx.hstack(rx.text(title, size="2", weight=rx.cond(on, "bold", "regular"), white_space="nowrap"), small(S.s_counts[key]), align="center", spacing="2", padding="6px 14px",
                         border_radius="7px", cursor="pointer", flex_shrink="0", role="tab", custom_attrs={"aria-selected": on}, background=rx.cond(on, soft(PEACH, "26"), "transparent"),
                         on_click=S.pick_state(key)))

    def group(g: SupervisorGroup) -> rx.Component:
        return rx.vstack(rx.cond(g.title != "", rx.hstack(rx.text(g.title, size="3", weight="bold"), small(g.found.length()), align="baseline", spacing="2")), grid(g.found), spacing="3", width="100%", padding_top="6px")
    return rx.cond(S.s_missing, card(rx.text("The database Supervisors isn't in Notion yet, or the server hasn't seen it: refresh in a minute.", size="2", color=C["amber"]), width="100%"), rx.vstack(
        rx.flex(rx.hstack(pick("", "All"), *[pick(k, t) for k, t, _ in STATES], class_name="pa-switch", role="tablist", spacing="1", padding="4px", border_radius="10px", background="var(--gray-a2)",
                          border=f"1px solid {C['line']}", width="fit-content", max_width="100%", overflow_x="auto"),
                universities(S.s_unis), kinds,
                rx.hstack(rx.dropdown_menu.root(
                    rx.dropdown_menu.trigger(rx.button(rx.icon("arrow-up-down", size=14), rx.match(S.s_sort, *[(k, t) for k, t, _ in SORTS], ""), size="2", variant="soft", color_scheme="gray", aria_label="Sort", title="Sort")),
                    rx.dropdown_menu.content(*[rx.dropdown_menu.item(rx.box(rx.cond(S.s_sort == k, rx.icon("check", size=14)), width="14px"), t, title=h, on_click=S.sort_supervisors(k)) for k, t, h in SORTS], rx.dropdown_menu.separator(),
                                             rx.dropdown_menu.item(rx.box(rx.cond(S.s_by_org, rx.icon("check", size=14)), width="14px"), "Grouped by university", title="The nearest deadline first",
                                                                   on_click=S.group_supervisors(~S.s_by_org)))),
                new(), spacing="2", align="center", margin_left="auto"), wrap="wrap", gap="10px", width="100%", align="center"),
        rx.foreach(S.s_groups, group),
        rx.cond(S.s_groups.length() == 0, rx.text("Nobody here yet. Add the professors and labs you'd like to work with.", size="2", color="var(--gray-10)")),
        spacing="4", width="100%", align="stretch"))


def its_supervisors() -> rx.Component:
    """On the page of an application."""
    return rx.cond((S.o.area == "university") & ~S.s_missing, rx.vstack(
        rx.hstack(rx.text("Possible supervisors", size="4", weight="bold"), rx.cond(S.o_supervisors.length() > 0, small(S.o_supervisors.length())), rx.spacer(), new(),
                  align="center", spacing="2", width="100%"),
        rx.cond(S.o_supervisors.length() > 0, grid(S.o_supervisors, False), rx.text("Nobody yet. Add the professors you'd like to work with.", size="2", color="var(--gray-10)")),
        spacing="3", width="100%", padding_y="4px"))


def supervisor_window() -> rx.Component:
    def label(text: str) -> rx.Component:
        return rx.text(text, size="1", color="var(--gray-11)")

    def text(title: str, name: str, **kw) -> rx.Component:
        return rx.vstack(label(title), rx.input(value=S.s_form[name], on_change=lambda v: S.set_s(name, v), width="100%", aria_label=title, **kw), spacing="1", width="100%", min_width="0")

    def lines(title: str, name: str, rows: str, hint: str) -> rx.Component:
        return rx.vstack(label(title), rx.text_area(value=S.s_form[name], on_change=lambda v: S.set_s(name, v), rows=rows, width="100%", placeholder=hint, aria_label=title), spacing="1", width="100%")

    def pill(text, on, press, colour, **kw) -> rx.Component:
        return rx.el.button(text, type="button", on_click=press, aria_pressed=on, style={
            "padding": "6px 12px", "borderRadius": "999px", "cursor": "pointer", "fontSize": "12.5px", "textAlign": "left", "maxWidth": "100%",
            "color": rx.cond(on, "var(--gray-12)", "var(--gray-11)"), "background": rx.cond(on, soft(colour, "30"), "var(--gray-a2)"),
            "border": rx.cond(on, f"1px solid {colour}", f"1px solid {C['line']}")}, **kw)

    def picks(title: str, name: str, options: list) -> rx.Component:
        return rx.vstack(label(title), rx.flex(*[pill(t, S.s_form[name] == k, S.set_s(name, k), c, custom_attrs={"aria-label": title + ": " + t}) for k, t, c in options], wrap="wrap", gap="4px"), spacing="1")

    def opp(o: Opp) -> rx.Component:
        return pill(rx.fragment(rx.cond(o.org != "", o.org_short, o.detail), " ", rx.text.span(o.kind, color=o.kind_colour),
                                rx.cond((o.org != "") & (o.detail != ""), rx.text.span(" · " + o.detail, color="var(--gray-10)"))), S.s_opps.contains(o.id), S.toggle_s_opp(o.id), PEACH, title=o.name)

    def two(*children) -> rx.Component:
        return rx.grid(*children, columns=rx.breakpoints(initial="1", sm="2"), gap="12px", width="100%")
    return rx.dialog.root(rx.dialog.content(
        rx.el.datalist(rx.foreach(S.org_names, lambda x: rx.el.option(value=x)), id="pa-orgs-s"),
        rx.hstack(rx.dialog.title(rx.cond(S.s_id == "", "New possible supervisor", "Possible supervisor"), size="5", margin="0"), rx.spacer(),
                  rx.cond(S.s_url != "", rx.link(rx.icon("external-link", size=15), href=S.s_url, is_external=True, color="var(--gray-11)", title="Open in Notion", display="flex")),
                  align="center", width="100%", padding_bottom="14px"),
        rx.vstack(
            two(text("Name", "name", placeholder="A professor"), text("Where", "org", list="pa-orgs-s", placeholder="University")),
            two(text("Department", "department", placeholder="CSE"), text("Lab", "lab", placeholder="Its name")),
            text("Works on", "works", placeholder="Robot learning, manipulation"),
            lines("Why them", "why", "3", "A paper or a project of theirs, and how it fits your work"),
            lines("Places and requirements", "openings", "2", "Looking for PhDs for fall 2027, with a first author paper"),
            lines("How to apply to them", "notes", "3", "What to put in the email, how long they take to answer"),
            picks("Where you are", "state", STATES),
            two(picks("Match: how close their topics are", "match", MATCH), picks("How hard to get in", "hard", HARD),
                picks("Takes MPhils", "mphils", MPHILS), picks("Your priority", "priority", PRIORITY)),
            two(text("Email", "email", placeholder="name@university.edu"), text("Website", "link", placeholder="https://"), text("Last contact", "contacted", type="date")),
            rx.vstack(rx.hstack(label("For which applications"), small(S.s_opps.length().to_string() + " chosen"), spacing="2", align="center"),
                      rx.flex(rx.foreach(S.study, opp), wrap="wrap", gap="6px", width="100%", max_height="170px", overflow_y="auto"),
                      rx.cond(S.s_others > 0, small("Also linked to " + S.s_others.to_string() + " closed")), spacing="2", width="100%"),
            rx.cond(S.s_problem != "", rx.text(S.s_problem, size="2", color=C["red"])),
            spacing="4", width="100%"),
        rx.hstack(rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")), rx.spacer(),
                  rx.cond(S.s_id != "", delete_button("Supervisors", S.s_id, S.s_form["name"])),
                  rx.button(rx.cond(S.s_id == "", "Add", "Save"), on_click=S.save_supervisor, loading=S.busy), width="100%", padding_top="18px", align="center"),
        max_width="620px", background=C["box"], on_open_auto_focus=rx.prevent_default), open=S.s_open, on_open_change=S.set_s_open)
