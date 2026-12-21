"""/habits/<name>: old links to a habit's own page. The habit now opens on the Habits page
itself (HabitPage.open selects it and goes there)."""
import reflex as rx

from ..layout import frame


def habit_page() -> rx.Component:
    return frame("habits", rx.center(rx.spinner(size="3"), width="100%", padding="80px"))
