"""Connection: the server, what was fetched, and where the settings live."""
import os

import reflex as rx

from ..layout import card, card_title, frame, page_header
from ..state import AppState
from ..theme import C


def row(label: str, value, color=None) -> rx.Component:
    return rx.hstack(
        rx.text(label, size="2", color="var(--gray-10)", width="128px", flex_shrink="0"),
        rx.text(value, size="2", color="var(--gray-12)" if color is None else color, word_break="break-all"),
        align="start", width="100%", spacing="3",
    )


def details_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Connection details"),
            rx.dialog.description("Copied to the clipboard. Paste it into the chat to share what's going on. "
                                  "The token is hidden.", size="2", color="var(--gray-11)", margin_bottom="12px"),
            rx.text_area(value=AppState.details_text, read_only=True, rows="18", width="100%",
                         font_family="ui-monospace, SFMono-Regular, Menlo, monospace", font_size="12px",
                         resize="vertical"),
            rx.hstack(
                rx.spacer(),
                rx.button(rx.icon("copy", size=14), "Copy again", variant="soft", on_click=AppState.copy_details),
                rx.dialog.close(rx.button("Done")),
                spacing="3", padding_top="14px", width="100%"),
            max_width="760px", background=C["box"],
        ),
        open=AppState.details_open, on_open_change=AppState.set_details_open,
    )


def status_card() -> rx.Component:
    return card(rx.vstack(
        card_title("Status", None,
                   rx.button(rx.icon("clipboard-copy", size=14), "Copy details", size="1", variant="soft",
                             on_click=AppState.show_details, loading=AppState.details_busy)),
        row("State", AppState.status_label),
        row("Last update", AppState.fetched_label),
        rx.cond(AppState.last_error != "", row("Last problem", AppState.last_error, "var(--red-11)")),
        rx.text(AppState.status_sentence, size="2", color="var(--gray-11)", padding_top="4px"),
        spacing="3"), height="100%")


def health() -> rx.Component:
    return rx.cond(
        AppState.checking, rx.hstack(rx.spinner(size="1"), rx.text("checking…", size="2", color="var(--gray-11)")),
        rx.cond(
            AppState.checked_at == 0, rx.text("not checked yet", size="2", color="var(--gray-10)"),
            rx.cond(
                AppState.check_ok,
                rx.hstack(rx.badge("Reachable", color_scheme="grass", variant="soft", radius="full"),
                          rx.text(AppState.check_ms.to_string() + " ms · " + AppState.checked_label,
                                  size="2", color="var(--gray-11)"), align="center"),
                rx.text(AppState.check_error, size="2", color="var(--red-11)"),
            ),
        ),
    )


def server_card() -> rx.Component:
    return card(rx.vstack(
        card_title("Server", None,
                   rx.button(rx.icon("activity", size=14), "Check", size="1", variant="soft",
                             on_click=AppState.check_connection, loading=AppState.checking)),
        row("Address", AppState.server_url),
        row("Token", AppState.token_masked),
        rx.hstack(rx.text("Health", size="2", color="var(--gray-10)", width="128px", flex_shrink="0"),
                  health(), align="center", width="100%", spacing="3"),
        row("Data tool", rx.cond(AppState.checked_at == 0, "—",
                                 rx.cond(AppState.has_data_tool, "yes", "missing: update the server")),
            rx.cond(AppState.has_data_tool | (AppState.checked_at == 0), "var(--gray-12)", "var(--amber-11)")),
        row("Server", AppState.server_label),
        row("Tools", rx.cond(AppState.tool_count > 0, AppState.tool_count.to_string(), "—")),
        spacing="3"), height="100%")


def data_card() -> rx.Component:
    return card(rx.vstack(
        card_title("Data"),
        rx.cond(
            AppState.data_rows.length() > 0,
            rx.vstack(
                rx.foreach(AppState.data_rows, lambda r: row(r[0], r[1])),
                row("Pages", AppState.pages_found.to_string() + " found"),
                rx.cond(AppState.missing.length() > 0,
                        row("Not found", AppState.missing.join(", "), "var(--amber-11)")),
                rx.foreach(AppState.problems, lambda p: row("Problem", p, "var(--red-11)")),
                rx.text("Tracking uses its databases; About me's move over next.", size="2",
                        color="var(--gray-10)", padding_top="4px"),
                spacing="3", width="100%"),
            rx.text("Nothing fetched yet. The pages show sample data.", size="2", color="var(--gray-11)"),
        ),
        spacing="3"), height="100%")


def settings_card() -> rx.Component:
    return card(rx.vstack(
        card_title("Settings", None,
                   rx.button(rx.icon("file-pen-line", size=14), "Edit .env", size="1", variant="soft",
                             on_click=AppState.open_settings)),
        row("Settings file", AppState.settings_path),
        row("Saved data", AppState.cache_path),
        row("Name on Home", AppState.name),
        rx.text(os.environ.get("PA_PUBLIC_URL") and "Open to your own devices only, through Tailscale."
                or "Only this computer can open the app; it is not shared on your network.",
                size="2", color="var(--gray-10)", padding_top="4px"),
        spacing="3"), height="100%")


def connection() -> rx.Component:
    return frame(
        "connection",
        page_header(
            "connection", "Server and settings",
            rx.button(rx.icon("refresh-cw", size=15), "Refresh data", size="2",
                      on_click=AppState.refresh, loading=AppState.status == "updating"),
        ),
        rx.hstack(
            rx.box(width="9px", height="9px", border_radius="50%", background=AppState.status_color),
            rx.text(AppState.status_label, size="3", weight="bold"),
            rx.text(AppState.status_sentence, size="3", color="var(--gray-11)"),
            align="center", spacing="3",
        ),
        rx.grid(status_card(), server_card(), data_card(), settings_card(),
                columns=rx.breakpoints(initial="1", md="2"), spacing="4", width="100%"),
        details_dialog(),
        rx.text("The server is your personal-agent MCP server on the Jetson. "
                "The token never leaves this computer except to talk to it.",
                size="1", color=C["faint"]),
    )
