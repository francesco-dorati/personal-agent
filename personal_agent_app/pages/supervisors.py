"""Possible supervisors: all of them (University › Supervisors), the ones of an application on its page, and the window of one."""
import reflex as rx

from ..layout import card
from ..network_state import NetworkState, Opp, Supervisor, SupervisorGroup
from ..supervisors_data import INTEREST, STATES
from ..theme import C, soft

S = NetworkState
PEACH = C["peach"]
STOP = rx.stop_propagation


def small(text, **kw) -> rx.Component:
    return rx.text(text, **{"size": "1", "color": "var(--gray-10)", **kw})


def states(s: Supervisor) -> rx.Component:
    """Where you are with them; one tap changes it, like the referees."""
    def one(key: str, title: str, colour: str) -> rx.Component:
        on = s.state == key
        return rx.el.button(title, type="button", on_click=S.set_supervisor(s.id, key).stop_propagation, aria_pressed=on, disabled=S.busy, style={
            "padding": "5px 9px", "borderRadius": "7px", "cursor": "pointer", "fontSize": "12px", "whiteSpace": "nowrap", "border": "none",
            "fontWeight": rx.cond(on, "600", "400"), "color": rx.cond(on, colour if colour != C["muted"] else "var(--gray-12)", "var(--gray-10)"),
            "background": rx.cond(on, soft(colour, "2e"), "transparent")})
    return rx.hstack(*[one(k, t, c) for k, t, c in STATES], spacing="1", padding="3px", border_radius="9px", background="var(--gray-a2)", width="fit-content")


def tag(o: Opp) -> rx.Component:
    """An application they're for."""
    return rx.box(rx.text(rx.cond(o.detail != "", o.kind + " " + o.detail, o.kind), size="1", color=o.kind_colour, truncate=True), padding="2px 9px", border_radius="999px", max_width="100%",
                  border="1px solid", border_color=o.kind_colour, cursor="pointer", title=o.name, _hover={"background": "var(--gray-a3)"}, on_click=S.open_opp(o.id).stop_propagation)


def one(s: Supervisor, tags: bool = True) -> rx.Component:
    """What they do, why them, if they have places, and where you are with them."""
    return card(rx.vstack(
        rx.hstack(
            rx.vstack(rx.text(s.name, size="3", weight="bold", line_height="1.25"), rx.cond(s.works != "", rx.text(s.works, size="2", color="var(--gray-11)", line_height="1.4")),
                      spacing="1", min_width="0", flex="1"),
            rx.cond(s.interest != "", small(s.interest_label, color=s.interest_colour, weight="medium", title="How much you want to work with them", padding_top="3px")),
            rx.cond(s.email != "", rx.link(rx.icon("mail", size=15), href="mailto:" + s.email, color="var(--gray-11)", title=s.email, display="flex", padding_top="3px", on_click=STOP)),
            rx.cond(s.link != "", rx.link(rx.icon("external-link", size=15), href=s.link, is_external=True, color="var(--gray-11)", title="Website", display="flex", padding_top="3px", on_click=STOP)),
            align="start", spacing="3", width="100%"),
        rx.cond(s.why != "", rx.text(s.why, size="2", line_height="1.5", style={"display": "-webkit-box", "WebkitLineClamp": "4", "WebkitBoxOrient": "vertical", "overflow": "hidden"})),
        rx.cond(s.openings != "", rx.hstack(rx.icon("door-open", size=14, color=C["green"], flex_shrink="0", margin_top="2px"), rx.text(s.openings, size="2", color="var(--gray-12)", line_height="1.4"),
                                             align="start", spacing="2")),
        rx.cond(tags & (s.opps.length() > 0), rx.flex(rx.foreach(s.opps, tag), wrap="wrap", gap="6px", width="100%")),
        rx.spacer(),
        rx.flex(states(s),
                rx.cond(s.wrote != "", small(s.wrote, color=rx.cond(s.quiet, C["amber"], "var(--gray-10)"), title=rx.cond(s.quiet, "No answer for a while: write again?", "Last contact"))),
                rx.cond(s.person != "", rx.button(rx.icon("user-round", size=13), "In People", size="1", variant="ghost", color_scheme="blue", on_click=S.open_person(s.person).stop_propagation)),
                rx.cond(s.could_know, rx.button(rx.icon("user-plus", size=13), "Add to People", size="1", variant="soft", color_scheme="orange", disabled=S.busy,
                                                on_click=S.supervisor_to_people(s.id).stop_propagation)),
                wrap="wrap", align="center", column_gap="14px", row_gap="8px", width="100%"),
        spacing="3", width="100%", height="100%"),
        class_name="pa-sup", padding="14px 16px", min_width="0", height="100%", cursor="pointer", opacity=rx.cond(s.state == "DECLINED", "0.6", "1"), _hover={"border_color": "var(--gray-7)"},
        on_click=S.open_supervisor(s.id))


