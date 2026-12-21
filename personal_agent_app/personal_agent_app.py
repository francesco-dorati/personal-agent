"""Personal Agent: the app. Run with `uv run reflex run` (development) or via the Mac app."""
import reflex as rx

from .pages import about
from .pages.books import books
from .pages.connection import connection
from .pages.habit import habit_page
from .pages.habits import habits
from .pages.hobbies import hobbies
from .pages.movies import movies
from .pages.review import review
from .pages.simple import home, placeholder
from .state import (AboutState, AppState, BooksState, HabitPage, HabitsState, HobbiesState, MoviesState,
                    ReviewState)
from .theme import TAB

app = rx.App(stylesheets=["/theme.css"], head_components=[rx.script(src="/keys.js"), rx.script(src="/scan.js")])
LOAD = [AppState.load, HabitsState.load, AboutState.load, HobbiesState.load, ReviewState.load]

app.add_page(home, route="/", title="Personal Agent", on_load=LOAD)
app.add_page(habits, route="/habits", title="Habits · Personal Agent", on_load=[*LOAD, BooksState.load])
app.add_page(habit_page, route="/habits/[habit]", title="Habit · Personal Agent", on_load=[*LOAD, HabitPage.open])
app.add_page(review, route="/review", title="To review · Personal Agent", on_load=LOAD)
app.add_page(hobbies, route="/hobbies", title="Hobbies · Personal Agent", on_load=[*LOAD, BooksState.load])
app.add_page(movies, route="/hobbies/movies", title="Movies · Personal Agent", on_load=[*LOAD, MoviesState.load])
app.add_page(books, route="/hobbies/books", title="Books · Personal Agent", on_load=[*LOAD, BooksState.load])
app.add_page(connection, route="/connection", title="Connection · Personal Agent", on_load=LOAD)
app.add_page(about.overview, route="/about", title="About me · Personal Agent", on_load=LOAD)
app.add_page(about.who, route="/about/who", title="Who I am · Personal Agent", on_load=LOAD)
for key in about.DIRECTION_KEYS:
    app.add_page(about.direction_page(key), route=f"/about/direction/{key}",
                 title=f"{key.title()} direction · Personal Agent", on_load=[*LOAD, AboutState.pick(key)])
for name, page in [("priorities", about.priorities), ("limits", about.limits),
                   ("preferences", about.preferences), ("rules", about.rules)]:
    app.add_page(page, route=f"/about/{name}", title=f"{name.title()} · Personal Agent", on_load=LOAD)
for tab_id in ["work", "people", "chat"]:
    app.add_page(placeholder(tab_id), route=f"/{tab_id}", title=f"{TAB[tab_id].label} · Personal Agent",
                 on_load=LOAD)
