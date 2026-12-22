"""Movies (/hobbies/movies): every film you logged, as posters, with numbers about your
watching. Click a poster for the film's window: its details, your rating and notes."""
import reflex as rx

from ..layout import card, card_title, frame, sample_badge
from ..state import Bar2, HobbiesState, MovieCard, MoviesState, Pick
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
            rx.center(rx.icon("clapperboard", size=20, color=tab.color), width="40px", height="40px", flex_shrink="0",
                      border_radius="var(--radius-3)", background=soft(tab.color, "1f")),
            rx.vstack(rx.heading("Movies", size="7", weight="bold"),
                      rx.text(s.count.to_string() + rx.cond(s.count == 1, " film · ", " films · ")
                              + s.watches.to_string() + rx.cond(s.watches == 1, " watch", " watches"),
                              size="2", color="var(--gray-11)"), spacing="1"),
            rx.spacer(class_name="pa-break"), rx.cond(s.sample, sample_badge()),
            rx.cond(HobbiesState.sync_note != "", rx.text(HobbiesState.sync_note, size="1", color="var(--gray-9)",
                                                          max_width="300px", white_space="nowrap", overflow="hidden",
                                                          text_overflow="ellipsis")),
            rx.button(rx.icon("refresh-cw", size=13), "Sync Letterboxd", size="2", variant="soft",
                      color_scheme="gray", loading=HobbiesState.syncing, on_click=HobbiesState.sync_letterboxd(True),
                      title="Your latest diary entries: new films and ratings go to To review"),
            rx.button(rx.icon("upload", size=13), "Import whole diary", size="2", variant="soft",
                      color_scheme="gray", on_click=s.set_import_open(True)),
            align="center", spacing="3", width="100%", class_name="pa-head"),
        rx.hstack(rx.text("Film details and posters from TMDB (themoviedb.org)", size="1", color="var(--gray-8)"),
                  rx.spacer(),
                  rx.cond(s.import_note != "", rx.text(s.import_note, size="1",
                                                       color=rx.cond(s.import_failed, C["amber"], "var(--gray-10)"))),
                  width="100%", align="center"),
        spacing="3", width="100%")


def import_window() -> rx.Component:
    """Letterboxd's export holds the whole diary (the feed only the latest entries)."""
    s = MoviesState
    return rx.dialog.root(rx.dialog.content(
        rx.dialog.title("Import your whole Letterboxd diary", size="4"),
        rx.text("On Letterboxd: Settings → Data → Export your data. Drop the .zip it gives you here. Every "
                "film, rating, review and watch becomes a proposal in To review; nothing is written until you "
                "approve, and what was proposed before is skipped.", size="2", color="var(--gray-11)"),
        rx.upload(
            rx.vstack(rx.cond(s.importing, rx.spinner(size="3"), rx.icon("file-archive", size=26,
                                                                       color="var(--gray-10)")),
                      rx.text(rx.cond(s.importing, "Sending…", "Drop the .zip here, or click to choose it"),
                              size="2", color="var(--gray-11)"),
                      align="center", spacing="2"),
            id="letterboxd-export", accept={"application/zip": [".zip"], "text/csv": [".csv"]}, multiple=True,
            on_drop=s.handle_export(rx.upload_files(upload_id="letterboxd-export")),
            border=f"1px dashed {C['line']}", border_radius="10px", padding="28px", width="100%",
            margin_top="14px", cursor="pointer"),
        rx.cond(s.import_note != "", rx.hstack(
            rx.cond(s.import_failed, rx.icon("triangle-alert", size=14, color=C["amber"]),
                    rx.cond(s.import_note.contains("Importing"), rx.spinner(size="1"),
                            rx.icon("circle-check", size=14, color=C["green"]))),
            rx.text(s.import_note, size="2", color=rx.cond(s.import_failed, C["amber"], "var(--gray-11)")),
            spacing="2", align="center", padding_top="12px")),
        rx.hstack(rx.spacer(), rx.dialog.close(rx.button("Close", variant="soft", color_scheme="gray")),
                  width="100%", padding_top="14px"),
        max_width="460px", background=C["box"]),
        open=s.import_open, on_open_change=s.set_import_open)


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
        rx.image(src=f.poster if width == "100%" else f.big, width=width, aspect_ratio="2 / 3", object_fit="cover", border_radius="8px",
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
        rx.text(f.year_text + rx.cond((f.year_text != "") & (f.directors != ""), " · ", "") + f.directors,
                size="1", color="var(--gray-10)", white_space="nowrap", overflow="hidden", text_overflow="ellipsis",
                width="100%"),
        rx.hstack(rx.text(f.stars, size="1", color=C["amber"]), rx.spacer(),
                  rx.cond(f.rewatched, rx.icon("repeat", size=12, color="var(--gray-10)")),
                  width="100%", align="center"),
        spacing="1", width="100%", cursor="pointer", on_click=MoviesState.open_film(f.id))


