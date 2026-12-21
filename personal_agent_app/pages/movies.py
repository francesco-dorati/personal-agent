"""Movies (/hobbies/movies): every film you logged, as posters, with numbers about your
watching. Click a poster for the film's window: its details, your rating and notes."""
import reflex as rx

from ..layout import card, card_title, frame, sample_badge
from ..state import Bar2, MovieCard, MoviesState
from ..theme import C, TAB, soft
from .habits import TICK

ROSE = C["rose"]


def header() -> rx.Component:
    s = MoviesState
    tab = TAB["hobbies"]
    return rx.vstack(
        rx.link(rx.hstack(rx.icon("arrow-left", size=14), rx.text("Hobbies", size="2"), spacing="1", align="center"),
                href="/hobbies", id="pa-back", color="var(--gray-11)", underline="none",
                _hover={"color": "var(--gray-12)"}),
        rx.hstack(
            rx.center(rx.icon("clapperboard", size=20, color=tab.color), width="40px", height="40px",
                      border_radius="var(--radius-3)", background=soft(tab.color, "1f")),
            rx.vstack(rx.heading("Movies", size="7", weight="bold"),
                      rx.text(s.count.to_string() + " films · " + s.watches.to_string() + " watches",
                              size="2", color="var(--gray-11)"), spacing="1"),
            rx.spacer(), rx.cond(s.sample, sample_badge()),
            align="center", spacing="4", width="100%"),
        spacing="3", width="100%")


def stat(value, label: str) -> rx.Component:
    return card(rx.vstack(rx.text(value, size="7", weight="bold", line_height="1"),
                          rx.text(label, size="1", color="var(--gray-10)"), spacing="2"), padding="16px 18px")


def stats() -> rx.Component:
    s = MoviesState
    return rx.grid(
        stat(s.avg + "★", "your average"), stat(s.hours + "h", "watched"),
        stat(s.avg_runtime + " min", "average length"), stat(s.this_month, "this month"),
        stat(s.rewatched, "rewatched"),
        grid_template_columns="repeat(auto-fit, minmax(140px, 1fr))", gap="var(--space-4)", width="100%")


def bar_card(title: str, data, key: str, height: int = 200, vertical: bool = True, note: str = "") -> rx.Component:
    chart = (rx.recharts.bar_chart(
        rx.recharts.bar(data_key="films", name="Films", fill=ROSE, radius=3),
        rx.recharts.x_axis(type_="number", hide=True, allow_decimals=False),
        rx.recharts.y_axis(data_key=key, type_="category", width=110, axis_line=False, tick_line=False, tick=TICK,
                           interval=0),
        rx.recharts.graphing_tooltip(cursor=False),
        data=data, layout="vertical", width="100%", height=height, bar_category_gap="22%")
        if vertical else rx.recharts.bar_chart(
        rx.recharts.bar(data_key="films", name="Films", fill=ROSE, radius=3),
        rx.recharts.x_axis(data_key=key, tick=TICK, axis_line=False, tick_line=False),
        rx.recharts.y_axis(hide=True, allow_decimals=False),
        rx.recharts.graphing_tooltip(cursor=False),
        data=data, width="100%", height=height))
    return card(rx.vstack(
        rx.hstack(card_title(title), rx.spacer(), rx.text(note, size="1", color="var(--gray-10)"), width="100%",
                  align="center"),
        chart, spacing="2", width="100%"), height="100%")


def director_line(d: Bar2) -> rx.Component:
    return rx.hstack(rx.text(d.name, size="2", flex="1"), rx.text(d.avg, size="1", color=C["amber"]),
                     rx.text(d.films.to_string() + rx.cond(d.films == 1, " film", " films"), size="1",
                             color="var(--gray-10)", width="52px", text_align="right"),
                     align="center", spacing="3", width="100%", padding_y="5px",
                     border_bottom=f"1px solid {C['line']}")


def charts() -> rx.Component:
    s = MoviesState
    return rx.vstack(
        rx.grid(bar_card("Each month", s.per_month, "month", vertical=False),
                bar_card("Your ratings", s.ratings, "stars", vertical=False),
                grid_template_columns=rx.breakpoints(initial="1fr", md="3fr 2fr"), gap="var(--space-4)",
                width="100%"),
        rx.grid(bar_card("Genres", s.genres, "name", height=230),
                bar_card("Decades", s.decades, "name", height=230, vertical=False),
                card(rx.vstack(card_title("Directors"),
                               rx.vstack(rx.foreach(s.directors, director_line), spacing="0", width="100%"),
                               spacing="3", width="100%"), height="100%"),
                grid_template_columns=rx.breakpoints(initial="1fr", md="repeat(3, 1fr)"), gap="var(--space-4)",
                width="100%"),
        spacing="4", width="100%")


