"""Direction (/direction): the state of the page and its windows."""
from __future__ import annotations

import dataclasses
import datetime as dt

import reflex as rx

from . import direction_data as dd, live, network_data as nd, sample, toast
from .network_state import NetworkState, _make
from .state import AppState


@dataclasses.dataclass
class Mark:
    at: str = ""
    title: str = ""
    id: str = ""


@dataclasses.dataclass
class Tick:
    label: str = ""
    at: str = ""


@dataclasses.dataclass
class Lane:
    title: str = ""
    note: str = ""
    colour: str = ""
    left: str = ""
    width: str = ""
    open: bool = False
    marks: list[Mark] = dataclasses.field(default_factory=list)
    url: str = ""
    count: int = 0


@dataclasses.dataclass
class Decision:
    id: str = ""
    name: str = ""
    url: str = ""
    exploring: bool = False
    parked: bool = False
    summary: str = ""
    leaning: str = ""
    options: list[str] = dataclasses.field(default_factory=list)
    by: str = ""
    by_label: str = ""
    away: str = ""
    late: bool = False
    soon: bool = False
    needs: list[str] = dataclasses.field(default_factory=list)
    opps: list[str] = dataclasses.field(default_factory=list)
    answer: str = ""
    on: str = ""
    again: str = ""


@dataclasses.dataclass
class Goal:
    id: str = ""
    name: str = ""
    url: str = ""
    kind: str = ""
    progress: str = ""
    label: str = ""
    colour: str = ""
    target: str = ""
    target_label: str = ""
    away: str = ""
    late: bool = False
    why: str = ""
    success: str = ""
    habits: list[str] = dataclasses.field(default_factory=list)
    priorities: list[str] = dataclasses.field(default_factory=list)


def _lane(d: dict) -> Lane:
    return _make(Lane, d, marks=[Mark(**m) for m in d["marks"]])


