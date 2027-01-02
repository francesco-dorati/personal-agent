"""Experiences, on the Hobbies page: the latest first, a form to log one, and a window that
brings together what else you have from those days (journal, people, films)."""
import reflex as rx

from ..experiences_data import LIVING, TYPES, VERDICTS
from ..layout import delete_button, card, card_title
from ..state import Experience, ExperiencesState, Moment, PlacesState
from ..theme import C

MOMENT_ICONS = {"trip": "plane", "journal": "notebook-pen", "people": "users", "movies": "clapperboard"}


def type_icon(kind, size: int = 16) -> rx.Component:
    return rx.match(kind, *[(k, rx.icon(i, size=size, color=C["peach"], flex_shrink="0")) for k, i in TYPES.items()],
                    rx.icon("sparkles", size=size, color=C["peach"], flex_shrink="0"))


def verdict(e: Experience) -> rx.Component:
    return rx.cond(e.verdict != "", rx.match(
        e.scheme, *[(c, rx.badge(e.verdict, color_scheme=c, variant="soft", radius="full"))
                    for c in ("grass", "blue")],
        rx.badge(e.verdict, color_scheme="gray", variant="soft", radius="full")))


def tile(e: Experience) -> rx.Component:
    return rx.vstack(
        rx.hstack(type_icon(e.icon), rx.text(e.when, size="1", color="var(--gray-10)"), rx.spacer(), verdict(e),
                  align="center", spacing="2", width="100%"),
        rx.text(e.name, size="3", weight="bold", line_height="1.25"),
        rx.cond(e.place != "", rx.text(e.place, size="1", color="var(--gray-10)")),
        rx.cond(e.highlight != "", rx.text(e.highlight, size="2", color="var(--gray-11)")),
        spacing="1", width="250px", flex_shrink="0", padding="14px", border_radius="10px", background="var(--gray-a2)",
        cursor="pointer", _hover={"background": "var(--gray-a3)"}, on_click=ExperiencesState.open_one(e.id))


def experiences() -> rx.Component:
    s = ExperiencesState
    return card(rx.vstack(
        rx.hstack(card_title("Experiences"), rx.cond(s.size > 0, rx.text(s.size, size="1", color="var(--gray-9)")),
                  rx.spacer(),
                  rx.button(rx.icon("plus", size=14), "Log one", size="1", variant="soft", color_scheme="gray",
                            on_click=s.open_form(False)),
                  align="center", spacing="2", width="100%"),
        rx.cond(s.size > 0,
                rx.hstack(rx.foreach(s.items_, tile), spacing="3", overflow_x="auto", width="100%", align="stretch",
                          padding_bottom="8px", class_name="pa-scroll"),
                rx.text("Trips, concerts, dinners: what you'll want to remember in a year", size="2",
                        color="var(--gray-9)")),
        spacing="3", width="100%"), width="100%", min_width="0", height="100%")


def moment(m: Moment) -> rx.Component:
    line = rx.hstack(
        rx.match(m.kind, *[(k, rx.icon(i, size=14, color="var(--gray-10)", flex_shrink="0"))
                           for k, i in MOMENT_ICONS.items()], rx.icon("dot", size=14)),
        rx.text(m.title, size="2"), rx.text(m.meta, size="1", color="var(--gray-9)"),
        align="center", spacing="2")
    return rx.cond(m.url != "", rx.link(line, href=m.url, is_external=True, color="var(--gray-12)", underline="none",
                                        _hover={"text_decoration": "underline"}), line)


