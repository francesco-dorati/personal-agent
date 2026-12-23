"""Places (/hobbies/places): countries with their cities, by whether you lived there, visited or
want to go. A place's window has your trips there, and a country's organizations and
opportunities. Cities are added and rated here."""
import reflex as rx

from ..layout import card, card_title, frame, sample_badge
from ..places_data import BEEN, LIKED
from ..state import City, Country, ExperiencesState, PlaceGroup, PlaceLink, PlacesState
from ..theme import C, TAB, soft

LINK_ICONS = {"trip": "plane", "organization": "building-2", "opportunity": "briefcase"}


def liked_badge(p) -> rx.Component:
    return rx.cond(p.liked != "", rx.match(
        p.scheme, *[(c, rx.badge(p.liked, color_scheme=c, variant="soft", radius="full"))
                    for c in ("grass", "blue", "red")],
        rx.badge(p.liked, color_scheme="gray", variant="soft", radius="full")))


def city(c: City) -> rx.Component:
    return rx.hstack(
        rx.text(c.name, size="2"), rx.spacer(), liked_badge(c),
        rx.cond(c.liked == "", rx.text("Rate it", size="1", color="var(--gray-9)")),
        align="center", width="100%", padding="6px 10px", border_radius="8px", background="var(--gray-a2)",
        cursor="pointer", _hover={"background": "var(--gray-a4)"}, on_click=PlacesState.open_city(c.id))


def country(c: Country) -> rx.Component:
    return card(rx.vstack(
        rx.hstack(rx.cond(c.flag != "", rx.text(c.flag, size="4")),
                  rx.text(c.name, size="3", weight="bold"), rx.spacer(), liked_badge(c),
                  align="center", spacing="2", width="100%", cursor=rx.cond(c.id != "", "pointer", "default"),
                  on_click=PlacesState.open_country(c.id)),
        rx.cond(c.meta != "", rx.text(c.meta, size="1", color="var(--gray-10)")),
        rx.cond(c.cities.length() > 0, rx.vstack(rx.foreach(c.cities, city), spacing="1", width="100%",
                                                 padding_top="4px")),
        spacing="1", width="100%"), padding="14px 16px", min_width="0")


def group(g: PlaceGroup) -> rx.Component:
    return rx.vstack(
        rx.hstack(rx.text(g.title, size="3", weight="bold"),
                  rx.text(g.countries.length(), size="1", color="var(--gray-9)"), align="center", spacing="2"),
        rx.grid(rx.foreach(g.countries, country), gap="var(--space-3)", width="100%", align_items="start",
                grid_template_columns="repeat(auto-fill, minmax(min(100%, 270px), 1fr))"),
        spacing="3", width="100%")


def link(x: PlaceLink) -> rx.Component:
    return rx.hstack(
        rx.match(x.kind, *[(k, rx.icon(i, size=14, color="var(--gray-10)", flex_shrink="0"))
                           for k, i in LINK_ICONS.items()], rx.box(width="14px", flex_shrink="0")),
        rx.text(x.title, size="2", color=rx.cond(x.kind == "more", "var(--gray-9)", "var(--gray-12)")),
        rx.text(x.meta, size="1", color="var(--gray-9)", white_space="nowrap"), align="center", spacing="2")


def view_window() -> rx.Component:
    s = PlacesState
    return rx.dialog.root(rx.dialog.content(
        rx.vstack(
            rx.hstack(rx.cond(s.v_flag != "", rx.text(s.v_flag, size="6")),
                      rx.dialog.title(s.v_name, size="6", margin="0"), rx.spacer(), liked_badge(s.v),
                      align="center", spacing="3", width="100%"),
            rx.cond(s.v_sub != "", rx.text(s.v_sub, size="2", color="var(--gray-11)")),
            rx.cond(s.v_notes != "", rx.box(rx.text(s.v_notes, size="3"), padding="8px 14px",
                                            border_left=f"2px solid {C['peach']}", width="100%")),
            rx.cond(s.links.length() > 0, rx.vstack(rx.foreach(s.links, link), spacing="2", padding_top="4px"),
                    rx.text("No trips linked yet", size="2", color="var(--gray-9)")),
            rx.hstack(rx.cond(s.v.url != "", rx.link(
                rx.hstack(rx.icon("external-link", size=13), rx.text("Open in Notion", size="2"), spacing="1",
                          align="center"), href=s.v.url, is_external=True, color="var(--gray-11)", underline="none")),
                      rx.spacer(),
                      rx.button(rx.icon("pencil", size=13), "Edit", size="2", variant="ghost", color_scheme="gray",
                                on_click=s.edit),
                      rx.dialog.close(rx.button("Close", size="2", variant="soft", color_scheme="gray")),
                      align="center", spacing="4", width="100%", padding_top="8px"),
            spacing="3", width="100%"),
        max_width="560px", background=C["box"]), open=s.view_open, on_open_change=s.set_view_open)


