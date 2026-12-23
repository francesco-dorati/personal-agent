"""Hobbies: Movies and Books side by side, one line of posters and covers each; then the
hobbies you're active in, with the last 12 weeks of the habit each is linked to (click it for
the habit's page); then the ones to try and the paused ones, as short lists."""
import reflex as rx

from ..layout import card, card_title, frame, page_header, sample_badge
from ..state import BookCard, BooksState, Hobby, HobbiesState, HobbyGroup, MovieCard
from ..theme import C
from .experiences import experiences, form_window, view_window
from .habits import habit_icon
from .places import places_card


def goal(h: Hobby) -> rx.Component:
    return rx.cond(h.goal != "", rx.hstack(rx.icon("target", size=13, color="var(--gray-9)", flex_shrink="0"),
                                           rx.text(h.goal, size="1", color="var(--gray-10)"), align="center",
                                           spacing="1"))


def name(h: Hobby, size: str) -> rx.Component:
    return rx.link(h.name, href=h.url, is_external=True, size=size, weight="bold", color="var(--gray-12)",
                   underline="none", _hover={"text_decoration": "underline"})


def hobby_card(h: Hobby) -> rx.Component:
    """One you're active in: how long since the last time, and its last 12 weeks (from its habit)."""
    habit = rx.cond(
        h.habit_name != "",
        rx.link(rx.vstack(
            rx.vstack(
                rx.grid(rx.foreach(h.weeks, lambda w: rx.tooltip(
                    rx.box(height="18px", border_radius="4px", background=w.colour,
                           _hover={"outline": "1px solid var(--gray-9)"}), content=w.tip, delay_duration=60)),
                        grid_template_columns="repeat(12, 1fr)", gap="4px", width="100%"),
                rx.hstack(rx.text(h.weeks_from, size="1", color="var(--gray-8)"), rx.spacer(),
                          rx.text("this week", size="1", color="var(--gray-8)"), width="100%"),
                spacing="1", width="100%"),
            rx.hstack(rx.icon("sprout", size=13, color="var(--gray-9)", flex_shrink="0"),
                      rx.text(h.habit_name, size="1", color="var(--gray-11)", white_space="nowrap",
                              overflow="hidden", text_overflow="ellipsis"),
                      rx.text(h.habit_text, size="1", weight="medium", white_space="nowrap",
                              color=rx.match(h.habit_scheme, ("red", C["red"]), ("amber", C["amber"]),
                                             "var(--gray-11)")),
                      rx.spacer(), rx.text(h.lately, size="1", color="var(--gray-9)", white_space="nowrap"),
                      width="100%", align="center", spacing="2"),
            spacing="2", width="100%"),
            href="/habits/" + h.habit_slug, underline="none", width="100%"),
        rx.text("Link a habit to it in Notion to see how often you do it", size="1", color="var(--gray-9)"))
    return card(rx.vstack(
        rx.hstack(
            rx.center(habit_icon(h, 20), width="38px", height="38px", border_radius="var(--radius-3)",
                      background=h.colour + "1f", flex_shrink="0"),
            rx.vstack(name(h, "3"), rx.text(rx.cond(h.extra != "", h.extra, h.category), size="1",
                                            color="var(--gray-10)"), spacing="0"),
            align="center", spacing="3", width="100%"),
        habit, goal(h),
        spacing="4", width="100%"), padding="16px 18px", height="100%")


def hobby_line(h: Hobby) -> rx.Component:
    """One you want to try, or paused: a line."""
    return rx.hstack(
        rx.center(habit_icon(h, 16), width="30px", height="30px", border_radius="var(--radius-2)",
                  background=h.colour + "1f", flex_shrink="0"),
        name(h, "2"), rx.spacer(), goal(h),
        rx.text(h.category, size="1", color="var(--gray-9)", class_name=rx.cond(h.goal != "", "pa-wide", "")),
        align="center", spacing="3", width="100%", padding="6px 0")


def active(g: HobbyGroup) -> rx.Component:
    return rx.cond(g.active, rx.vstack(
        rx.text("Hobbies", size="3", weight="bold"),
        rx.grid(rx.foreach(g.hobbies, hobby_card), gap="var(--space-4)", width="100%",
                grid_template_columns="repeat(auto-fit, minmax(min(100%, 250px), 1fr))"),
        spacing="3", width="100%"))


def rest(g: HobbyGroup) -> rx.Component:
    return rx.cond(~g.active, card(rx.vstack(
        rx.hstack(card_title(g.title), rx.text(g.hobbies.length(), size="1", color="var(--gray-9)"), align="center",
                  width="100%"),
        rx.vstack(rx.foreach(g.hobbies, hobby_line), spacing="0", width="100%"),
        spacing="2", width="100%"), height="100%"))


TILE = "96px"           # a poster or a cover in the first row


def strip(items, tile) -> rx.Component:
    """One line, however many there are: it scrolls sideways."""
    return rx.hstack(rx.foreach(items, tile), spacing="3", overflow_x="auto", width="100%", align="start",
                     padding_top="3px", padding_bottom="8px", class_name="pa-scroll")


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
        title=b.title, width=TILE, flex_shrink="0", cursor="pointer",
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
        strip(s.strip, strip_cover),
        spacing="3", width="100%"),
        width="100%", min_width="0", cursor="pointer", on_click=rx.redirect("/hobbies/books"),
        _hover={"border_color": C["azure"]}, transition="border-color 120ms")


def strip_poster(f: MovieCard) -> rx.Component:
    return rx.box(
        rx.cond(f.poster != "",
                rx.image(src=f.poster, width="100%", aspect_ratio="2 / 3", object_fit="cover", border_radius="8px",
                         loading="lazy", display="block"),
                rx.center(rx.text(f.title, size="1", text_align="center"), width="100%", aspect_ratio="2 / 3",
                          border_radius="8px", background="var(--gray-a3)")),
        title=f.title, width=TILE, flex_shrink="0", cursor="pointer",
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
        strip(s.posters, strip_poster),
        spacing="3", width="100%"),
        width="100%", min_width="0", cursor="pointer", on_click=rx.redirect("/hobbies/movies"),
        _hover={"border_color": C["rose"]}, transition="border-color 120ms")


def hobbies() -> rx.Component:
    return frame(
        "hobbies",
        page_header("hobbies", HobbiesState.subtitle, rx.cond(HobbiesState.sample, sample_badge())),
        view_window(),
        form_window(),
        rx.grid(movies(), reading(), grid_template_columns=rx.breakpoints(initial="minmax(0, 1fr)",
                                                                          md="repeat(2, minmax(0, 1fr))"),
                gap="var(--space-4)", width="100%"),
        rx.grid(experiences(), places_card(), gap="var(--space-4)", width="100%", align_items="stretch",
                grid_template_columns=rx.breakpoints(initial="minmax(0, 1fr)", md="minmax(0, 1fr) 270px")),
        rx.foreach(HobbiesState.groups, active),
        rx.grid(rx.foreach(HobbiesState.groups, rest),
                grid_template_columns="repeat(auto-fit, minmax(min(100%, 340px), 1fr))", gap="var(--space-4)",
                width="100%"),
    )
