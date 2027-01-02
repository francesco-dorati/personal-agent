"""Books (/hobbies/books): what you're reading now and how far you are, your shelves as covers,
numbers about your reading, and what to read next. A book's window takes the page you reached,
its status and verdict, and its ISBN (typed, scanned from the barcode, or picked from editions),
which brings its cover, pages and subjects. Every change is yours: Save writes it at once (it
goes through the Assistant Queue, approved by your click)."""
import reflex as rx

from ..layout import delete_button, card, card_title, frame, sample_badge
from ..state import BookCard, BookPick, BookRow, BookShelf, BooksState, Edition
from ..theme import C, TAB, soft
from .habits import TICK

BLUE = C["azure"]
STATUSES = ["Want to read", "Reading", "Finished", "Abandoned"]
VERDICTS = [("MEDIUM", "Medium"), ("GOOD", "Good"), ("ESSENTIAL", "Essential")]


def cover(b, width: str = "100%") -> rx.Component:
    return rx.cond(
        b.cover != "",
        rx.image(src=b.big if width in ("160px", "170px") else b.cover, width=width, aspect_ratio="2 / 3", object_fit="cover", border_radius="6px",
                 loading="lazy", display="block", background="var(--gray-a3)"),
        rx.center(rx.text(b.title, size="1", weight="medium", text_align="center", color="var(--gray-11)"),
                  width=width, aspect_ratio="2 / 3", border_radius="6px", background="var(--gray-a3)",
                  padding="8px", overflow="hidden"))


def verdict_badge(b: BookCard) -> rx.Component:
    return rx.cond(b.verdict != "", rx.match(
        b.scheme, *[(s, rx.badge(b.verdict, color_scheme=s, variant="soft", radius="full", size="1"))
                    for s in ("grass", "blue", "red")],
        rx.badge(b.verdict, color_scheme="gray", variant="soft", radius="full", size="1")))


def header() -> rx.Component:
    s = BooksState
    tab = TAB["hobbies"]
    return rx.vstack(
        rx.link(rx.hstack(rx.icon("arrow-left", size=14), rx.text("Activities", size="2"), spacing="1", align="center"),
                href="/hobbies", id="pa-back", color="var(--gray-11)", underline="none",
                _hover={"color": "var(--gray-12)"}),
        rx.hstack(
            rx.center(rx.icon("book-open", size=20, color=tab.color), width="40px", height="40px", flex_shrink="0",
                      border_radius="var(--radius-3)", background=soft(tab.color, "1f")),
            rx.vstack(rx.heading("Books", size="7", weight="bold"),
                      rx.text(s.count.to_string() + " books · " + s.reading.length().to_string() + " reading now",
                              size="2", color="var(--gray-11)"), spacing="1"),
            rx.spacer(class_name="pa-break"), rx.cond(s.sample, sample_badge()),
            rx.cond(s.missing_details > 0, rx.button(
                rx.icon("sparkles", size=13), "Fill details", size="2", variant="soft", color_scheme="gray",
                loading=s.filling, on_click=s.fill_details,
                title="Covers, pages and subjects for the books that have an ISBN: they go to To review")),
            rx.button(rx.icon("plus", size=14), "Add a book", size="2", variant="soft", color_scheme="gray",
                      on_click=s.set_add_open(True)),
            align="center", spacing="3", width="100%", class_name="pa-head"),
        rx.hstack(rx.text("Book details and covers from Open Library, SBN and Google Books", size="1", color="var(--gray-8)"),
                  rx.spacer(),
                  rx.cond(s.missing_isbn > 0, rx.text(s.missing_isbn.to_string()
                                                      + " without an ISBN: open one to add it (or scan its barcode)",
                                                      size="1", color="var(--gray-10)")),
                  width="100%", align="center"),
        spacing="3", width="100%")


# ── reading now ─────────────────────────────────────────────────────────

