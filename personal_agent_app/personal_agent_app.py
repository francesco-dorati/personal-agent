"""Personal Agent: the app. Run with `uv run reflex run` (development) or via the Mac app."""
import reflex as rx

from .blueprint import PAGES
from .direction_state import DirectionState
from .network_state import NetworkState
from .pages import about
from .pages.books import books
from .pages.connection import connection
from .pages.direction import direction
from .pages.habit import habit_page
from .pages.habits import habits
from .pages.hobbies import hobbies
from .pages.movies import movies
from .pages.network import network
from .pages.opportunity import opportunity
from .pages.places import places
from .pages.review import review
from .pages.supervisor import supervisor
from .pages.simple import home
from .pages.template import template
from .state import (AboutState, AppState, BooksState, ExperiencesState, HabitPage, HabitsState, HobbiesState, MoviesState,
                    PlacesState, ReviewState)
from .guard import private_only
from .pics import with_pictures
from .theme import TAB

HEAD = [
    rx.script(src="/keys.js"), rx.script(src="/scan.js"),
    # On a phone: fill the whole screen, and "Add to Home Screen" makes it an app of its own.
    rx.el.meta(name="viewport", content="width=device-width, initial-scale=1, viewport-fit=cover"),
    rx.el.meta(name="theme-color", content="#262624"),
    rx.el.meta(name="mobile-web-app-capable", content="yes"),
    rx.el.meta(name="apple-mobile-web-app-capable", content="yes"),
    rx.el.meta(name="apple-mobile-web-app-status-bar-style", content="black-translucent"),
    rx.el.meta(name="apple-mobile-web-app-title", content="Agent"),
    rx.el.link(rel="manifest", href="/manifest.json"),
    rx.el.link(rel="apple-touch-icon", href="/icons/apple-touch-icon.png"),
]
app = rx.App(stylesheets=["/theme.css"], head_components=HEAD, api_transformer=lambda api: private_only(with_pictures(api)))
LOAD = [AppState.load, HabitsState.load, AboutState.load, HobbiesState.load, ReviewState.load, NetworkState.load, DirectionState.load]

app.add_page(home, route="/", title="Personal Agent", on_load=LOAD)
app.add_page(habits, route="/habits", title="Tracking · Personal Agent", on_load=[*LOAD, BooksState.load])
app.add_page(habit_page, route="/habits/[habit]", title="Habit · Personal Agent", on_load=[*LOAD, HabitPage.open])
app.add_page(review, route="/review", title="To review · Personal Agent", on_load=LOAD)
app.add_page(hobbies, route="/hobbies", title="Activities · Personal Agent",
             on_load=[*LOAD, BooksState.load, ExperiencesState.load, PlacesState.load])
app.add_page(movies, route="/hobbies/movies", title="Movies · Personal Agent", on_load=[*LOAD, MoviesState.load])
app.add_page(books, route="/hobbies/books", title="Books · Personal Agent", on_load=[*LOAD, BooksState.load])
app.add_page(places, route="/hobbies/places", title="Places · Personal Agent", 
             on_load=[*LOAD, PlacesState.load, ExperiencesState.load])
app.add_page(connection, route="/connection", title="Connection · Personal Agent", on_load=LOAD)
app.add_page(about.overview, route="/about", title="About me · Personal Agent", on_load=LOAD)
app.add_page(about.who, route="/about/who", title="Who I am · Personal Agent", on_load=LOAD)
for key in about.DIRECTION_KEYS:
    app.add_page(about.direction_page(key), route=f"/about/direction/{key}",
                 title=f"{key.title()} direction · Personal Agent", on_load=[*LOAD, AboutState.pick(key)])
for name, page in [("priorities", about.priorities), ("limits", about.limits),
                   ("preferences", about.preferences), ("rules", about.rules)]:
    app.add_page(page, route=f"/about/{name}", title=f"{name.title()} · Personal Agent", on_load=LOAD)
app.add_page(network, route="/network", title="Opportunities · Personal Agent", on_load=[*LOAD, NetworkState.read_pages])
app.add_page(opportunity, route="/network/[opp]", title="Application · Personal Agent", on_load=[*LOAD, NetworkState.open_page])
app.add_page(supervisor, route="/network/supervisor/[supervisor]", title="Possible supervisor · Personal Agent", on_load=[*LOAD, NetworkState.open_supervisor_route])
app.add_page(direction, route="/direction", title="Direction · Personal Agent", on_load=LOAD)
for tab_id in PAGES:            # still to build: their templates (blueprint.py)
    app.add_page(template(tab_id), route=f"/{tab_id}", title=f"{TAB[tab_id].label} · Personal Agent",
                 on_load=LOAD)