def grid() -> rx.Component:
    return card(rx.vstack(
        rx.hstack(card_title("All films"), rx.spacer(),
                  rx.text("latest first", size="1", color="var(--gray-10)", white_space="nowrap"), width="100%",
                  align="center"),
        rx.box(rx.grid(rx.foreach(MoviesState.films, tile),
                       grid_template_columns="repeat(auto-fill, minmax(120px, 1fr))", gap="18px 14px", width="100%", class_name="pa-covers"),
               max_height=rx.cond(MoviesState.films_all, "none", "560px"), overflow="hidden", width="100%",
               position="relative"),
        rx.cond(MoviesState.count > 16, rx.center(
            rx.button(rx.cond(MoviesState.films_all, "Show fewer", "Show all " + MoviesState.count.to_string()),
                      rx.cond(MoviesState.films_all, rx.icon("chevron-up", size=14),
                              rx.icon("chevron-down", size=14)),
                      size="1", variant="soft", color_scheme="gray", on_click=MoviesState.toggle_films_all),
            width="100%")),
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
            align="start", spacing="5", width="100%", class_name="pa-split"),
        max_width="680px", background=C["box"]),
        open=s.film_open, on_open_change=s.set_film_open)


MOODS = [("intense", "Intense"), ("light", "Light"), ("mind-bending", "Mind-bending"), ("romantic", "Romantic"),
         ("funny", "Funny")]


def mood_chip(key: str, label: str) -> rx.Component:
    on = MoviesState.picks_mood == key
    return rx.box(rx.text(label, size="1", weight=rx.cond(on, "medium", "regular")),
                  padding="4px 11px", border_radius="999px", cursor="pointer",
                  background=rx.cond(on, "var(--gray-a5)", "transparent"),
                  border=rx.cond(on, "1px solid var(--gray-a7)", f"1px solid {C['line']}"),
                  color=rx.cond(on, "var(--gray-12)", "var(--gray-11)"), _hover={"background": "var(--gray-a4)"},
                  on_click=MoviesState.set_mood(key))


def pick_tile(p: Pick) -> rx.Component:
    return rx.vstack(
        rx.box(rx.cond(p.poster != "",
                       rx.image(src=p.poster, width="100%", aspect_ratio="2 / 3", object_fit="cover",
                                border_radius="8px", loading="lazy", display="block"),
                       rx.center(rx.text(p.title, size="2", weight="medium", text_align="center",
                                         color="var(--gray-11)"),
                                 width="100%", aspect_ratio="2 / 3", border_radius="8px",
                                 background="var(--gray-a3)", padding="10px")),
               position="relative", width="100%",
               _hover={"transform": "translateY(-2px)", "filter": "brightness(1.08)"},
               transition="transform 120ms, filter 120ms"),
        rx.text(p.title, size="1", weight="medium", white_space="nowrap", overflow="hidden",
                text_overflow="ellipsis", width="100%"),
        rx.text(p.year_text + rx.cond((p.year_text != "") & (p.directors != ""), " · ", "") + p.directors,
                size="1", color="var(--gray-10)", white_space="nowrap", overflow="hidden",
                text_overflow="ellipsis", width="100%"),
        rx.text(p.why_short, size="1", color=C["rose"], white_space="nowrap", overflow="hidden",
                text_overflow="ellipsis", width="100%"),
        spacing="1", width="128px", flex_shrink="0", cursor="pointer", on_click=MoviesState.open_pick(p.key))


def pick_row(row) -> rx.Component:
    return rx.vstack(
        rx.text(row.title, size="2", weight="bold", color="var(--gray-11)"),
        rx.cond(row.picks.length() > 0,
                rx.hstack(rx.foreach(row.picks, pick_tile), spacing="4", overflow_x="auto", width="100%",
                          padding_bottom="8px", align="start", class_name="pa-scroll"),
                rx.text(rx.cond(MoviesState.picks_loading, "…", "Nothing here yet: import your Letterboxd export"),
                        size="2", color="var(--gray-9)")),
        spacing="2", width="100%")


def genre_chip(g) -> rx.Component:
    on = MoviesState.picks_genre == g
    return rx.box(rx.text(g, size="1"), padding="3px 10px", border_radius="999px", cursor="pointer",
                  background=rx.cond(on, "var(--gray-a5)", "transparent"),
                  border=rx.cond(on, "1px solid var(--gray-a7)", "1px solid transparent"),
                  color=rx.cond(on, "var(--gray-12)", "var(--gray-10)"), _hover={"background": "var(--gray-a4)"},
                  on_click=MoviesState.set_picks_genre(g))