def reading_card(b: BookCard) -> rx.Component:
    return rx.hstack(
        rx.box(cover(b, "64px"), width="64px", flex_shrink="0"),
        rx.vstack(
            rx.text(b.title, size="3", weight="bold", line_height="1.25"),
            rx.text(b.author, size="1", color="var(--gray-10)"),
            rx.spacer(),
            rx.cond(b.pages > 0,
                    rx.progress(value=b.pct, max=100, size="1", color_scheme="blue", width="100%"),
                    rx.box(height="4px")),
            rx.hstack(rx.text(rx.cond(b.progress != "", b.progress, "No page yet"), size="1",
                              color="var(--gray-11)"),
                      rx.spacer(), rx.text(b.since, size="1", color="var(--gray-9)"), width="100%", align="center"),
            spacing="1", flex="1", min_width="0", height="100%"),
        spacing="3", padding="12px", border_radius="10px", background="var(--gray-a2)", cursor="pointer",
        _hover={"background": "var(--gray-a3)"}, align="stretch", on_click=BooksState.open_book(b.id))


def reading_now() -> rx.Component:
    s = BooksState
    return card(rx.vstack(
        rx.hstack(card_title("Reading now"), rx.spacer(),
                  rx.cond(s.reading.length() > 3, rx.text(s.reading.length().to_string()
                                                          + " at once: finish or drop one?", size="1",
                                                          color=C["amber"])),
                  width="100%", align="center"),
        rx.cond(s.reading.length() > 0,
                rx.grid(rx.foreach(s.reading, reading_card),
                        grid_template_columns="repeat(auto-fill, minmax(260px, 1fr))", gap="12px", width="100%"),
                rx.text("Nothing on the go. Open a book on your shelf and set it to Reading.", size="2",
                        color="var(--gray-9)")),
        spacing="3", width="100%"), width="100%", border_top="3px solid", border_top_color=BLUE)


# ── shelves ─────────────────────────────────────────────────────────────

def tile(b: BookCard) -> rx.Component:
    return rx.vstack(
        rx.box(cover(b), width="100%", _hover={"transform": "translateY(-2px)", "filter": "brightness(1.08)"},
               transition="transform 120ms, filter 120ms"),
        rx.text(b.title, size="1", weight="medium", white_space="nowrap", overflow="hidden",
                text_overflow="ellipsis", width="100%"),
        rx.hstack(rx.text(b.author, size="1", color="var(--gray-10)", white_space="nowrap", overflow="hidden",
                          text_overflow="ellipsis", flex="1", min_width="0"),
                  verdict_badge(b), width="100%", align="center", spacing="1"),
        spacing="1", width="100%", cursor="pointer", on_click=BooksState.open_book(b.id))


def shelf(sh: BookShelf) -> rx.Component:
    return rx.cond(sh.size > 0, card(rx.vstack(
        rx.hstack(card_title(sh.title), rx.text(sh.size, size="1", color="var(--gray-9)"), spacing="2",
                  align="center"),
        rx.grid(rx.foreach(sh.books, tile), grid_template_columns="repeat(auto-fill, minmax(104px, 1fr))",
                gap="16px 12px", width="100%", class_name="pa-covers"),
        spacing="3", width="100%"), width="100%"))


# ── numbers ─────────────────────────────────────────────────────────────

def stat(value, label: str) -> rx.Component:
    return card(rx.vstack(rx.text(value, size="7", weight="bold", line_height="1"),
                          rx.text(label, size="1", color="var(--gray-10)"), spacing="2"), padding="16px 18px")


def stats() -> rx.Component:
    s = BooksState
    return rx.grid(
        stat(s.this_year, "finished this year"), stat(s.finished, "finished in all"),
        stat(s.pages_read, "pages read"), stat(s.avg_pages, "pages on average"),
        stat(rx.cond(s.avg_days > 0, s.avg_days.to_string() + " days", "–"), "to finish a book"),
        grid_template_columns="repeat(auto-fit, minmax(140px, 1fr))", gap="var(--space-4)", width="100%")


