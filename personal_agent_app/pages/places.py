"""Places (/hobbies/places): your countries with their cities. A place's window changes it in
place: one tap for whether you've been, liked it and would live there, notes saved when you
leave them, cities added right there. `places_card` is the way in, on the Hobbies page: the
flags of where you've lived and been."""
import reflex as rx

from ..layout import card, card_title, frame, sample_badge
from ..places_data import BEEN, LIKED, LIVE
from ..state import City, Country, ExperiencesState, PlaceGroup, PlacesState, PlaceTrip
from ..theme import C, TAB, soft
from . import experiences as trips_page

SCALE = {"STRONG": C["green"], "MODERATE": C["azure"], "NEUTRAL": C["muted"], "AVOID": C["red"]}
BEEN_COLOURS = {"LIVED": C["green"], "VISITED": C["azure"], "NEVER": C["muted"]}
RATINGS = [("been", "Been there", "map-pin", BEEN, BEEN_COLOURS), ("liked", "Liked it", "heart", LIKED, SCALE),
           ("live", "Would live there", "house", LIVE, SCALE)]


def flag(p, size: str) -> rx.Component:
    return rx.cond(p.flag != "", rx.text(p.flag, font_size=size, line_height="1", flex_shrink="0"),
                   rx.center(rx.icon("map-pin", size=16, color="var(--gray-9)"), width=size, height=size,
                             flex_shrink="0"))


def mark(value, icon: str, words: dict, what: str) -> rx.Component:
    """A heart or a house in the colour of its answer; faint when there's none yet."""
    return rx.match(value, *[(k, rx.icon(icon, size=14, color=SCALE[k], fill=soft(SCALE[k], "40"), flex_shrink="0",
                                         title=f"{what}: {words[k]}")) for k in SCALE],
                    rx.icon(icon, size=14, color="var(--gray-8)", flex_shrink="0", title=f"{what}: not said yet"))


def marks(p) -> rx.Component:
    return rx.hstack(mark(p.liked, "heart", LIKED, "Liked it"), mark(p.live, "house", LIVE, "Would live there"),
                     spacing="2", align="center", flex_shrink="0")


# ── the page ──────────────────────────────────────────────────────────────

def city(c: City) -> rx.Component:
    return rx.hstack(
        rx.text(c.name, size="2", truncate=True), rx.cond(c.been == "LIVED", rx.text("lived", size="1", color="var(--gray-9)")),
        rx.spacer(), marks(c), align="center", spacing="2", width="100%", padding="7px 10px", border_radius="8px",
        cursor="pointer", _hover={"background": "var(--gray-a3)"}, on_click=PlacesState.open_place(c.id))


def country(c: Country) -> rx.Component:
    return card(rx.vstack(
        rx.hstack(flag(c, "34px"),
                  rx.vstack(rx.text(c.name, size="4", weight="bold", line_height="1.2"),
                            rx.cond(c.trips > 0, rx.text(c.trips.to_string() + rx.cond(c.trips == 1, " trip", " trips"),
                                                         size="1", color="var(--gray-10)")), spacing="0"),
                  rx.spacer(), marks(c), align="center", spacing="3", width="100%", padding="10px",
                  border_radius="10px", cursor="pointer", _hover={"background": "var(--gray-a3)"},
                  on_click=PlacesState.open_place(c.id)),
        rx.cond(c.cities.length() > 0, rx.vstack(rx.foreach(c.cities, city), spacing="0", width="100%",
                                                 padding_top="4px", border_top=f"1px solid {C['line']}")),
        spacing="1", width="100%"), padding="8px", min_width="0")


def pill(c: Country) -> rx.Component:
    return rx.hstack(flag(c, "20px"), rx.text(c.name, size="2"), align="center", spacing="2", padding="8px 14px",
                     border_radius="999px", background=C["box"], border=f"1px solid {C['line']}", cursor="pointer",
                     _hover={"background": "var(--gray-a3)"}, on_click=PlacesState.open_place(c.id))


