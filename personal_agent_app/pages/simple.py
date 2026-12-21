"""Home, and the tabs that haven't moved over from the terminal app yet."""
import reflex as rx

from ..layout import card, frame, page_header  # noqa: F401
from ..state import AppState
from ..theme import CONNECTION, TAB, soft

NEXT = {
    "work": "Your areas and goals, and how each is going.",
    "people": "The people in your life and when you last talked.",
    "chat": "Talking to the assistant.",
}


def shortcut(tab_id: str, text: str) -> rx.Component:
    tab = TAB[tab_id]
    return rx.link(
        card(rx.hstack(
            rx.center(rx.icon(tab.icon, size=18, color=tab.color), width="36px", height="36px",
                      border_radius="var(--radius-3)", background=soft(tab.color, "1f"), flex_shrink="0"),
            rx.vstack(rx.text(tab.label, size="3", weight="bold"),
                      rx.text(text, size="2", color="var(--gray-11)"), spacing="1"),
            rx.spacer(), rx.icon("chevron-right", size=16, color="var(--gray-9)"),
            align="center", spacing="3"),
            _hover={"border_color": tab.color}),
        href=tab.route, underline="none", color="var(--gray-12)", _hover={"color": "var(--gray-12)"},
        _focus={"color": "var(--gray-12)"},
    )


def home() -> rx.Component:
    tab = TAB["home"]
    return frame(
        "home",
        rx.hstack(
            rx.center(rx.icon(tab.icon, size=20, color=tab.color), width="40px", height="40px",
                      border_radius="var(--radius-3)", background=soft(tab.color, "1f")),
            rx.vstack(
                rx.heading(AppState.greeting, size="7", weight="bold"),
                rx.hstack(rx.box(width="8px", height="8px", border_radius="50%", background=AppState.status_color),
                          rx.text(AppState.status_sentence, size="2", color="var(--gray-11)"),
                          align="center", spacing="2"),
                spacing="1"),
            spacing="4", align="center", width="100%",
        ),
        rx.text("Ready in the new app", size="2", weight="bold", color="var(--gray-10)"),
        rx.grid(
            shortcut("habits", "Your day, a calendar, and every habit"),
            shortcut("review", "What the assistant proposed, to approve or decline"),
            shortcut("hobbies", "Your hobbies, books and films"),
            shortcut("about", "Who you are, direction, what matters, limits and preferences"),
            shortcut(CONNECTION.id, "Your server, what was fetched, and settings"),
            columns=rx.breakpoints(initial="1", md="3"), spacing="4", width="100%"),
        rx.text("Moving over from the terminal app", size="2", weight="bold", color="var(--gray-10)",
                padding_top="8px"),
        card(rx.vstack(
            *[rx.hstack(rx.icon(TAB[t].icon, size=16, color=TAB[t].color),
                        rx.text(TAB[t].label, size="2", weight="medium", width="96px"),
                        rx.text(text, size="2", color="var(--gray-11)"), align="center", spacing="3")
              for t, text in NEXT.items()],
            spacing="3"), width="100%"),
    )


def placeholder(tab_id: str):
    tab = TAB[tab_id]

    def page() -> rx.Component:
        return frame(
            tab_id,
            page_header(tab_id, "Not moved over yet"),
            card(rx.vstack(
                rx.icon(tab.icon, size=28, color=tab.color),
                rx.heading(f"{tab.label} is coming", size="5"),
                rx.text(NEXT[tab_id], size="3", color="var(--gray-11)"),
                rx.text("Until then, it's in the terminal app.", size="2", color="var(--gray-10)"),
                spacing="3", align="start"), width="100%", padding="28px"),
        )
    page.__name__ = f"{tab_id}_page"
    return page