def bars(title: str, data, key: str, vertical: bool = True, height: int = 190) -> rx.Component:
    chart = (rx.recharts.bar_chart(
        rx.recharts.bar(data_key="books", name="Books", fill=BLUE, radius=3),
        rx.recharts.x_axis(type_="number", hide=True, allow_decimals=False),
        rx.recharts.y_axis(data_key=key, type_="category", width=110, axis_line=False, tick_line=False, tick=TICK,
                           interval=0),
        rx.recharts.graphing_tooltip(cursor=False),
        data=data, layout="vertical", width="100%", height=height, bar_category_gap="22%")
        if vertical else rx.recharts.bar_chart(
        rx.recharts.bar(data_key="books", name="Books", fill=BLUE, radius=3),
        rx.recharts.x_axis(data_key=key, tick=TICK, axis_line=False, tick_line=False),
        rx.recharts.y_axis(hide=True, allow_decimals=False),
        rx.recharts.graphing_tooltip(cursor=False),
        data=data, width="100%", height=height))
    return card(rx.vstack(card_title(title), rx.cond(data.length() > 0, chart,
                                                     rx.text("Not enough yet", size="2", color="var(--gray-9)")),
                          spacing="2", width="100%"), height="100%")


def charts() -> rx.Component:
    s = BooksState
    return rx.vstack(
        rx.grid(bars("Finished each year", s.per_year, "year", vertical=False),
                bars("Your verdicts", s.verdicts, "name", vertical=False),
                grid_template_columns=rx.breakpoints(initial="1fr", md="3fr 2fr"), gap="var(--space-4)",
                width="100%"),
        rx.grid(bars("Categories", s.categories, "name"), bars("Languages", s.languages, "name"),
                bars("Subjects", s.subjects, "name", height=230),
                grid_template_columns=rx.breakpoints(initial="1fr", md="repeat(3, 1fr)"), gap="var(--space-4)",
                width="100%"),
        spacing="4", width="100%")


# ── what to read next ───────────────────────────────────────────────────

def pick_tile(p: BookPick) -> rx.Component:
    return rx.vstack(
        rx.box(cover(p), width="100%", _hover={"transform": "translateY(-2px)", "filter": "brightness(1.08)"},
               transition="transform 120ms, filter 120ms"),
        rx.text(p.title, size="1", weight="medium", white_space="nowrap", overflow="hidden",
                text_overflow="ellipsis", width="100%"),
        rx.text(p.authors, size="1", color="var(--gray-10)", white_space="nowrap", overflow="hidden",
                text_overflow="ellipsis", width="100%"),
        rx.text(p.why_short, size="1", color=BLUE, white_space="nowrap", overflow="hidden", text_overflow="ellipsis",
                width="100%"),
        spacing="1", width="116px", flex_shrink="0", cursor="pointer", on_click=BooksState.open_pick(p.key))


def pick_row(row: BookRow) -> rx.Component:
    return rx.vstack(
        rx.text(row.title, size="2", weight="bold", color="var(--gray-11)"),
        rx.cond(row.picks.length() > 0,
                rx.hstack(rx.foreach(row.picks, pick_tile), spacing="4", overflow_x="auto", width="100%",
                          padding_bottom="8px", align="start", class_name="pa-scroll"),
                rx.text("Nothing on your Want to read shelf", size="2", color="var(--gray-9)")),
        spacing="2", width="100%")


def what_to_read() -> rx.Component:
    s = BooksState
    return card(rx.vstack(
        rx.hstack(
            rx.vstack(card_title("What to read next"),
                      rx.text("From your shelf, the authors you rated highest, and the subjects of the books you liked",
                              size="1", color="var(--gray-10)"), spacing="1"),
            rx.spacer(),
            rx.cond(s.picks_loading, rx.hstack(rx.spinner(size="1"),
                                               rx.text("Looking…", size="1", color="var(--gray-10)"),
                                               spacing="2", align="center")),
            rx.icon_button(rx.icon("refresh-cw", size=14), size="1", variant="ghost", color_scheme="gray",
                           on_click=s.fetch_picks, title="Suggest again", disabled=s.picks_loading),
            align="center", width="100%"),
        rx.cond(s.picks_note != "", rx.text(s.picks_note, size="1", color=C["amber"])),
        rx.foreach(s.book_rows, pick_row),
        spacing="4", width="100%"), width="100%", border_top="3px solid", border_top_color=BLUE)


