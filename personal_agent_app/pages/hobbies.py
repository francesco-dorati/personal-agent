"""Hobbies: what you're into (Hobbies), what you read (Books) and watch (Movies).
A hobby linked to a habit shows how long since you last did it; click it to open the
habit on the Habits page."""
import reflex as rx

from ..layout import card, card_title, frame, page_header, sample_badge
from ..state import Book, Film, Hobby, HobbiesState, HobbyGroup, Shelf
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


def book_line(b: Book) -> rx.Component:
    return rx.link(rx.vstack(
        rx.text(b.title, size="2", weight="medium", color="var(--gray-12)"),
        rx.hstack(rx.text(b.author, size="1", color="var(--gray-10)"), rx.spacer(),
                  rx.cond(b.verdict != "", badge(b.verdict, b.scheme)), width="100%", align="center"),
        spacing="1", width="100%"),
        href=b.url, is_external=True, underline="none", width="100%", padding="8px 10px", border_radius="8px",
        background="var(--gray-a2)", _hover={"background": "var(--gray-a4)"})


def shelf(s: Shelf) -> rx.Component:
    return rx.vstack(
        rx.hstack(rx.text(s.title, size="2", weight="bold"), rx.text(s.size, size="1", color="var(--gray-9)"),
                  align="center", spacing="2"),
        rx.cond(s.size > 0, rx.vstack(rx.foreach(s.books, book_line), spacing="2", width="100%"),
                rx.text("None", size="2", color="var(--gray-9)")),
        spacing="3", width="100%")


def reading() -> rx.Component:
    return card(rx.vstack(
        rx.hstack(card_title("Reading"), rx.spacer(),
                  rx.text(HobbiesState.book_count.to_string() + " books", size="1", color="var(--gray-10)",
                          white_space="nowrap"),
                  width="100%", align="center"),
        rx.grid(rx.foreach(HobbiesState.shelves, shelf), columns=rx.breakpoints(initial="1", sm="2", lg="4"),
                spacing="5", width="100%"),
        spacing="4", width="100%"), width="100%")


def film_line(f: Film) -> rx.Component:
    poster = rx.cond(f.poster != "",
                     rx.image(src=f.poster, width="34px", height="51px", object_fit="cover", border_radius="4px",
                              flex_shrink="0", loading="lazy"),
                     rx.box(width="34px", height="51px", border_radius="4px", background="var(--gray-a3)",
                            flex_shrink="0"))
    return rx.link(rx.hstack(
        poster,
        rx.vstack(rx.hstack(rx.text(f.title, size="2", color="var(--gray-12)"),
                            rx.text(f.date, size="1", color="var(--gray-9)"), align="baseline", spacing="2"),
                  rx.cond(f.meta != "", rx.text(f.meta, size="1", color="var(--gray-10)")),
                  rx.cond(f.comment != "", rx.text(f.comment, size="1", color="var(--gray-10)",
                                                   style={"display": "-webkit-box", "-webkit-line-clamp": "2",
                                                          "-webkit-box-orient": "vertical", "overflow": "hidden"})),
                  spacing="0", flex="1", min_width="0"),
        rx.text(f.stars, size="2", color=C["amber"], white_space="nowrap"),
        align="center", spacing="3", width="100%"),
        href=f.url, is_external=True, underline="none", width="100%", padding="7px 8px", border_radius="8px",
        _hover={"background": "var(--gray-a3)"})


def stat(value, label: str) -> rx.Component:
    return rx.vstack(rx.text(value, size="6", weight="bold", line_height="1"),
                     rx.text(label, size="1", color="var(--gray-10)"), spacing="1")


def movies() -> rx.Component:
    s = HobbiesState
    left = rx.vstack(
        rx.hstack(stat(s.film_count, "films"), stat(s.film_avg + "★", "on average"),
                  stat(s.film_month, "this month"), spacing="6"),
        rx.recharts.bar_chart(
            rx.recharts.bar(data_key="films", name="Films", fill=C["rose"], radius=3),
            rx.recharts.x_axis(data_key="month", tick=TICK, axis_line=False, tick_line=False),
            rx.recharts.y_axis(hide=True, allow_decimals=False),
            rx.recharts.graphing_tooltip(cursor=False),
            data=s.per_month, width="100%", height=170),
        spacing="4", width="100%")
    right = rx.vstack(rx.foreach(s.films, film_line), spacing="0", width="100%", max_height="420px",
                      overflow_y="auto")
    sync = rx.hstack(
        rx.cond(s.sync_note != "", rx.text(s.sync_note, size="1", color="var(--gray-9)", max_width="420px",
                                           white_space="nowrap", overflow="hidden", text_overflow="ellipsis")),
        rx.button(rx.icon("refresh-cw", size=13), "Sync from Letterboxd", size="1", variant="soft",
                  color_scheme="gray", loading=s.syncing, on_click=HobbiesState.sync_letterboxd(True),
                  title="New films and ratings from your Letterboxd diary go to To review"),
        align="center", spacing="3")
    return card(rx.vstack(
        rx.hstack(card_title("Movies"), rx.spacer(), sync, width="100%", align="center"),
        rx.text("Film details and posters from TMDB (themoviedb.org)", size="1", color="var(--gray-8)"),
        rx.grid(left, right, grid_template_columns=rx.breakpoints(initial="1fr", md="2fr 3fr"),
                gap="var(--space-6)", width="100%"),
        spacing="4", width="100%"), width="100%")


def hobbies() -> rx.Component:
    return frame(
        "hobbies",
        page_header("hobbies", HobbiesState.subtitle, rx.cond(HobbiesState.sample, sample_badge())),
        rx.foreach(HobbiesState.groups, hobby_group),
        reading(),
        movies(),
    )
