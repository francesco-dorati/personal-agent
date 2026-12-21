"""Hobbies: what you're into (Hobbies), what you read (Books) and watch (Movies).
A hobby linked to a habit shows how long since you last did it; click it to open the
habit on the Habits page."""
import reflex as rx

from ..layout import card, card_title, frame, page_header, sample_badge
from ..state import BookCard, BooksState, Hobby, HobbiesState, HobbyGroup, MovieCard
from ..theme import C
from .habits import TICK, habit_icon


def badge(text, scheme) -> rx.Component:
    return rx.match(scheme, *[(s, rx.badge(text, color_scheme=s, variant="soft", radius="full"))
                              for s in ("grass", "blue", "red", "amber")],
                    rx.badge(text, color_scheme="gray", variant="soft", radius="full"))


def hobby_card(h: Hobby) -> rx.Component:
    habit = rx.cond(h.habit_name != "", rx.link(
        rx.hstack(rx.icon("sprout", size=13, color="var(--gray-10)"),
                  rx.text(h.habit_name, size="1", color="var(--gray-11)"),
                  rx.text("· " + h.habit_text, size="1",
                          color=rx.match(h.habit_scheme, ("red", C["red"]), ("amber", C["amber"]), "var(--gray-9)")),
                  align="center", spacing="1"),
        href="/habits/" + h.habit_slug, underline="none", _hover={"text_decoration": "underline"}))
    return card(rx.vstack(
        rx.hstack(
            rx.center(habit_icon(h, 20), width="38px", height="38px", border_radius="var(--radius-3)",
                      background=h.colour + "1f", flex_shrink="0"),
            rx.vstack(rx.link(h.name, href=h.url, is_external=True, size="3", weight="bold", color="var(--gray-12)",
                              underline="none", _hover={"text_decoration": "underline"}),
                      rx.text(h.category, size="1", color="var(--gray-10)"), spacing="0"),
            rx.spacer(), badge(h.status_label, h.scheme),
            align="center", spacing="3", width="100%"),
        rx.cond(h.extra != "", rx.text(h.extra, size="2", color="var(--gray-11)")),
        habit,
        rx.cond(h.goal != "", rx.hstack(rx.icon("target", size=13, color="var(--gray-10)"),
                                        rx.text(h.goal, size="1", color="var(--gray-11)"), align="center",
                                        spacing="1")),
        spacing="2", width="100%"),
        border_top="3px solid", border_top_color=h.colour, padding="14px 16px", height="100%")


def hobby_group(g: HobbyGroup) -> rx.Component:
    return rx.vstack(
        rx.text(g.title, size="2", weight="bold", color="var(--gray-10)"),
        rx.grid(rx.foreach(g.hobbies, hobby_card), columns=rx.breakpoints(initial="1", sm="2", lg="3"),
                spacing="4", width="100%"),
        spacing="2", width="100%")


def strip_cover(b: BookCard) -> rx.Component:
    return rx.box(
        rx.cond(b.cover != "",
                rx.image(src=b.cover, width="100%", aspect_ratio="2 / 3", object_fit="cover", border_radius="6px",
                         loading="lazy", display="block"),
                rx.center(rx.text(b.title, size="1", text_align="center", color="var(--gray-11)"), width="100%",
                          aspect_ratio="2 / 3", border_radius="6px", background="var(--gray-a3)", padding="6px",
                          overflow="hidden")),
        rx.cond(b.status == "Reading", rx.box(rx.box(width=b.pct.to_string() + "%", height="100%",
                                                     background=C["azure"], border_radius="2px"),
                                              height="3px", width="100%", background="var(--gray-a4)",
                                              border_radius="2px", margin_top="5px")),
        title=b.title, width="100%", cursor="pointer",
        _hover={"transform": "translateY(-2px)", "filter": "brightness(1.08)"},
        transition="transform 120ms, filter 120ms",
        on_click=rx.redirect("/hobbies/books?book=" + b.id).stop_propagation)


def reading() -> rx.Component:
    """Your books as covers (the ones you're reading first, with how far you are). Click
    anywhere for the Books page (a cover opens that book)."""
    s = BooksState
    return card(rx.vstack(
        rx.hstack(
            rx.vstack(card_title("Books"),
                      rx.text(s.count.to_string() + " books · " + s.reading.length().to_string() + " reading now · "
                              + s.this_year.to_string() + " finished this year", size="1", color="var(--gray-10)"),
                      spacing="1"),
            rx.spacer(), rx.icon("chevron-right", size=18, color="var(--gray-10)"),
            align="center", spacing="3", width="100%"),
        rx.grid(rx.foreach(s.strip, strip_cover),
                grid_template_columns="repeat(auto-fill, minmax(84px, 1fr))", gap="12px", width="100%",
                max_height="290px", overflow="hidden"),
        spacing="3", width="100%"),
        width="100%", cursor="pointer", on_click=rx.redirect("/hobbies/books"),
        _hover={"border_color": C["azure"]}, transition="border-color 120ms")


def strip_poster(f: MovieCard) -> rx.Component:
    return rx.box(
        rx.cond(f.poster != "",
                rx.image(src=f.poster, width="100%", aspect_ratio="2 / 3", object_fit="cover", border_radius="8px",
                         loading="lazy", display="block"),
                rx.center(rx.text(f.title, size="1", text_align="center"), width="100%", aspect_ratio="2 / 3",
                          border_radius="8px", background="var(--gray-a3)")),
        title=f.title, width="100%", cursor="pointer",
        _hover={"transform": "translateY(-2px)", "filter": "brightness(1.08)"},
        transition="transform 120ms, filter 120ms",
        on_click=rx.redirect("/hobbies/movies?film=" + f.id).stop_propagation)


def movies() -> rx.Component:
    """Your latest films as posters. Click anywhere for the Movies page (a poster opens that film)."""
    s = HobbiesState
    return card(rx.vstack(
        rx.hstack(
            rx.vstack(card_title("Movies"),
                      rx.text(s.film_count.to_string() + " films · " + s.film_avg + "★ on average · "
                              + s.film_month.to_string() + " this month", size="1", color="var(--gray-10)"),
                      spacing="1"),
            rx.spacer(),
            rx.icon("chevron-right", size=18, color="var(--gray-10)"),
            align="center", spacing="3", width="100%"),
        rx.grid(rx.foreach(s.posters, strip_poster),
                grid_template_columns="repeat(auto-fill, minmax(92px, 1fr))", gap="12px", width="100%",
                max_height="300px", overflow="hidden"),
        spacing="3", width="100%"),
        width="100%", cursor="pointer", on_click=rx.redirect("/hobbies/movies"),
        _hover={"border_color": C["rose"]}, transition="border-color 120ms")


def hobbies() -> rx.Component:
    return frame(
        "hobbies",
        page_header("hobbies", HobbiesState.subtitle, rx.cond(HobbiesState.sample, sample_badge())),
        rx.foreach(HobbiesState.groups, hobby_group),
        reading(),
        movies(),
    )