def pick_window() -> rx.Component:
    s = BooksState
    p = s.pick
    return rx.dialog.root(rx.dialog.content(
        rx.hstack(
            rx.box(cover(p, "160px"), width="160px", flex_shrink="0"),
            rx.vstack(
                rx.dialog.title(p.title, size="5", margin="0"),
                rx.text(p.authors + rx.cond(p.year_text != "", " · " + p.year_text, "")
                        + rx.cond(p.pages_text != "", " · " + p.pages_text, ""), size="2", color="var(--gray-11)"),
                rx.cond(p.why_short != "", rx.hstack(rx.icon("sparkles", size=13, color=BLUE),
                                                     rx.text(p.why_short, size="2"), spacing="2", align="center")),
                rx.cond(p.rating_text != "", rx.text(p.rating_text, size="1", color="var(--gray-10)")),
                rx.cond(p.subjects != "", rx.text(p.subjects, size="1", color="var(--gray-10)")),
                rx.hstack(rx.cond(p.link != "", rx.link(rx.hstack(rx.icon("external-link", size=13),
                                                                  rx.text("Open Library", size="2"), spacing="1",
                                                                  align="center"),
                                                        href=p.link, is_external=True, color="var(--gray-11)",
                                                        underline="none")),
                          rx.spacer(), rx.dialog.close(rx.button("Close", size="2", variant="soft",
                                                                 color_scheme="gray")),
                          width="100%", align="center", padding_top="8px"),
                spacing="3", flex="1", min_width="0"),
            align="start", spacing="5", width="100%", class_name="pa-split"),
        max_width="600px", background=C["box"]),
        open=s.pick_open, on_open_change=s.set_pick_open)


# ── a book's window ─────────────────────────────────────────────────────

def fact(label: str, value) -> rx.Component:
    return rx.cond(value != "", rx.hstack(
        rx.text(label, size="2", color="var(--gray-10)", width="96px", flex_shrink="0"),
        rx.text(value, size="2", color="var(--gray-12)"), align="start", spacing="3", width="100%"))


def scan_buttons(input_id: str) -> rx.Component:
    return rx.hstack(
        rx.button(rx.icon("scan-barcode", size=14), "Scan barcode", size="2", variant="soft", color_scheme="gray",
                  on_click=rx.call_script(f"paScan('{input_id}')")),
        rx.button(rx.icon("image", size=14), "From a photo", size="2", variant="ghost", color_scheme="gray",
                  on_click=rx.call_script(f"paScanPhoto('{input_id}')")),
        spacing="4", align="center")


def found_card(e: Edition, action) -> rx.Component:
    return rx.hstack(
        rx.box(cover(e, "70px"), width="70px", flex_shrink="0"),
        rx.vstack(rx.text(e.title, size="3", weight="bold"),
                  rx.text(e.authors, size="2", color="var(--gray-11)"),
                  rx.text(rx.cond(e.year_text != "", e.year_text, "")
                          + rx.cond(e.pages_text != "", " · " + e.pages_text, "")
                          + rx.cond(e.language != "", " · " + e.language, "")
                          + rx.cond(e.publisher != "", " · " + e.publisher, ""), size="1", color="var(--gray-10)"),
                  rx.cond(e.subjects != "", rx.text(e.subjects, size="1", color="var(--gray-10)")),
                  rx.text("ISBN " + e.isbn, size="1", color="var(--gray-9)"),
                  action, spacing="1", flex="1", min_width="0"),
        spacing="3", padding="10px", border_radius="10px", background="var(--gray-a2)", width="100%",
        align="start")


def edition_line(e: Edition) -> rx.Component:
    return rx.hstack(
        rx.box(cover(e, "36px"), width="36px", flex_shrink="0"),
        rx.vstack(rx.text(e.title, size="2", weight="medium"),
                  rx.text(e.publisher + rx.cond(e.year_text != "", " · " + e.year_text, "")
                          + rx.cond(e.language != "", " · " + e.language, "") + " · " + e.isbn,
                          size="1", color="var(--gray-10)"),
                  spacing="0", flex="1", min_width="0"),
        rx.button("This one", size="1", variant="soft", on_click=BooksState.choose_edition(e.isbn),
                  loading=BooksState.saving),
        align="center", spacing="3", width="100%")