def group(g: PlaceGroup) -> rx.Component:
    return rx.vstack(
        rx.hstack(rx.text(g.title, size="3", weight="bold"),
                  rx.text(g.countries.length(), size="1", color="var(--gray-9)"), align="center", spacing="2"),
        rx.cond((g.key == "LIVED") | (g.key == "VISITED"),
                rx.grid(rx.foreach(g.countries, country), gap="var(--space-3)", width="100%", align_items="start",
                        grid_template_columns="repeat(auto-fill, minmax(min(100%, 290px), 1fr))"),
                rx.hstack(rx.foreach(g.countries, pill), spacing="2", wrap="wrap")),
        spacing="3", width="100%")


def legend() -> rx.Component:
    def one(icon: str, text: str) -> rx.Component:
        return rx.hstack(rx.icon(icon, size=13, color="var(--gray-10)"), rx.text(text, size="1", color="var(--gray-10)"),
                         spacing="1", align="center")
    return rx.hstack(one("heart", "liked it"), one("house", "would live there"),
                     *[rx.hstack(rx.box(width="8px", height="8px", border_radius="50%", background=SCALE[k]),
                                 rx.text(t, size="1", color="var(--gray-10)"), spacing="1", align="center")
                       for k, t in (("STRONG", "yes"), ("MODERATE", "mostly"), ("NEUTRAL", "neutral"), ("AVOID", "no"))],
                     column_gap="14px", row_gap="4px", wrap="wrap", align="center")


# ── a place's window ──────────────────────────────────────────────────────

def choices(value, words: dict, colours: dict, on_pick) -> rx.Component:
    """The answers side by side; the chosen one in its colour, tapped again to clear it."""
    def one(k: str) -> rx.Component:
        on = value == k
        return rx.el.button(words[k], type="button", on_click=on_pick(k), aria_pressed=on, style={
            "flex": "1 1 0", "minWidth": "0", "padding": "8px 4px", "borderRadius": "8px", "cursor": "pointer",
            "fontSize": "13px", "whiteSpace": "nowrap", "fontWeight": rx.cond(on, "600", "400"),
            "color": rx.cond(on, colours[k], "var(--gray-11)"),
            "background": rx.cond(on, soft(colours[k], "26"), "var(--gray-a2)"),
            "border": rx.cond(on, f"1px solid {soft(colours[k], '80')}", "1px solid transparent")})
    return rx.hstack(*[one(k) for k in words], spacing="1", width="100%")


def ratings(values: dict, on_pick) -> rx.Component:
    return rx.vstack(*[rx.vstack(
        rx.hstack(rx.icon(icon, size=13, color="var(--gray-10)"), rx.text(label, size="1", color="var(--gray-11)"),
                  spacing="1", align="center"),
        choices(values[name], words, colours, lambda k, n=name: on_pick(n, k)), spacing="1", width="100%")
        for name, label, icon, words, colours in RATINGS], spacing="3", width="100%")


def section(title: str, *body, right=None) -> rx.Component:
    return rx.vstack(rx.hstack(rx.text(title, size="2", weight="bold"), rx.spacer(), right or rx.fragment(),
                               align="center", width="100%"), *body, spacing="2", width="100%")


def trip(t: PlaceTrip) -> rx.Component:
    return rx.vstack(
        rx.hstack(rx.cond(t.living, rx.icon("house", size=13, color=C["peach"], flex_shrink="0"),
                          rx.icon("plane", size=13, color=C["peach"], flex_shrink="0")),
                  rx.text(t.title, size="2", weight="medium"), rx.spacer(),
                  rx.text(t.when, size="1", color="var(--gray-10)", white_space="nowrap"), width="100%", align="center"),
        rx.cond(t.text != "", rx.text(t.text, size="1", color="var(--gray-10)", style={
            "display": "-webkit-box", "WebkitLineClamp": "2", "WebkitBoxOrient": "vertical", "overflow": "hidden"})),
        spacing="1", width="100%", padding="10px 12px", border_radius="10px", background="var(--gray-a2)",
        cursor="pointer", _hover={"background": "var(--gray-a3)"}, on_click=ExperiencesState.open_from_place(t.id))