def grid(found, tags: bool = True) -> rx.Component:
    return rx.grid(rx.foreach(found, lambda s: one(s, tags)), gap="12px", width="100%", grid_template_columns="repeat(auto-fill, minmax(min(100%, 390px), 1fr))")


def new() -> rx.Component:
    return rx.button(rx.icon("plus", size=14), "Supervisor", size="2", variant="soft", color_scheme="gray", on_click=S.open_supervisor(""))


def supervisors(kinds: rx.Component) -> rx.Component:
    def pick(key: str, title: str) -> rx.Component:
        on = S.s_state == key
        return rx.hstack(rx.text(title, size="2", weight=rx.cond(on, "bold", "regular"), white_space="nowrap"), small(S.s_counts[key]), align="center", spacing="2", padding="6px 14px",
                         border_radius="7px", cursor="pointer", flex_shrink="0", role="tab", custom_attrs={"aria-selected": on}, background=rx.cond(on, soft(PEACH, "26"), "transparent"),
                         on_click=S.pick_state(key))

    def group(g: SupervisorGroup) -> rx.Component:
        return rx.vstack(rx.hstack(rx.text(g.title, size="3", weight="bold"), small(g.found.length()), align="baseline", spacing="2"), grid(g.found), spacing="3", width="100%", padding_top="6px")
    return rx.cond(S.s_missing, card(rx.text("The database Supervisors isn't in Notion yet, or the server hasn't seen it: refresh in a minute.", size="2", color=C["amber"]), width="100%"), rx.vstack(
        rx.flex(rx.hstack(pick("", "All"), *[pick(k, t) for k, t, _ in STATES], class_name="pa-switch", role="tablist", spacing="1", padding="4px", border_radius="10px", background="var(--gray-a2)",
                          border=f"1px solid {C['line']}", width="fit-content", max_width="100%", overflow_x="auto"),
                kinds, rx.spacer(), new(), wrap="wrap", gap="10px", width="100%", align="center"),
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
            two(text("Name", "name", placeholder="A professor or a lab"), text("Where", "org", list="pa-orgs-s", placeholder="University")),
            text("Works on", "works", placeholder="Robot learning, manipulation"),
            lines("Why them", "why", "3", "A paper or a project of theirs, and how it fits your work"),
            text("Openings", "openings", placeholder="Looking for PhDs for fall 2027"),
            rx.flex(rx.vstack(label("Where you are"), rx.hstack(*[pill(t, S.s_form["state"] == k, S.set_s("state", k), c) for k, t, c in STATES], spacing="1", wrap="wrap"), spacing="1"),
                    rx.vstack(label("How much you want it"), rx.hstack(*[pill(t, S.s_form["interest"] == k, S.set_s("interest", k), c) for k, t, c in INTEREST], spacing="1"), spacing="1"),
                    wrap="wrap", gap="14px 20px"),
            two(text("Email", "email", placeholder="name@university.edu"), text("Website", "link", placeholder="https://"), text("Last contact", "contacted", type="date")),
            rx.vstack(rx.hstack(label("For which applications"), small(S.s_opps.length().to_string() + " chosen"), spacing="2", align="center"),
                      rx.flex(rx.foreach(S.study, opp), wrap="wrap", gap="6px", width="100%", max_height="170px", overflow_y="auto"),
                      rx.cond(S.s_others > 0, small("Also linked to " + S.s_others.to_string() + " closed")), spacing="2", width="100%"),
            rx.cond(S.s_problem != "", rx.text(S.s_problem, size="2", color=C["red"])),
            spacing="4", width="100%"),
        rx.hstack(rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")), rx.spacer(),
                  rx.button(rx.cond(S.s_id == "", "Add", "Save"), on_click=S.save_supervisor, loading=S.busy), width="100%", padding_top="18px", align="center"),
        max_width="620px", background=C["box"], on_open_auto_focus=rx.prevent_default), open=S.s_open, on_open_change=S.set_s_open)