def view_window() -> rx.Component:
    s = ExperiencesState
    e = s.one
    return rx.dialog.root(rx.dialog.content(
        rx.vstack(
            rx.hstack(type_icon(e.icon, 20), rx.dialog.title(e.name, size="6", margin="0"), rx.spacer(), verdict(e),
                      align="center", spacing="3", width="100%"),
            rx.text(e.when + rx.cond(e.place != "", " · " + e.place, "")
                    + rx.cond(e.people != "", " · with " + e.people, ""), size="2", color="var(--gray-11)"),
            rx.cond(e.highlight != "", rx.box(rx.text(e.highlight, size="3"), padding="8px 14px",
                                              border_left=f"2px solid {C['peach']}", width="100%")),
            rx.cond(s.moments.length() > 0, rx.vstack(rx.text(rx.cond(e.type == LIVING, "While you were there", "Those days"), size="2", weight="bold", color="var(--gray-10)"),
                      rx.vstack(rx.foreach(s.moments, moment), spacing="2"),
                      spacing="2", width="100%", padding_top="6px")),
            rx.hstack(rx.cond(e.url != "", rx.link(rx.hstack(rx.icon("external-link", size=13),
                                                             rx.text("Open in Notion", size="2"), spacing="1",
                                                             align="center"),
                                                   href=e.url, is_external=True, color="var(--gray-11)",
                                                   underline="none")),
                      rx.spacer(), delete_button("Experiences", e.id, e.name),
                      rx.button(rx.icon("pencil", size=13), "Edit", size="2", variant="ghost", color_scheme="gray",
                                on_click=s.open_form(True)),
                      rx.dialog.close(rx.button("Close", size="2", variant="soft", color_scheme="gray")),
                      align="center", spacing="4", width="100%", padding_top="8px"),
            spacing="3", width="100%"),
        max_width="560px", background=C["box"]), open=s.view_open, on_open_change=s.set_view_open)


def form_window() -> rx.Component:
    s = ExperiencesState

    def row(label: str, control) -> rx.Component:
        return rx.hstack(rx.text(label, size="2", color="var(--gray-11)", width="76px", flex_shrink="0"),
                         rx.box(control, flex="1", min_width="0"), align="center", width="100%")

    def field(name: str, value, **kw) -> rx.Component:
        return rx.input(value=value, on_change=lambda v: s.set_field(name, v), size="2", width="100%", **kw)
    return rx.dialog.root(rx.dialog.content(
        rx.dialog.title(rx.cond(s.editing != "", "Edit experience", "Log an experience"), size="4"),
        rx.vstack(
            row("What", field("name", s.f_name, placeholder=rx.cond(s.f_type == LIVING, "Erasmus in Barcelona", "Weekend in Berlin"), auto_focus=True)),
            row("From", field("start", s.f_start, type="date")),
            row("To", field("end", s.f_end, type="date")),
            row("Type", rx.hstack(*[rx.button(
                rx.icon(icon, size=13), t, type="button", size="1", color_scheme="gray",
                variant=rx.cond(s.f_type == t, "solid", "soft"), on_click=s.set_field("type", t))
                for t, icon in TYPES.items()], spacing="1", wrap="wrap")),
            row("City", field("city", s.f_city, list="pa-cities", placeholder="One or more, with commas")),
            rx.el.datalist(rx.foreach(s.cities, lambda p: rx.el.option(value=p)), id="pa-cities"),
            row("Country", field("country", s.f_country, list="pa-places", placeholder="One or more, with commas")),
            rx.el.datalist(rx.foreach(PlacesState.all_countries, lambda p: rx.el.option(value=p)), id="pa-places"),
            row("With", field("people", s.f_people, placeholder="Names, separated by commas")),
            row("Verdict", rx.segmented_control.root(*[rx.segmented_control.item(label, value=v)
                                                       for v, (label, _) in reversed(VERDICTS.items())],
                                                     value=s.f_verdict,
                                                     on_change=lambda v: s.set_field("verdict", v), size="1")),
            rx.text_area(value=s.f_highlight, on_change=lambda v: s.set_field("highlight", v), size="2", rows="2",
                         placeholder="What made it good?", width="100%"),
            spacing="3", width="100%", padding_top="8px"),
        rx.hstack(rx.spacer(), rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")),
                  rx.button("Save", on_click=s.save, loading=s.saving), spacing="2", width="100%",
                  padding_top="16px"),
        max_width="560px", background=C["box"]), open=s.form_open, on_open_change=s.set_form_open)