def isbn_section() -> rx.Component:
    s = BooksState
    b = s.book
    return rx.vstack(
        rx.text("ISBN", size="2", weight="bold"),
        rx.text("The number on the back (the barcode) names your edition: its cover, pages and subjects come with it.",
                size="1", color="var(--gray-10)"),
        rx.hstack(
            rx.input(placeholder="978…", value=s.isbn_input, on_change=s.set_isbn_input, id="pa-book-isbn",
                     size="2", width="170px"),
            rx.button("Look up", id="pa-book-isbn-go", size="2", variant="soft", on_click=s.look_up("book"),
                      loading=s.looking),
            scan_buttons("pa-book-isbn"),
            rx.button("Find editions", size="2", variant="ghost", color_scheme="gray", on_click=s.find_editions,
                      loading=s.editions_loading),
            spacing="2", wrap="wrap", align="center"),
        rx.cond(s.look_note != "", rx.text(s.look_note, size="1", color=C["amber"])),
        rx.cond(s.found.isbn != "", found_card(s.found, rx.button(
            "Use this edition", size="1", on_click=s.choose_edition(s.found.isbn), loading=s.saving,
            margin_top="4px", width="fit-content"))),
        rx.cond(s.editions_note != "", rx.text(s.editions_note, size="1", color="var(--gray-10)")),
        rx.vstack(rx.foreach(s.editions, edition_line), spacing="2", width="100%"),
        spacing="2", width="100%", padding="12px", border_radius="10px", border=f"1px dashed {C['line']}",
        display=rx.cond(b.isbn == "", "flex", "none"))


def book_window() -> rx.Component:
    s = BooksState
    b = s.book
    notes = rx.cond(
        s.book_notes_loading, rx.hstack(rx.spinner(size="1"), rx.text("Your notes…", size="2", color="var(--gray-10)"),
                                        spacing="2", align="center"),
        rx.cond(s.book_notes != "", rx.box(rx.markdown(s.book_notes), font_size="14px", color="var(--gray-11)",
                                           width="100%", max_height="220px", overflow_y="auto")))
    progress = rx.vstack(
        rx.cond(b.pages > 0, rx.progress(value=b.pct, max=100, size="2", color_scheme="blue", width="100%")),
        rx.hstack(
            rx.text("Page", size="2", color="var(--gray-10)"),
            rx.input(value=s.page_input, on_change=s.set_page_input, placeholder=rx.cond(b.page > 0, b.page.to_string(),
                                                                                         "e.g. 40"),
                     type="number", size="2", width="90px"),
            rx.cond(b.pages > 0, rx.text("of " + b.pages.to_string(), size="2", color="var(--gray-10)")),
            rx.button("Save page", size="2", variant="soft", on_click=s.save_page, loading=s.saving),
            rx.spacer(), rx.text(b.since, size="1", color="var(--gray-9)"),
            align="center", spacing="2", width="100%"),
        spacing="2", width="100%", display=rx.cond((b.status == "Reading") | (b.status == "Want to read"), "flex",
                                                   "none"))
    return rx.dialog.root(rx.dialog.content(
        rx.hstack(
            rx.box(cover(b, "170px"), width="170px", flex_shrink="0"),
            rx.vstack(
                rx.vstack(rx.dialog.title(b.title, size="6", margin="0"),
                          rx.text(b.author + rx.cond(b.year_text != "", " · " + b.year_text, ""), size="2",
                                  color="var(--gray-11)"), spacing="1"),
                rx.segmented_control.root(*[rx.segmented_control.item(x, value=x) for x in STATUSES],
                                          value=b.status, on_change=s.set_status, size="1"),
                progress,
                rx.hstack(rx.text("Verdict", size="2", color="var(--gray-10)"),
                          rx.segmented_control.root(*[rx.segmented_control.item(label, value=v)
                                                      for v, label in VERDICTS],
                                                    value=b.verdict_raw, on_change=s.set_verdict, size="1"),
                          align="center", spacing="3"),
                rx.vstack(fact("Started", b.started_text), fact("Finished", b.finished_text),
                          fact("Pages", rx.cond(b.pages > 0, b.pages.to_string(), "")),
                          fact("Category", b.category), fact("Language", b.language), fact("Subjects", b.subjects),
                          fact("ISBN", b.isbn), spacing="2", width="100%"),
                rx.cond(b.why != "", rx.box(rx.text(b.why, size="2", style={"white-space": "pre-wrap"}),
                                            padding="10px 12px", border_left=f"2px solid {BLUE}", width="100%")),
                isbn_section(),
                notes,
                rx.hstack(
                    rx.cond(b.url != "", rx.link(rx.hstack(rx.icon("external-link", size=13),
                                                           rx.text("Open in Notion", size="2"), spacing="1",
                                                           align="center"),
                                                 href=b.url, is_external=True, color="var(--gray-11)",
                                                 underline="none")),
                    rx.spacer(), delete_button("Books", b.id, b.title), rx.dialog.close(rx.button("Close", size="2", variant="soft", color_scheme="gray")),
                    width="100%", align="center", padding_top="6px"),
                spacing="4", flex="1", min_width="0"),
            align="start", spacing="5", width="100%", class_name="pa-split"),
        max_width="720px", background=C["box"]),
        open=s.book_open, on_open_change=s.set_book_open)


