"""The References tab of Opportunities: who can write you a letter, and the letters each application needs."""
import reflex as rx

from ..layout import card
from ..letters_data import ASKED, LETTERS, RANKS
from ..network_state import Letter, Need, NetworkState, Referee
from ..theme import C, soft

S = NetworkState


def small(text, **kw) -> rx.Component:
    return rx.text(text, **{"size": "1", "color": "var(--gray-10)", **kw})


def asked(p: Referee) -> rx.Component:
    """Where you are with someone; one tap changes it."""
    def one(key: str, title: str, colour: str) -> rx.Component:
        on = p.state == key
        return rx.el.button(title, type="button", on_click=S.set_referee(p.id, key), aria_pressed=on, style={
            "padding": "5px 10px", "borderRadius": "7px", "cursor": "pointer", "fontSize": "12px", "whiteSpace": "nowrap", "border": "none",
            "fontWeight": rx.cond(on, "600", "400"), "color": rx.cond(on, colour if colour != C["muted"] else "var(--gray-12)", "var(--gray-10)"),
            "background": rx.cond(on, soft(colour, "2e"), "transparent")})
    return rx.hstack(*[one(k, t, c) for k, t, c in ASKED], spacing="1", padding="3px", border_radius="9px", background="var(--gray-a2)", flex_shrink="0")


def rank(p: Referee) -> rx.Component:
    """Who to write to first."""
    names = {k: (short, colour) for k, _, short, colour in RANKS}
    return rx.dropdown_menu.root(
        rx.dropdown_menu.trigger(rx.el.button(
            rx.match(p.rank, *[(k, rx.text.span(short, style={"color": colour if colour != C["muted"] else "var(--gray-11)"})) for k, (short, colour) in names.items()], rx.text.span("When?")),
            rx.icon("chevron-down", size=12), type="button", disabled=S.busy, aria_label="When to ask " + p.name,
            style={"display": "inline-flex", "alignItems": "center", "justifyContent": "space-between", "gap": "4px", "width": "82px", "padding": "6px 10px", "borderRadius": "9px", "border": "none",
                   "cursor": "pointer", "fontSize": "12px", "color": "var(--gray-10)", "background": "var(--gray-a2)", "flexShrink": "0"})),
        rx.dropdown_menu.content(
            *[rx.dropdown_menu.item(title, on_click=S.rank_referee(p.id, k)) for k, title, _, _ in RANKS],
            rx.dropdown_menu.separator(), rx.dropdown_menu.item("Not decided", on_click=S.rank_referee(p.id, ""))))


def referee(p: Referee) -> rx.Component:
    return rx.box(rx.cond(p.heading != "", rx.text(p.heading, size="1", weight="medium", color="var(--gray-11)", padding="14px 0 6px")), row(p), width="100%")


def row(p: Referee) -> rx.Component:
    return rx.hstack(
        rx.center(rx.text(p.initials, size="1", weight="bold", color=C["azure"]), width="34px", height="34px", border_radius="50%",
                  background=soft(C["azure"], "22"), flex_shrink="0", class_name="pa-wide"),
        rx.vstack(
            rx.hstack(rx.text(p.name, size="2", weight="medium", cursor="pointer", _hover={"text_decoration": "underline"}, on_click=S.open_person(p.id)),
                      rx.cond(p.academic, rx.badge("academic", color_scheme="blue", variant="soft", radius="full", size="1")), align="center", spacing="2", wrap="wrap"),
            small(rx.cond(p.org != "", p.org, p.role)),
            rx.cond(p.summary != "", small(p.summary, color="var(--gray-11)", style={"display": "-webkit-box", "WebkitLineClamp": "2", "WebkitBoxOrient": "vertical", "overflow": "hidden"})),
            spacing="0", min_width="0", flex="1 1 210px"),
        rx.cond(p.chosen > 0, small(p.chosen.to_string() + rx.cond(p.chosen == 1, " letter, ", " letters, ") + p.sent.to_string() + " sent", white_space="nowrap")),
        rx.cond((p.could > 0) & ((p.state == "AGREED") | (p.state == "ASKED")), rx.button("Use for the " + p.could.to_string() + " that need one", size="1", variant="soft", color_scheme="orange",
                                                                   on_click=S.use_for_all(p.id), disabled=S.busy)),
        rx.cond(S.r_can_rank, rank(p)),
        asked(p),
        rx.icon_button(rx.icon("x", size=14), size="1", variant="ghost", color_scheme="gray", on_click=S.set_referee(p.id, ""), title="Not a referee", aria_label="Take " + p.name + " off"),
        align="center", column_gap="14px", row_gap="8px", wrap="wrap", width="100%", padding="10px 0", border_top=f"1px solid {C['line']}")