def poster(f: MovieCard, width: str = "100%") -> rx.Component:
    return rx.cond(
        f.poster != "",
        rx.image(src=f.poster, width=width, aspect_ratio="2 / 3", object_fit="cover", border_radius="8px",
                 loading="lazy", display="block"),
        rx.center(rx.text(f.title, size="2", weight="medium", text_align="center", color="var(--gray-11)"),
                  width=width, aspect_ratio="2 / 3", border_radius="8px", background="var(--gray-a3)",
                  padding="10px"))


def tile(f: MovieCard) -> rx.Component:
    return rx.vstack(
        rx.box(poster(f), position="relative", width="100%",
               _hover={"transform": "translateY(-2px)", "filter": "brightness(1.08)"},
               transition="transform 120ms, filter 120ms"),
        rx.text(f.title, size="1", weight="medium", color="var(--gray-12)", white_space="nowrap", overflow="hidden",
                text_overflow="ellipsis", width="100%"),
        rx.hstack(rx.text(f.stars, size="1", color=C["amber"]), rx.spacer(),
                  rx.cond(f.rewatched, rx.icon("repeat", size=12, color="var(--gray-10)")),
                  width="100%", align="center"),
        spacing="1", width="100%", cursor="pointer", on_click=MoviesState.open_film(f.id))


def grid() -> rx.Component:
    return card(rx.vstack(
        rx.hstack(card_title("All films"), rx.spacer(),
                  rx.text("latest first", size="1", color="var(--gray-10)", white_space="nowrap"), width="100%",
                  align="center"),
        rx.grid(rx.foreach(MoviesState.films, tile),
                grid_template_columns="repeat(auto-fill, minmax(120px, 1fr))", gap="18px 14px", width="100%"),
        spacing="4", width="100%"), width="100%")


def fact(label: str, value) -> rx.Component:
    return rx.cond(value != "", rx.hstack(
        rx.text(label, size="2", color="var(--gray-10)", width="110px", flex_shrink="0"),
        rx.text(value, size="2", color="var(--gray-12)"), align="start", spacing="3", width="100%"))


def film_window() -> rx.Component:
    s = MoviesState
    f = s.film
    watched = rx.cond(f.times > 1, "Rewatched · " + f.times.to_string() + " times", "First watch")
    notes = rx.cond(
        s.film_notes_loading, rx.hstack(rx.spinner(size="1"), rx.text("Your notes…", size="2", color="var(--gray-10)"),
                                        spacing="2", align="center"),
        rx.cond(s.film_notes != "", rx.box(rx.markdown(s.film_notes), font_size="14px", color="var(--gray-11)",
                                           width="100%")))
    return rx.dialog.root(rx.dialog.content(
        rx.hstack(
            rx.box(poster(f, "200px"), flex_shrink="0", width="200px"),
            rx.vstack(
                rx.vstack(rx.dialog.title(f.title, size="6", margin="0"),
                          rx.text(f.meta, size="2", color="var(--gray-11)"), spacing="1"),
                rx.hstack(rx.text(f.stars, size="5", color=C["amber"]),
                          rx.badge(watched, color_scheme=rx.cond(f.times > 1, "orange", "grass"), variant="soft",
                                   radius="full"),
                          align="center", spacing="3"),
                rx.vstack(fact("Watched", rx.cond(f.first != "", rx.cond(f.first != f.last,
                                                                         f.first + " · last " + f.last, f.last),
                                                  f.last)),
                          fact("Genres", f.genres), fact("Country", f.countries), fact("Language", f.language),
                          fact("Length", f.runtime_text), spacing="2", width="100%"),
                rx.cond(f.comment != "", rx.box(rx.text(f.comment, size="2", color="var(--gray-12)",
                                                        style={"white-space": "pre-wrap"}),
                                                padding="10px 12px", border_left=f"2px solid {ROSE}", width="100%")),
                notes,
                rx.hstack(
                    rx.cond(f.url != "", rx.link(rx.hstack(rx.icon("external-link", size=13),
                                                           rx.text("Open in Notion", size="2"), spacing="1",
                                                           align="center"),
                                                 href=f.url, is_external=True, color="var(--gray-11)",
                                                 underline="none")),
                    rx.spacer(), rx.dialog.close(rx.button("Close", size="2", variant="soft", color_scheme="gray")),
                    width="100%", align="center", padding_top="6px"),
                spacing="4", flex="1", min_width="0"),
            align="start", spacing="5", width="100%"),
        max_width="680px", background=C["box"]),
        open=s.film_open, on_open_change=s.set_film_open)


def movies() -> rx.Component:
    return frame(
        "hobbies",
        header(),
        film_window(),
        stats(),
        grid(),
        charts(),
    )