def city_chip(c: City) -> rx.Component:
    return rx.hstack(rx.text(c.name, size="2"), marks(c), align="center", spacing="2", padding="6px 12px",
                     border_radius="999px", background="var(--gray-a3)", cursor="pointer",
                     _hover={"background": "var(--gray-a4)"}, on_click=PlacesState.open_place(c.id))


def work() -> rx.Component:
    """Companies and applications: a line that opens, not the first thing you see."""
    s = PlacesState
    return rx.vstack(
        rx.hstack(rx.icon("briefcase", size=14, color="var(--gray-10)"), rx.text("Work", size="2", weight="bold"),
                  rx.text(s.orgs.length().to_string() + " organizations · " + s.opps.length().to_string()
                          + " opportunities", size="1", color="var(--gray-10)"), rx.spacer(),
                  rx.cond(s.work_open, rx.icon("chevron-up", size=16), rx.icon("chevron-down", size=16)),
                  align="center", spacing="2", width="100%", cursor="pointer", on_click=s.toggle_work),
        rx.cond(s.work_open, rx.vstack(
            rx.hstack(rx.foreach(s.orgs, lambda o: rx.badge(o, color_scheme="gray", variant="soft", size="2")),
                      spacing="2", wrap="wrap"),
            rx.vstack(rx.foreach(s.opps, lambda o: rx.text(o, size="1", color="var(--gray-11)")), spacing="1"),
            spacing="3", width="100%", max_height="220px", overflow_y="auto")),
        spacing="3", width="100%", padding="10px 12px", border_radius="10px", border=f"1px solid {C['line']}")


def head() -> rx.Component:
    s = PlacesState
    title = rx.hstack(
        flag(s.v, "44px"),
        rx.vstack(rx.dialog.title(s.v.name, size="7", margin="0"),
                  rx.cond((~s.v_is_country) & (s.v_country != ""),
                          rx.text(s.v_country, size="2", color="var(--gray-11)", cursor="pointer",
                                  _hover={"text_decoration": "underline"}, on_click=s.open_country_of_city)),
                  spacing="0", min_width="0"),
        rx.spacer(),
        rx.icon_button(rx.icon("pencil", size=15), variant="ghost", color_scheme="gray", on_click=s.start_rename,
                       title="Rename", aria_label="Rename"),
        rx.cond(s.v.url != "", rx.link(rx.icon("external-link", size=15), href=s.v.url, is_external=True,
                                       color="var(--gray-11)", title="Open in Notion", display="flex")),
        rx.icon_button(rx.icon("trash-2", size=15), variant="ghost", color_scheme="gray",
                       on_click=s.set_remove_open(True), title="Remove", aria_label="Remove"),
        rx.dialog.close(rx.icon_button(rx.icon("x", size=17), variant="ghost", color_scheme="gray",
                                       aria_label="Close")),
        align="center", spacing="4", width="100%")
    rename = rx.vstack(
        rx.dialog.title("Rename", size="4", margin="0"),
        rx.input(value=s.r_name, on_change=lambda v: s.set_text("r_name", v), width="100%", size="3"),
        rx.cond(~s.v_is_country, rx.input(value=s.r_country, on_change=lambda v: s.set_text("r_country", v),
                                          width="100%", placeholder="Country", list="pa-world")),
        rx.hstack(rx.spacer(), rx.button("Cancel", variant="soft", color_scheme="gray", on_click=s.stop_rename),
                  rx.button("Save name", on_click=s.save_name, loading=s.busy), width="100%"),
        spacing="2", width="100%")
    return rx.cond(s.renaming, rename, title)