def add_someone() -> rx.Component:
    return rx.form(rx.hstack(
        rx.el.datalist(rx.foreach(S.r_names, lambda n: rx.el.option(value=n)), id="pa-all-people"),
        rx.input(name="name", placeholder="Add someone: from People, or a new name", list="pa-all-people", auto_complete="off", size="2", flex="1 1 220px", min_width="0", aria_label="Add a referee"),
        rx.el.label(rx.checkbox(name="academic", default_checked=True, size="1"), rx.text("a professor or researcher", size="1", color="var(--gray-11)"),
                    style={"display": "flex", "alignItems": "center", "gap": "6px"}),
        rx.icon_button(rx.icon("plus", size=15), type="submit", variant="soft", color_scheme="gray", loading=S.busy, aria_label="Add them"),
        align="center", spacing="3", width="100%", wrap="wrap"), on_submit=S.add_referee, reset_on_submit=True, width="100%", padding_top="10px")


def letter(x: Letter) -> rx.Component:
    """A letter: tap it to say where it is, or to take the person off."""
    return rx.dropdown_menu.root(
        rx.dropdown_menu.trigger(rx.el.button(
            rx.cond(x.state == "SENT", rx.icon("check", size=13, color=C["green"])), rx.text.span(x.name), rx.text.span(x.label, style={"color": x.colour}),
            type="button", aria_label=x.name + ", " + x.label, style={"display": "inline-flex", "alignItems": "center", "gap": "6px", "padding": "5px 11px", "borderRadius": "999px", "cursor": "pointer",
                                  "fontSize": "12.5px", "color": "var(--gray-12)", "background": "var(--gray-a3)", "border": "1px solid " + x.colour})),
        rx.dropdown_menu.content(
            *[rx.dropdown_menu.item({"TO-SEND": "Chosen, not asked for yet", "REQUESTED": "Asked for this letter", "SENT": "Sent"}[k], on_click=S.set_letter(x.id, k)) for k, _, _ in LETTERS],
            rx.dropdown_menu.separator(), rx.dropdown_menu.item("Take off", color="red", on_click=S.set_letter(x.id, "DROPPED"))))


def letters(o: Need) -> rx.Component:
    """Its letters, and the ones who could write another."""
    return rx.flex(
        rx.foreach(o.letters, letter),
        rx.dropdown_menu.root(
            rx.dropdown_menu.trigger(rx.button(rx.icon("plus", size=13), "Referee", size="1", variant="soft", color_scheme="gray", disabled=S.busy, radius="full")),
            rx.dropdown_menu.content(
                rx.cond(o.free.length() > 0, rx.fragment(rx.foreach(o.free, lambda p: rx.dropdown_menu.item(p.name, on_click=S.choose_referee(p.id, o.id)))),
                        rx.dropdown_menu.item("Nobody left: add someone in References", disabled=True)))),
        wrap="wrap", gap="6px", align="center")


def need(o: Need) -> rx.Component:
    return rx.hstack(
        rx.vstack(
            rx.text(rx.cond(o.org != "", o.org_short, o.detail), " ", rx.text.span(o.kind, color=o.kind_colour), size="2", weight="medium", cursor="pointer",
                    _hover={"text_decoration": "underline"}, on_click=S.open_opp(o.id)),
            small(rx.cond((o.org != "") & (o.detail != ""), o.detail, "")), spacing="0", flex="1 1 170px", min_width="0"),
        rx.vstack(small(rx.cond(o.asks != "", "asks for " + o.asks, "")), small(o.date_label, color=rx.cond(o.soon, C["amber"], "var(--gray-10)")), spacing="0", width="150px"),
        rx.text(o.say, size="2", color=o.say_colour, width="150px", weight="medium"),
        rx.box(letters(o), flex="2 1 260px", min_width="0"),
        align="center", column_gap="16px", row_gap="6px", wrap="wrap", width="100%", padding="11px 0", border_top=f"1px solid {C['line']}")


def references() -> rx.Component:
    return rx.cond(S.r_missing, card(rx.text("The database Reference Letters isn't in Notion yet, or the server hasn't seen it: refresh in a minute.", size="2", color=C["amber"]), width="100%"), rx.vstack(
        card(rx.vstack(
            rx.vstack(rx.text("Who can write you a letter", size="3", weight="bold"), small("Who to write to first, and where you are with each of them"), spacing="0"),
            rx.box(rx.foreach(S.referees, referee), width="100%"),
            rx.cond(S.referees.length() == 0, rx.text("Nobody yet. Add the ones you could ask.", size="2", color="var(--gray-10)")),
            add_someone(), spacing="3", width="100%"), width="100%"),
        card(rx.vstack(
            rx.hstack(rx.text("What each application needs", size="3", weight="bold"), rx.spacer(),
                      rx.cond(S.r_to_find > 0, small(S.r_to_find.to_string() + " letters to find", color=C["amber"])), width="100%", align="baseline"),
            rx.box(rx.foreach(S.needs, need), width="100%"), spacing="3", width="100%"), width="100%"),
        spacing="4", width="100%", align="stretch"))


def its_letters() -> rx.Component:
    """In the page of an application."""
    o = S.o_need
    return rx.cond(o.id != "", card(rx.vstack(
        rx.hstack(rx.text("Reference letters", size="3", weight="bold"), rx.spacer(), rx.text(o.say, size="2", color=o.say_colour, weight="medium"), width="100%", align="center"),
        rx.cond(o.asks != "", small("It asks for " + o.asks)), letters(o), spacing="3", width="100%"), width="100%", min_width="0"))
