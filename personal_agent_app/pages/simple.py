"""Home: for now, a way in to the other pages."""
import reflex as rx

from ..blueprint import PAGES
from ..layout import card, frame
from ..state import AppState
from ..theme import CONNECTION, TAB, soft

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
            shortcut("hobbies", "Films, books, hobbies, experiences and places"),
            shortcut("about", "Who you are, direction, what matters, limits and preferences"),
            shortcut(CONNECTION.id, "Your server, what was fetched, and settings"),
            columns=rx.breakpoints(initial="1", md="3"), spacing="4", width="100%"),
        rx.text("Still to build: open one to see its template", size="2", weight="bold", color="var(--gray-10)",
                padding_top="8px"),
        card(rx.vstack(
            *[rx.link(rx.hstack(rx.icon(TAB[t].icon, size=16, color=TAB[t].color),
                        rx.text(TAB[t].label, size="2", weight="medium", width="96px"),
                        rx.text(text, size="2", color="var(--gray-11)"), align="center", spacing="3"),
                      href=TAB[t].route, underline="none", color="var(--gray-12)")
              for t, text in ((k, p.question) for k, p in PAGES.items())],
            spacing="3"), width="100%"),
    )
