"""One "Delete it?" for everything that has a trash button."""
from __future__ import annotations

import reflex as rx

from . import delete_data, live, toast
from .direction_state import DirectionState
from .network_state import NetworkState
from .state import AppState, BooksState, ExperiencesState, HabitsState, HobbiesState, MoviesState, PlacesState


def _after(database: str, item: str) -> list:
    """Close its window, and read the pages it was in again."""
    return {"Experiences": [ExperiencesState.set_view_open(False), ExperiencesState.load, PlacesState.load, HabitsState.load],
            "Books": [BooksState.set_book_open(False), BooksState.load, HobbiesState.load],
            "Movies": [MoviesState.set_film_open(False), MoviesState.load, HobbiesState.load],
            "Goals": [DirectionState.set_goal_open(False), DirectionState.load],
            "Open Questions": [DirectionState.set_q_open(False), DirectionState.load]}.get(database, [NetworkState.was_deleted(item), NetworkState.load, DirectionState.load])


class DeleteState(AppState):
    asking: bool = False
    what: str = ""                       # "supervisor"
    name: str = ""
    note: str = ""
    extras_label: str = ""
    with_extras: bool = True
    deleting: bool = False
    _database: str = ""
    _item: str = ""
    _extras: list[str] = []

    @rx.event
    def ask(self, database: str, item: str, name: str):
        if database not in delete_data.ONE or not item:
            return None
        if not live.configured() or not live.load_cache("network"):
            return toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
        got = delete_data.about(live.load_cache("network"), database, item, name)
        self._database, self._item, self._extras, self.name = database, item, got["extras"], name
        self.what, self.note, self.extras_label, self.with_extras = delete_data.ONE[database], got["note"], got["extras_label"], True
        self.asking = True
        return None

    @rx.event
    def set_asking(self, value: bool):
        self.asking = value

    @rx.event
    def set_with_extras(self, value: bool):
        self.with_extras = value

    @rx.event(background=True)
    async def confirm(self):
        """To Notion's trash: the item, then what goes with it."""
        async with self:
            self.asking = False
            if self.deleting:
                return
            self.deleting = True
            database, item, name, what = self._database, self._item, self.name, self.what
            extras = list(self._extras) if self.with_extras else []
        other, left, problem = delete_data.WITH.get(database, ("",))[0], 0, ""
        gone = [(database, item)]
        try:
            await live.remove_item(item, database)
            for x in extras:
                try:
                    await live.remove_item(x, other)
                    gone.append((other, x))
                except live.ServerError:
                    left += 1
        except live.ServerError as err:
            problem, gone = str(err)[:400], []
        touched = [b for b, spec in live.BUNDLES.items() if {d for d, _ in gone} & set(spec.get("rows", []))]
        for b in touched:
            for d, x in gone:
                live.drop_row(d, x, b)
        async with self:
            self.deleting = False
        if problem:
            yield toast.error(problem, title=f"Couldn't delete the {what}", duration=12000)
            return
        if left:
            yield toast.warning(f"{left} of what was linked to it couldn't be deleted: it's still there", title=f"{name} deleted", duration=12000)
        else:
            yield toast.success("Restore it from Notion's trash within 30 days", title=f"{name} deleted" + (f", with {len(extras)} more" if extras else ""))
        for event in _after(database, item):
            yield event
        try:
            for b, fresh in (await live.fetch_all(touched)).items():        # (what was linked to it, without its name)
                live.save_cache(b, fresh)
        except live.ServerError:
            return
        for event in _after(database, item)[1:]:
            yield event