def what_to_watch() -> rx.Component:
    """Suggestions in rows (watchlist, best matches, because you loved…, hidden gems…), ranked by a
    model of your taste that learns from your ratings and from "not for me"."""
    s = MoviesState
    short = rx.box(rx.text("Under 2h", size="1"), padding="4px 11px", border_radius="999px", cursor="pointer",
                   background=rx.cond(s.picks_short, "var(--gray-a5)", "transparent"),
                   border=rx.cond(s.picks_short, "1px solid var(--gray-a7)", f"1px solid {C['line']}"),
                   on_click=s.toggle_short)
    return card(rx.vstack(
        rx.hstack(
            rx.vstack(card_title("What to watch next"),
                      rx.text(rx.cond(s.picks_model != "", s.picks_model, "Ranked by what your ratings say you like"),
                              size="1", color="var(--gray-10)"),
                      spacing="1"),
            rx.spacer(),
            rx.cond(s.picks_loading, rx.hstack(rx.spinner(size="1"),
                                               rx.text("Looking…", size="1", color="var(--gray-10)"),
                                               spacing="2", align="center")),
            rx.icon_button(rx.icon("refresh-cw", size=14), size="1", variant="ghost", color_scheme="gray",
                           on_click=s.fetch_picks, title="Suggest again", disabled=s.picks_loading),
            align="center", width="100%"),
        rx.hstack(*[mood_chip(k, label) for k, label in MOODS], short, spacing="2", wrap="wrap"),
        rx.cond(s.picks_genres.length() > 0,
                rx.hstack(rx.text("Genre", size="1", color="var(--gray-9)"), rx.foreach(s.picks_genres, genre_chip),
                          spacing="1", wrap="wrap", align="center")),
        rx.cond(s.picks_note != "", rx.text(s.picks_note, size="1", color=C["amber"])),
        rx.foreach(s.pick_rows, pick_row),
        spacing="4", width="100%"), width="100%", border_top="3px solid", border_top_color=C["rose"])


def pick_window() -> rx.Component:
    s = MoviesState
    p = s.pick
    return rx.dialog.root(rx.dialog.content(
        rx.hstack(
            rx.box(rx.cond(p.poster != "",
                           rx.image(src=p.big, width="180px", aspect_ratio="2 / 3", object_fit="cover",
                                    border_radius="8px"),
                           rx.box(width="180px", aspect_ratio="2 / 3", border_radius="8px",
                                  background="var(--gray-a3)")), flex_shrink="0"),
            rx.vstack(
                rx.vstack(rx.dialog.title(p.title, size="6", margin="0"),
                          rx.text(p.year_text + rx.cond(p.directors != "", " · " + p.directors, "")
                                  + rx.cond(p.runtime_text != "", " · " + p.runtime_text, ""),
                                  size="2", color="var(--gray-11)"), spacing="1"),
                rx.cond(p.likely != "", rx.hstack(rx.text("You'd likely give it", size="2", color="var(--gray-10)"),
                                                  rx.text(p.likely, size="3", weight="bold", color=C["amber"]),
                                                  spacing="2", align="baseline")),
                rx.vstack(rx.foreach(p.why, lambda w: rx.hstack(rx.icon("sparkles", size=13, color=C["rose"]),
                                                                rx.text(w, size="2"), spacing="2", align="center")),
                          spacing="1"),
                rx.cond(p.overview != "", rx.text(p.overview, size="2", color="var(--gray-11)")),
                rx.vstack(fact("Genres", p.genres), fact("Country", p.countries), fact("Language", p.language),
                          spacing="2", width="100%"),
                rx.hstack(rx.cond(p.link != "", rx.link(rx.hstack(rx.icon("external-link", size=13),
                                                                  rx.text("Open", size="2"), spacing="1",
                                                                  align="center"),
                                                        href=p.link, is_external=True, color="var(--gray-11)",
                                                        underline="none")),
                          rx.spacer(),
                          rx.cond(p.tmdb != 0, rx.hstack(
                              rx.button(rx.icon("eye", size=14), "Seen it", size="2", variant="ghost",
                                        color_scheme="gray", on_click=s.dismiss_pick("seen"),
                                        title="Leave it out of suggestions"),
                              rx.button(rx.icon("thumbs-down", size=14), "Not for me", size="2", variant="ghost",
                                        color_scheme="gray", on_click=s.dismiss_pick("not-for-me"),
                                        title="Leave it out, and suggest fewer films like it"),
                              spacing="2")),
                          rx.dialog.close(rx.button("Close", size="2", variant="soft", color_scheme="gray")),
                          width="100%", align="center", spacing="3"),
                spacing="4", flex="1", min_width="0"),
            align="start", spacing="5", width="100%", class_name="pa-split"),
        max_width="680px", background=C["box"]),
        open=s.pick_open, on_open_change=s.set_pick_open)


def movies() -> rx.Component:
    return frame(
        "hobbies",
        header(),
        film_window(),
        import_window(),
        pick_window(),
        stats(),
        grid(),
        charts(),
        what_to_watch(),
    )