def form_window() -> rx.Component:
    s = PlacesState

    def row(label, control) -> rx.Component:
        return rx.hstack(rx.text(label, size="2", color="var(--gray-11)", width="76px", flex_shrink="0"),
                         rx.box(control, flex="1", min_width="0"), align="center", width="100%")

    def choice(name: str, value, options: dict) -> rx.Component:
        return rx.segmented_control.root(*[rx.segmented_control.item(label, value=v) for v, label in options.items()],
                                         value=value, on_change=lambda v: s.set_field(name, v), size="1")
    liked = {k: label for k, (label, _) in reversed(LIKED.items())}
    return rx.dialog.root(rx.dialog.content(
        rx.dialog.title(rx.cond(s.editing != "", s.v_name, "Add a city"), size="4"),
        rx.vstack(
            rx.cond(~s.f_is_country, rx.vstack(
                row("City", rx.input(value=s.f_name, on_change=lambda v: s.set_field("name", v), width="100%",
                                     placeholder="Barcelona")),
                row("Country", rx.input(value=s.f_country, on_change=lambda v: s.set_field("country", v),
                                        width="100%", list="pa-countries")),
                spacing="3", width="100%")),
            rx.el.datalist(rx.foreach(s.countries, lambda p: rx.el.option(value=p)), id="pa-countries"),
            row("Been there", choice("been", s.f_been, dict(reversed(BEEN.items())))),
            row(rx.cond(s.f_is_country, "Appeal", "Liked it"), choice("liked", s.f_liked, liked)),
            rx.cond(~s.f_is_country, rx.text_area(
                value=s.f_notes, on_change=lambda v: s.set_field("notes", v), size="2", rows="2", width="100%",
                placeholder="Why? The vibe, the food, the people…")),
            spacing="3", width="100%", padding_top="8px"),
        rx.hstack(rx.spacer(), rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")),
                  rx.button("Save", on_click=s.save, loading=s.saving), spacing="2", width="100%", padding_top="16px"),
        max_width="520px", background=C["box"]), open=s.form_open, on_open_change=s.set_form_open)


def places() -> rx.Component:
    s = PlacesState
    tab = TAB["hobbies"]
    return frame(
        "hobbies",
        rx.vstack(
            rx.link(rx.hstack(rx.icon("arrow-left", size=14), rx.text("Hobbies", size="2"), spacing="1",
                              align="center"), href="/hobbies", id="pa-back", color="var(--gray-11)",
                    underline="none", _hover={"color": "var(--gray-12)"}),
            rx.hstack(
                rx.center(rx.icon("map-pin", size=20, color=tab.color), width="40px", height="40px", flex_shrink="0",
                          border_radius="var(--radius-3)", background=soft(tab.color, "1f")),
                rx.vstack(rx.heading("Places", size="7", weight="bold"),
                          rx.text(s.summary, size="2", color="var(--gray-11)"), spacing="1"),
                rx.spacer(class_name="pa-break"), rx.cond(s.sample, sample_badge()),
                rx.button(rx.icon("plus", size=14), "Add a city", size="2", variant="soft", color_scheme="gray",
                          on_click=s.add),
                align="center", spacing="3", width="100%", class_name="pa-head"),
            spacing="3", width="100%"),
        rx.cond(s.missing, rx.text("Couldn't find Cities or Countries in Notion: refresh the app and the server's map",
                                   size="2", color=C["amber"])),
        view_window(), form_window(),
        rx.foreach(s.groups, group))