class DirectionState(AppState):
    sample: bool = True
    missing: bool = False
    subtitle: str = "Where to go"
    ticks: list[Tick] = []
    today_at: str = "0%"
    now: list[Lane] = []
    ways: list[Lane] = []
    goal_marks: list[Mark] = []
    open_: list[Decision] = []
    decided: list[Decision] = []
    loop: list[str] = []
    attention: list[Goal] = []
    fine: list[Goal] = []
    later: list[Goal] = []
    decided_open: bool = False
    # the windows
    q_open: bool = False
    q: Decision = Decision()
    answer: str = ""
    goal_open: bool = False
    g: Goal = Goal()
    busy: bool = False

    def _bundles(self) -> tuple[dict, dict]:
        mine = live.load_cache("direction") if live.configured() else None
        if not mine:
            return sample.direction_bundle(), sample.network_bundle()
        return mine, live.load_cache("network") or {}

    @rx.event
    def load(self):
        bundle, network = self._bundles()
        today = dt.date.today()
        self.sample = bool(bundle.get("sample"))
        self.missing = not {"Open Questions", "Goals"} <= set(bundle.get("rows") or {})
        opps = nd.opportunities(network, today)
        p = dd.paths(bundle, opps, today)
        self.ticks, self.today_at = [Tick(**t) for t in p["months"]], p["today"]
        self.now, self.ways = [_lane(x) for x in p["now"]], [_lane(x) for x in p["next"]]
        self.goal_marks = [Mark(**m) for m in p["goals"]]
        q = dd.decisions(bundle, opps, today)
        self.open_ = [_make(Decision, x) for x in q["open"]]
        self.decided = [_make(Decision, x) for x in q["decided"]]
        self.loop = q["loops"][0] if q["loops"] else []
        g = dd.goals(bundle, today)
        self.attention, self.fine, self.later = ([_make(Goal, x) for x in g[k]] for k in ("attention", "fine", "later"))
        urgent = sum(x.late or x.soon for x in self.open_)
        self.subtitle = (f"{urgent} to decide soon" if urgent else
                         f"{len(self.open_)} open {'question' if len(self.open_) == 1 else 'questions'}" if self.open_ else "Where to go")
        if self.q_open:
            self.q = next((x for x in self.open_ + self.decided if x.id == self.q.id), self.q)
        if self.goal_open:
            self.g = next((x for x in self.attention + self.fine + self.later if x.id == self.g.id), self.g)

    @rx.event
    def open_question(self, item: str):
        found = next((x for x in self.open_ + self.decided if x.id == item), None)
        if found:
            self.q, self.answer, self.q_open = found, "", True

    @rx.event
    def open_named(self, name: str):
        self.open_question(next((x.id for x in self.open_ if x.name == name), ""))

    @rx.event
    def open_goal(self, item: str):
        found = next((x for x in self.attention + self.fine + self.later if x.id == item), None)
        if found:
            self.g, self.goal_open = found, True

    @rx.event
    def set_q_open(self, value: bool):
        self.q_open = value

    @rx.event
    def set_goal_open(self, value: bool):
        self.goal_open = value

    @rx.event
    def set_answer(self, value: str):
        self.answer = value

    @rx.event
    def toggle_decided(self):
        self.decided_open = not self.decided_open

    @rx.event
    async def see_applications(self, name: str = ""):
        """To the Opportunities page, with that one open."""
        network = await self.get_state(NetworkState)
        network.view = "apply"
        self.q_open = False
        if name:
            network.open_opp_named(name)
        return rx.redirect("/network")

    @rx.event
    async def see_application(self, item: str):
        network = await self.get_state(NetworkState)
        network.view = "apply"
        network.open_opp(item)
        return rx.redirect("/network")

    # ── saving ─────────────────────────────────────────────────────────────

    async def _save(self, change: dict, reason: str) -> str:
        """Shown at once, put back if the server refuses. These are your own answers, so closing a
        decision or moving a goal's date is confirmed by pressing the button that says so."""
        before = live.load_cache("direction")
        dates = ("Decide By", "Resolved On", "Target Date", "Last Reviewed")
        live.patch_row(change["database"], change["item"],
                       {k: ({"start": v, "end": None} if k in dates and v else v) for k, v in change["properties"].items()}, "direction")
        try:
            await live.save_changes([change], reason, confirmed=True)
        except live.ServerError as err:
            if before:
                live.save_cache("direction", before)
            return str(err)[:400]
        try:
            live.save_cache("direction", (await live.fetch_all(["direction"]))["direction"])
        except live.ServerError:
            pass
        return ""

    def _can_save(self) -> bool:
        return live.configured() and not self.sample

    @rx.event(background=True)
    async def set_field(self, prop: str, value: str):
        """Which way you lean, or by when: saved when you leave them."""
        async with self:
            now = {"Current Leaning": self.q.leaning, "Decide By": self.q.by}
            value = value.strip()
            if prop not in now or value == now[prop].strip():
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            change = {"operation": "UPDATE", "database": "Open Questions", "item": self.q.id, "properties": {prop: value or None}}
            name = self.q.name
        problem = await self._save(change, f"Changed in the app: {name}")
        if problem:
            yield toast.error(problem, title="Couldn't save it")
        yield DirectionState.load

    @rx.event
    def set_date(self, prop: str, value: str, left: bool):
        if nd.typed(value, left):
            return DirectionState.set_goal(prop, value) if prop == "Target Date" else DirectionState.set_field(prop, value)

    @rx.event(background=True)
    async def free(self, name: str):
        """It doesn't have to wait for that one after all."""
        async with self:
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            left = [n for n in self.q.needs if n != name]
            self.q = dataclasses.replace(self.q, needs=left)
            change = {"operation": "UPDATE", "database": "Open Questions", "item": self.q.id, "properties": {"Depends On": left or None}}
            title = self.q.name
        problem = await self._save(change, f"Changed in the app: {title} doesn't wait for {name}")
        if problem:
            yield toast.error(problem, title="Couldn't save it")
        yield DirectionState.load

    @rx.event(background=True)
    async def decide(self):
        async with self:
            if self.busy:
                return
            if not self.answer.strip():
                yield toast.warning("Write what you decided")
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.busy, name = True, self.q.name
            change = dd.decide(self.q.id, self.answer, dt.date.today())
        problem = await self._save(change, f"Decided in the app: {name}")
        async with self:
            self.busy, self.q_open = False, bool(problem)
        yield toast.error(problem, title="Couldn't save it") if problem else toast.success("Kept under Already decided", title="Decided")
        yield DirectionState.load

    @rx.event(background=True)
    async def set_goal(self, prop: str, value: str):
        """How it's going, a new date, achieved, or (no property) just looked at."""
        async with self:
            if prop not in ("Progress", "Target Date", "Status", "") or (prop == "Target Date" and value == self.g.target):
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            change, name = dd.review_goal(self.g.id, dt.date.today(), **({prop: value or None} if prop else {})), self.g.name
            if prop == "Status":
                self.goal_open = False
        problem = await self._save(change, f"Reviewed in the app: {name}")
        yield toast.error(problem, title="Couldn't save it") if problem else toast.success("Looked at today", title=name)
        yield DirectionState.load
