"""Personal Agent: the app. Run with `uv run reflex run` (development) or via the Mac app."""
import reflex as rx

from .pages.connection import connection
from .pages.habits import habits
from .pages.simple import home, placeholder
from .state import AppState, HabitsState
from .theme import TAB

app = rx.App(stylesheets=["/theme.css"])
LOAD = [AppState.load, HabitsState.load]

app.add_page(home, route="/", title="Personal Agent", on_load=LOAD)
app.add_page(habits, route="/habits", title="Habits · Personal Agent", on_load=LOAD)
app.add_page(connection, route="/connection", title="Connection · Personal Agent", on_load=LOAD)
for tab_id in ["review", "work", "hobbies", "people", "chat", "about"]:
    app.add_page(placeholder(tab_id), route=f"/{tab_id}", title=f"{TAB[tab_id].label} · Personal Agent",
                 on_load=LOAD)