def view_window() -> rx.Component:
    s = PlacesState
    return rx.dialog.root(rx.dialog.content(
        rx.vstack(
            head(),
            ratings({"been": s.v.been, "liked": s.v.liked, "live": s.v.live}, lambda n, k: s.rate(n, k)),
            rx.cond(~s.v_is_country, rx.text_area(
                default_value=s.v_notes, key=s.v.id + s.v_notes, on_blur=lambda v: s.rate("notes", v), size="2",
                rows="3", width="100%", placeholder="Why? The vibe, the food, the people…")),
            rx.cond(s.v_is_country, section(
                "Cities",
                rx.hstack(rx.foreach(s.v.cities, city_chip), spacing="2", wrap="wrap"),
                rx.form(rx.hstack(
                    rx.input(value=s.new_city, on_change=lambda v: s.set_text("new_city", v), size="2", flex="1",
                             placeholder="Add a city you visited"),
                    rx.button(rx.icon("plus", size=14), "Add", type="submit", variant="soft", color_scheme="gray",
                              loading=s.busy), width="100%", spacing="2"), on_submit=lambda _: s.add_here(),
                    width="100%"))),
            section("Your time there",
                    rx.cond(s.v_trips.length() > 0, rx.vstack(rx.foreach(s.v_trips, trip), spacing="2", width="100%"),
                            rx.text("Nothing logged yet: a trip, an Erasmus, an internship", size="2", color="var(--gray-9)")),
                    right=rx.button(rx.icon("plus", size=13), "Log it", size="1", variant="ghost",
                                    color_scheme="gray", on_click=ExperiencesState.log_here)),
            rx.cond((s.orgs.length() > 0) | (s.opps.length() > 0), work()),
            spacing="5", width="100%"),
        max_width="540px", background=C["box"], on_open_auto_focus=rx.prevent_default),
        open=s.view_open, on_open_change=s.set_view_open)


def remove_dialog() -> rx.Component:
    s = PlacesState
    return rx.alert_dialog.root(rx.alert_dialog.content(
        rx.alert_dialog.title("Remove " + s.v.name + "?", size="4"),
        rx.alert_dialog.description(
            "It goes to Notion's trash, where you can restore it for 30 days. ",
            rx.cond(s.v_is_country, "Its cities, trips, organizations and opportunities stay, without a country.",
                    "Its trips stay."), size="2", color="var(--gray-11)"),
        rx.hstack(rx.alert_dialog.cancel(rx.button("Cancel", variant="soft", color_scheme="gray")),
                  rx.alert_dialog.action(rx.button("Remove", color_scheme="red", on_click=s.remove)),
                  justify="end", spacing="3", padding_top="16px", width="100%"),
        max_width="420px", background=C["box"]), open=s.remove_open, on_open_change=s.set_remove_open)