# ── adding a book ───────────────────────────────────────────────────────

def add_window() -> rx.Component:
    s = BooksState
    return rx.dialog.root(rx.dialog.content(
        rx.dialog.title("Add a book", size="4"),
        rx.text("Type the ISBN from the back of the book, or scan its barcode.", size="2", color="var(--gray-11)"),
        rx.hstack(
            rx.input(placeholder="978…", value=s.add_isbn, on_change=s.set_add_isbn, id="pa-isbn", size="3",
                     width="200px", auto_focus=True),
            rx.button("Look up", id="pa-isbn-go", size="3", variant="soft", on_click=s.look_up("add"),
                      loading=s.looking),
            spacing="2", align="center", padding_top="12px"),
        rx.box(scan_buttons("pa-isbn"), padding_top="8px"),
        rx.cond(s.look_note != "", rx.text(s.look_note, size="2", color=C["amber"], padding_top="10px")),
        rx.cond(s.found.isbn != "", rx.vstack(
            found_card(s.found, rx.fragment()),
            rx.hstack(rx.text("Put it in", size="2", color="var(--gray-10)"),
                      rx.segmented_control.root(*[rx.segmented_control.item(x, value=x) for x in STATUSES[:3]],
                                                value=s.add_status, on_change=s.set_add_status, size="1"),
                      align="center", spacing="3", display=rx.cond(s.found_in_books != "", "none", "flex")),
            spacing="3", width="100%", padding_top="14px")),
        rx.hstack(rx.spacer(), rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")),
                  rx.button(rx.cond(s.found_in_books != "", "Open it", "Add to Books"), on_click=s.add_book,
                            disabled=s.found.isbn == "", loading=s.saving),
                  width="100%", padding_top="16px", spacing="2"),
        max_width="520px", background=C["box"]),
        open=s.add_open, on_open_change=s.set_add_open)


def page_window() -> rx.Component:
    """Which book, which page? Asked after you tick your reading habit (on Habits too)."""
    s = BooksState
    return rx.dialog.root(rx.dialog.content(
        rx.dialog.title("How far did you get?", size="4"),
        rx.text("The page you reached keeps your Books progress up to date.", size="2", color="var(--gray-11)"),
        rx.vstack(
            rx.select.root(rx.select.trigger(width="100%"),
                           rx.select.content(rx.foreach(s.reading, lambda b: rx.select.item(b.title, value=b.id))),
                           value=s.page_book, on_change=s.set_page_book, size="2"),
            rx.hstack(rx.text("Page", size="2", color="var(--gray-10)"),
                      rx.input(value=s.page_input, on_change=s.set_page_input, type="number", size="2",
                               width="110px", placeholder="e.g. 120", auto_focus=True),
                      align="center", spacing="2"),
            spacing="3", width="100%", padding_top="12px"),
        rx.hstack(rx.spacer(), rx.dialog.close(rx.button("Skip", variant="soft", color_scheme="gray")),
                  rx.button("Save page", on_click=s.save_page_for, loading=s.saving),
                  width="100%", padding_top="16px", spacing="2"),
        max_width="420px", background=C["box"]),
        open=s.page_open, on_open_change=s.set_page_open)


def books() -> rx.Component:
    return frame(
        "hobbies",
        header(),
        book_window(),
        add_window(),
        page_window(),
        pick_window(),
        reading_now(),
        rx.foreach(BooksState.shelves, shelf),
        stats(),
        charts(),
        what_to_read(),
    )