def form_window() -> rx.Component:
    s = PlacesState
    return rx.dialog.root(rx.dialog.content(
        rx.hstack(rx.dialog.title("Add a place", size="5", margin="0"), rx.spacer(),
                  rx.segmented_control.root(rx.segmented_control.item("City", value="city"),
                                            rx.segmented_control.item("Country", value="country"),
                                            value=rx.cond(s.f_is_country, "country", "city"), on_change=s.set_kind,
                                            size="1"), align="center", width="100%"),
        rx.vstack(
            rx.cond(s.f_is_country,
                    rx.input(value=s.f_name, on_change=lambda v: s.set_text("f_name", v), width="100%", size="3",
                             placeholder="Country", list="pa-world"),
                    rx.hstack(rx.input(value=s.f_name, on_change=lambda v: s.set_text("f_name", v), flex="1", size="3",
                                       placeholder="City", min_width="0"),
                              rx.input(value=s.f_country, on_change=lambda v: s.set_text("f_country", v), flex="1",
                                       size="3", placeholder="Country", list="pa-world", min_width="0"),
                              width="100%", spacing="2")),
            ratings({"been": s.f_been, "liked": s.f_liked, "live": s.f_live}, lambda n, k: s.pick(n, k)),
            rx.cond(~s.f_is_country, rx.text_area(
                value=s.f_notes, on_change=lambda v: s.set_text("f_notes", v), size="2", rows="2", width="100%",
                placeholder="Why? The vibe, the food, the people…")),
            spacing="4", width="100%", padding_top="14px"),
        rx.hstack(rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")), rx.spacer(),
                  rx.button("Save and add another", variant="soft", on_click=s.save_new(True), loading=s.busy),
                  rx.button("Save", on_click=s.save_new(False), loading=s.busy), spacing="2", width="100%",
                  padding_top="16px"),
        max_width="520px", background=C["box"]), open=s.form_open, on_open_change=s.set_form_open)


def places() -> rx.Component:
    s = PlacesState
    tab = TAB["hobbies"]
    return frame(
        "hobbies",
        rx.vstack(
            rx.link(rx.hstack(rx.icon("arrow-left", size=14), rx.text("Activities", size="2"), spacing="1",
                              align="center"), href="/hobbies", id="pa-back", color="var(--gray-11)",
                    underline="none", _hover={"color": "var(--gray-12)"}),
            rx.hstack(
                rx.center(rx.icon("map-pin", size=20, color=tab.color), width="40px", height="40px", flex_shrink="0",
                          border_radius="var(--radius-3)", background=soft(tab.color, "1f")),
                rx.vstack(rx.heading("Places", size="7", weight="bold"),
                          rx.text(s.summary, size="2", color="var(--gray-11)"), spacing="1"),
                rx.spacer(class_name="pa-break"), rx.cond(s.sample, sample_badge()),
                rx.button(rx.icon("plus", size=14), "Add a place", size="2", variant="soft", color_scheme="gray",
                          on_click=s.open_form),
                align="center", spacing="3", width="100%", class_name="pa-head"),
            legend(), spacing="3", width="100%"),
        rx.cond(s.missing, rx.text("Couldn't find Cities or Countries in Notion: refresh the app and the server's map",
                                   size="2", color=C["amber"])),
        rx.el.datalist(rx.foreach(s.all_countries, lambda p: rx.el.option(value=p)), id="pa-world"),
        view_window(), form_window(), remove_dialog(), trips_page.view_window(), trips_page.form_window(),
        rx.foreach(s.groups, group))


# ── the card on the Hobbies page ──────────────────────────────────────────

def places_card() -> rx.Component:
    s = PlacesState

    def flags(title: str, found, size: str) -> rx.Component:
        return rx.cond(found.length() > 0, rx.vstack(
            rx.text(title, size="1", color="var(--gray-10)"),
            rx.hstack(rx.foreach(found, lambda c: rx.box(flag(c, size), title=c.name)), spacing="2", wrap="wrap"),
            spacing="2"))
    return rx.link(card(rx.vstack(
        rx.hstack(card_title("Places"), rx.spacer(), rx.icon("chevron-right", size=16, color="var(--gray-9)"),
                  align="center", width="100%"),
        flags("Lived", s.lived, "34px"), flags("Visited", s.visited, "24px"),
        rx.spacer(),
        rx.cond(s.now != "", rx.hstack(rx.icon("map-pin", size=13, color=C["peach"]), rx.text("Now in " + s.now, size="2"),
                                       spacing="1", align="center")),
        rx.text(s.summary, size="1", color="var(--gray-9)"),
        spacing="3", width="100%", height="100%"), height="100%", min_height="200px",
        _hover={"border_color": "var(--gray-8)"}), href="/hobbies/places", underline="none", color="var(--gray-12)",
        display="block", height="100%")
