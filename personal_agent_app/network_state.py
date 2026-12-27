"""Opportunities (/network): the state of the page and its windows."""
from __future__ import annotations

import dataclasses
import datetime as dt
import time

import reflex as rx

from . import live, network_data as nd, sample, toast
from .state import AppState


@dataclasses.dataclass
class Todo:
    id: str = ""
    title: str = ""
    url: str = ""
    done: bool = False
    waiting: bool = False
    when: str = ""
    late: bool = False


@dataclasses.dataclass
class Ahead:
    kind: str = ""          # task | send
    id: str = ""
    title: str = ""
    about: str = ""
    date: str = ""
    when: str = ""
    away: str = ""
    late: bool = False


@dataclasses.dataclass
class Opp:
    id: str = ""
    name: str = ""
    url: str = ""
    status: str = ""
    stage: str = ""
    stage_label: str = ""
    colour: str = ""
    category: str = ""
    kind: str = ""
    kind_colour: str = ""
    org: str = ""
    org_short: str = ""
    place: str = ""
    flag: str = ""
    deadline: str = ""
    deadline_label: str = ""
    apply_by: str = ""
    date: str = ""
    date_label: str = ""
    away: str = ""
    yours: bool = False
    missed: bool = False
    late: bool = False
    soon: bool = False
    starts_label: str = ""
    applied: str = ""
    applied_on: str = ""
    fit: str = ""
    pay: str = ""
    notes: str = ""
    link: str = ""
    people: str = ""
    left: int = 0
    tasks: int = 0
    next: str = ""
    short: str = ""
    hard: str = ""
    days: int = 0
    gist: str = ""
    known: int = 0
    sent_before: int = 0
    ready: int = 0
    needed: int = 0
    missing_items: list[str] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class OppGroup:
    key: str = ""
    title: str = ""
    colour: str = ""
    opps: list[Opp] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Month:
    label: str = ""
    year: str = ""
    now: bool = False
    opps: list[Opp] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Kind:
    key: str = ""
    label: str = ""
    count: int = 0
    colour: str = ""


@dataclasses.dataclass
class Way:
    label: str = ""
    sent: int = 0
    answers: int = 0
    offers: int = 0
    width: str = ""
    part: str = ""


@dataclasses.dataclass
class Talk:
    title: str = ""
    when: str = ""
    url: str = ""


@dataclasses.dataclass
class Person:
    id: str = ""
    name: str = ""
    url: str = ""
    role: str = ""
    org: str = ""
    email: str = ""
    summary: str = ""
    initials: str = ""
    how: str = ""
    last: str = ""
    quiet: bool = False
    task: str = ""
    task_when: str = ""
    task_late: bool = False
    helps: list[str] = dataclasses.field(default_factory=list)
    talks: list[Talk] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class PeopleGroup:
    key: str = ""
    title: str = ""
    people: list[Person] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Org:
    id: str = ""
    name: str = ""
    url: str = ""
    kind: str = ""
    site: str = ""
    flag: str = ""
    place: str = ""
    open: int = 0
    sent: int = 0
    history: str = ""
    won: bool = False
    people: list[str] = dataclasses.field(default_factory=list)
    opps: list[Opp] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class OrgGroup:
    key: str = ""
    title: str = ""
    orgs: list[Org] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Fact:
    label: str = ""
    value: str = ""
    url: str = ""


@dataclasses.dataclass
class Link:
    label: str = ""
    url: str = ""
    site: str = ""


@dataclasses.dataclass
class Check:
    text: str = ""
    done: bool = False
    url: str = ""
    exact: str = ""                      # its words in Notion, to find it there


@dataclasses.dataclass
class CheckList:
    title: str = ""
    lines: list[Check] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Part:
    title: str = ""
    text: str = ""
    long: bool = False
    start: str = ""
    url: str = ""


def _make(kind, d: dict, **extra):
    names = {f.name for f in dataclasses.fields(kind)}
    return kind(**{k: v for k, v in {**d, **extra}.items() if k in names})


class NetworkState(AppState):
    sample: bool = True
    missing: bool = False
    subtitle: str = "What to apply to"
    view: str = "apply"                  # apply | people | orgs
    # the top
    items: list[Ahead] = []
    missed: list[Opp] = []
    undated: list[Opp] = []            # the nearest few
    undated_count: int = 0
    # applications
    open_count: int = 0
    to_apply: int = 0
    kinds: list[Kind] = []
    kind: str = ""
    stages: list[OppGroup] = []
    months: list[Month] = []
    sent: int = 0
    answers: int = 0
    offers: int = 0
    ways: list[Way] = []
    # people and organizations
    people_groups: list[PeopleGroup] = []
    people_count: int = 0
    to_write: int = 0
    org_groups: list[OrgGroup] = []
    org_count: int = 0
    org_names: list[str] = []
    watching_open: bool = False
    # an application's own page (/network/<id>)
    opp_open: bool = False
    reading: bool = False                # its text is being fetched
    _reading_at: float = 0.0
    facts: list[Fact] = []
    checks: list[CheckList] = []
    parts: list[Part] = []
    links: list[Link] = []
    editing: bool = False                # the Modify form
    e: dict[str, str] = {}
    countries: list[str] = []
    writing: bool = False                # the box that adds text to its page
    more: str = ""
    open_parts: list[str] = []
    near: list[Person] = []
    before: list[Opp] = []
    before_sent: int = 0
    o_talks: list[Talk] = []
    o_questions: list[str] = []
    # the windows
    o: Opp = Opp()
    todo: list[Todo] = []
    person_open: bool = False
    p: Person = Person()
    p_todo: list[Todo] = []
    org_open: bool = False
    g: Org = Org()
    new_task: str = ""
    new_due: str = ""
    busy: bool = False
    # the form
    form_open: bool = False
    f_name: str = ""
    f_category: str = "MPHIL"
    f_org: str = ""
    f_deadline: str = ""
    f_apply_by: str = ""
    f_link: str = ""
    f_notes: str = ""

    def _bundle(self) -> dict:
        return (live.load_cache("network") if live.configured() else None) or sample.network_bundle()

    def _texts(self) -> dict:
        """The Notion page of each open application: {id: {edited, text}}."""
        if self._bundle().get("sample"):
            return sample.network_texts()
        # (a text from a server that dropped the links is shown, and read again)
        return {k: v if v.get("links") else {**v, "edited": ""} for k, v in (live.load_cache("network-pages") or {}).items()}

    @rx.event
    def load(self):
        bundle, today = self._bundle(), dt.date.today()
        self.sample = bool(bundle.get("sample"))
        self.missing = "Opportunities" not in (bundle.get("rows") or {})
        texts = self._texts()
        opps = nd.opportunities(bundle, today, texts)
        live_ones = [o for o in opps if o["stage"]]
        top = nd.ahead(bundle, today)
        self.items = [Ahead(**x) for x in top["items"]]
        self.missed = [_make(Opp, o) for o in top["missed"]]
        self.undated = [_make(Opp, o) for o in top["undated"][:4]]
        self.undated_count = len(top["undated"])
        self.open_count, self.to_apply = len(live_ones), sum(o["stage"] == "to-apply" for o in live_ones)
        self.subtitle = f"{self.to_apply} to apply" if self.to_apply else f"{self.open_count} open"
        self.kinds = [Kind(**k) for k in nd.categories(opps)]
        if self.kind not in {k.key for k in self.kinds}:
            self.kind = ""
        self._fill(opps, today)
        past = nd.past(opps)
        self.sent, self.answers, self.offers, self.ways = past["sent"], past["answers"], past["offers"], [Way(**w) for w in past["ways"]]
        people = nd.people(bundle, today)
        self.people_groups = [PeopleGroup(key=g["key"], title=g["title"], people=[
            _make(Person, p, talks=[Talk(**t) for t in p["talks"][:12]]) for p in g["people"]]) for g in people]
        self.people_count = sum(len(g["people"]) for g in people)
        self.to_write = sum(len(g["people"]) for g in people if g["key"] == "write")
        orgs = nd.organizations(bundle, today)
        self.org_groups = [OrgGroup(key=g["key"], title=g["title"], orgs=[
            _make(Org, x, opps=[_make(Opp, o) for o in x["opps"]]) for x in g["orgs"]]) for g in orgs]
        self.org_count = sum(len(g["orgs"]) for g in orgs)
        self.org_names = sorted((x["name"] for g in orgs for x in g["orgs"]), key=str.lower)
        # what's open stays open, with the new data
        if self.opp_open:
            self._show_opp(self.o.id, opps, bundle)
        if self.person_open:
            self._show_person(self.p.id, bundle)
        if self.org_open:
            self.g = next((x for g in self.org_groups for x in g.orgs if x.id == self.g.id), self.g)

    def _fill(self, opps: list[dict], today: dt.date):
        self.stages = [OppGroup(key=g["key"], title=g["title"], colour=g["colour"], opps=[_make(Opp, o) for o in g["opps"]])
                       for g in nd.groups(opps, self.kind)]
        mine = [o for o in opps if o["stage"] and self.kind in ("", o["category"])]
        self.months = [Month(label=m["label"], year=m["year"], now=m["now"], opps=[_make(Opp, o) for o in m["opps"]])
                       for m in nd.road(mine, today)]

    @rx.event
    def show(self, view: str):
        self.view = view

    @rx.event
    def pick_kind(self, key: str):
        self.kind = "" if key == self.kind else key
        today = dt.date.today()
        self._fill(nd.opportunities(self._bundle(), today, self._texts()), today)

    # ── the windows ────────────────────────────────────────────────────────

    def _show_opp(self, item: str, opps: list[dict], bundle: dict) -> bool:
        found = next((o for o in opps if o["id"] == item), None)
        if found is None:
            self.opp_open = False
            return False
        self.o = _make(Opp, found)
        self.o_questions = found["questions"]
        texts = self._texts()
        more = nd.about(bundle, found, (texts.get(item) or {}).get("text") or "", dt.date.today())
        self.facts = [Fact(**f) for f in more["page"]["facts"]]
        self.checks = [CheckList(title=c["title"], lines=[Check(**x) for x in c["items"]]) for c in more["page"]["checks"]]
        self.parts = [Part(**x) for x in more["page"]["sections"]]
        self.links = [Link(**x) for x in more["page"]["links"]]
        self.near = [_make(Person, p, talks=[]) for p in more["people"]]
        self.before, self.before_sent = [_make(Opp, x) for x in more["before"]], sum(bool(x["applied_on"]) for x in more["before"])
        self.o_talks = [Talk(**t) for t in more["talks"]]
        self.reading = self._can_read() and item not in texts
        self.todo = [_make(Todo, t, title=t["title"].removesuffix(": " + found["name"])) for t in nd.tasks(bundle, dt.date.today()) if found["name"] in t["opps"]]
        return True

    def _show_person(self, item: str, bundle: dict) -> bool:
        found = next((p for g in self.people_groups for p in g.people if p.id == item), None)
        if found is None:
            self.person_open = False
            return False
        self.p = found
        self.p_todo = [_make(Todo, t) for t in nd.tasks(bundle, dt.date.today()) if found.name in t["people"]]
        return True

    @rx.event
    def open_opp(self, item: str):
        self.new_task, self.new_due = "", ""
        self.person_open = self.org_open = False
        return rx.redirect(f"/network/{item}")

    @rx.event
    def open_page(self):
        """/network/<id> was opened."""
        item, bundle = str(self.router.page.params.get("opp", "") or ""), self._bundle()
        if item != self.o.id:
            self.open_parts, self.new_task, self.new_due, self.more = [], "", "", ""
            self.writing = self.editing = False
        self.person_open = self.org_open = False
        self.opp_open = self._show_opp(item, nd.opportunities(bundle, texts=self._texts()), bundle)
        return NetworkState.read_pages if self.opp_open else rx.redirect("/network")

    @rx.event
    def toggle_part(self, title: str):
        self.open_parts = [x for x in self.open_parts if x != title] if title in self.open_parts else [*self.open_parts, title]

    @rx.event
    def toggle_watching(self):
        self.watching_open = not self.watching_open

    def _can_read(self) -> bool:
        return live.configured() and not self._bundle().get("sample")

    @rx.event(background=True)
    async def read_pages(self):
        """The text of the open applications' pages, only the ones changed since last time; the one you're looking at first."""
        async with self:
            if not self._can_read() or (time.time() - self._reading_at < 90 and not (self.opp_open and self.reading)):
                return
            self._reading_at = time.time()
            first, texts = self.o.id if self.opp_open else "", self._texts()
            todo = [(o["id"], o["edited"]) for o in nd.opportunities(self._bundle())
                    if (o["stage"] or o["id"] == first) and (texts.get(o["id"]) or {}).get("edited") != o["edited"]]
        todo.sort(key=lambda x: x[0] != first)
        for item, edited in todo:
            try:
                page = await live.fetch_item(item)
            except live.ServerError:
                break
            texts = live.load_cache("network-pages") or {}
            # Notion's times are whole minutes: a page edited just now is read again next time
            fresh = edited >= time.strftime("%Y-%m-%dT%H:%M", time.gmtime(time.time() - 180))
            texts[item] = {"edited": "" if fresh else edited, "text": (page or {}).get("content") or "", "links": bool((page or {}).get("links"))}
            live.save_cache("network-pages", texts)
            if item == first:
                yield NetworkState.load
        async with self:
            self._reading_at, self.reading = 0.0, False
        if todo:
            yield NetworkState.load

    @rx.event
    def open_opp_named(self, name: str):
        item = next((o["id"] for o in nd.opportunities(self._bundle()) if o["name"] == name), "")
        if item:
            return self.open_opp(item)

    @rx.event
    def open_person(self, item: str):
        self.new_task = self.new_due = ""
        if self._show_person(item, self._bundle()):
            self.org_open = False
            self.person_open = True

    @rx.event
    def open_person_named(self, name: str):
        item = next((p.id for g in self.people_groups for p in g.people if p.name == name), "")
        if item:
            self.open_person(item)

    @rx.event
    def open_item(self, kind: str, item: str):
        """A line at the top: the application itself, or what its task is for."""
        if kind == "send":
            return self.open_opp(item)
        task = next((t for t in nd.tasks(self._bundle(), dt.date.today()) if t["id"] == item), None)
        if task and task["opps"]:
            return self.open_opp_named(task["opps"][0])
        elif task and task["people"]:
            self.open_person_named(task["people"][0])

    @rx.event
    def open_org(self, item: str):
        found = next((x for g in self.org_groups for x in g.orgs if x.id == item), None)
        if found:
            self.g, self.org_open = found, True

    @rx.event
    def set_person_open(self, value: bool):
        self.person_open = value

    @rx.event
    def set_org_open(self, value: bool):
        self.org_open = value

    @rx.event
    def set_text(self, name: str, value: str):
        if name in ("new_task", "new_due", "f_name", "f_org", "f_deadline", "f_apply_by", "f_link", "f_notes", "f_category"):
            setattr(self, name, value)

    # ── saving: shown at once, put back if the server refuses ──────────────

    async def _save(self, changes: list[dict], reason: str) -> str:
        """Returns what went wrong, or ""."""
        before = live.load_cache("network")
        for c in changes:
            if c["operation"] == "UPDATE":
                values = {k: ({"start": v, "end": None} if k in ("Apply By", "Applied On", "Deadline") and v else v)
                          for k, v in c["properties"].items()}
                live.patch_row(c["database"], c["item"], values, "network")
        try:
            await live.save_changes(changes, reason)
        except live.ServerError as err:
            if before:
                live.save_cache("network", before)
            return str(err)[:400]
        try:
            live.save_cache("network", (await live.fetch_all(["network"]))["network"])
        except live.ServerError:
            pass
        return ""

    @rx.event
    def start_edit(self):
        found = next((o for o in nd.opportunities(self._bundle()) if o["id"] == self.o.id), None)
        if found:
            hobbies = live.load_cache("hobbies") if live.configured() else None
            self.countries = sorted(r.get("title") or "" for r in nd.rows(hobbies or sample.hobbies_bundle(), "Countries"))
            self.e, self.editing = nd.form(found), True

    @rx.event
    def set_e(self, name: str, value: str):
        self.e = {**self.e, name: "" if value == "none" else value}

    @rx.event
    def set_editing(self, value: bool):
        self.editing = value

    @rx.event(background=True)
    async def save_edit(self):
        async with self:
            if self.busy:
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            found = next((o for o in nd.opportunities(self._bundle()) if o["id"] == self.o.id), None)
            if found is None:
                return
            people = [r.get("title") or "" for r in nd.rows(self._bundle(), "People")]
            changes, wrong = nd.edit(found, dict(self.e), {"org": list(self.org_names), "place": list(self.countries), "people": people})
            if wrong:
                yield toast.warning(wrong)
                return
            if not changes:
                self.editing = False
                return
            self.busy = True
        problem = await self._save(changes, f"Modified in the app: {found['name']}")
        async with self:
            self.busy, self.editing = False, bool(problem)
        if problem:
            yield toast.error(problem, title="Couldn't save it")
        yield NetworkState.load

    # ── its page in Notion ─────────────────────────────────────────────────

    async def _reread(self, item: str) -> None:
        """The page as it is now, after a change to it."""
        try:
            page = await live.fetch_item(item)
        except live.ServerError:
            return
        texts = live.load_cache("network-pages") or {}
        texts[item] = {"edited": "", "text": (page or {}).get("content") or "", "links": bool((page or {}).get("links"))}
        live.save_cache("network-pages", texts)

    @rx.event(background=True)
    async def tick_box(self, exact: str, done: bool):
        """A requirement: shown at once, put back if the server refuses."""
        async with self:
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            item = self.o.id
            self.checks = [dataclasses.replace(c, lines=[dataclasses.replace(x, done=done) if x.exact == exact else x for x in c.lines]) for c in self.checks]
        try:
            await live.tick_todo(item, "Opportunities", exact, done)
        except live.ServerError as err:
            text = str(err)
            yield toast.error("Update the server on the Jetson first" if "has no `tick_todo`" in text or "Unknown tool" in text else text[:400],
                              title="Couldn't tick it")
        await self._reread(item)
        yield NetworkState.load

    @rx.event
    def toggle_writing(self):
        self.writing = not self.writing

    @rx.event
    def set_more(self, value: str):
        self.more = value

    @rx.event(background=True)
    async def add_text(self):
        """At the end of its page in Notion."""
        async with self:
            text = self.more.strip()
            if self.busy or not text:
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.busy, item, name = True, self.o.id, self.o.name
        problem = ""
        try:
            await live.save_changes([{"operation": "UPDATE", "database": "Opportunities", "item": item, "body": text}], f"Written in the app: {name}")
        except live.ServerError as err:
            problem = str(err)[:400]
        if not problem:
            await self._reread(item)
        async with self:
            self.busy = False
            if not problem:
                self.more, self.writing = "", False
        if problem:
            yield toast.error(problem, title="Couldn't add it")
        yield NetworkState.load

    def _can_save(self) -> bool:
        return live.configured() and not self.sample

    @rx.event(background=True)
    async def tick(self, item: str, done: bool = True):
        """A task, done (or not after all)."""
        async with self:
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.items = [x for x in self.items if x.id != item]
            self.todo = [dataclasses.replace(t, done=done) if t.id == item else t for t in self.todo]
            self.p_todo = [dataclasses.replace(t, done=done) if t.id == item else t for t in self.p_todo]
        problem = await self._save([{"operation": "UPDATE", "database": "Commitments", "item": item,
                                     "properties": {"Status": "DONE" if done else "OPEN"}}], "Ticked in the app")
        if problem:
            yield toast.error(problem, title="Couldn't save it")
        yield NetworkState.load

    @rx.event(background=True)
    async def move(self, stage: str):
        async with self:
            if stage in (self.o.stage, self.o.status):
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            name, change = self.o.name, nd.move(self.o.id, stage, self.o.applied_on, dt.date.today())
            self.o = dataclasses.replace(self.o, stage=stage if stage in nd.TITLE else "", status=change["properties"]["Status"])
        problem = await self._save([change], f"Moved in the app: {name}")
        if problem:
            yield toast.error(problem, title="Couldn't save it")
        yield NetworkState.load

    @rx.event(background=True)
    async def set_field(self, prop: str, value: str):
        """The day you want to send it, the deadline or the notes: saved when you leave them."""
        async with self:
            now = {"Apply By": self.o.apply_by, "Deadline": self.o.deadline, "Notes": self.o.notes}
            value = value.strip()
            if prop not in now or value == now[prop].strip():
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            item, name = self.o.id, self.o.name
        problem = await self._save([{"operation": "UPDATE", "database": "Opportunities", "item": item, "properties": {prop: value or None}}],
                                   f"Changed in the app: {name}")
        if problem:
            yield toast.error(problem, title="Couldn't save it")
        yield NetworkState.load

    @rx.event
    def set_date(self, prop: str, value: str, left: bool):
        if nd.typed(value, left):
            return NetworkState.set_field(prop, value)

    @rx.event(background=True)
    async def add_task(self, who: str = ""):
        """The task typed in a window, for that application or (`who`) that person."""
        async with self:
            title = self.new_task.strip()
            if self.busy or not title:
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.busy = True
            change = nd.new_task(title, self.new_due, "" if who else self.o.id, self.p.id if who else "")
        problem = await self._save([change], "Added in the app")
        async with self:
            self.busy = False
            if not problem:
                self.new_task = self.new_due = ""
        if problem:
            yield toast.error(problem, title="Couldn't add it")
        yield NetworkState.load

    @rx.event(background=True)
    async def add_checklist(self):
        async with self:
            if self.busy:
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            changes = nd.checklist({"id": self.o.id, "name": self.o.name, "category": self.o.category}, [t.title for t in self.todo])
            if not changes:
                return
            self.busy = True
        problem = await self._save(changes, "The usual tasks, added in the app")
        async with self:
            self.busy = False
        if problem:
            yield toast.error(problem, title="Couldn't add them")
        yield NetworkState.load

    # ── a new one ──────────────────────────────────────────────────────────

    @rx.event
    def open_form(self):
        self.f_name = self.f_org = self.f_deadline = self.f_apply_by = self.f_link = self.f_notes = ""
        self.f_category, self.form_open = self.kind or "MPHIL", True

    @rx.event
    def set_form_open(self, value: bool):
        self.form_open = value

    @rx.event(background=True)
    async def save_new(self):
        async with self:
            name = self.f_name.strip()
            if self.busy:
                return
            if not name or any(name.lower() == o["name"].lower() for o in nd.opportunities(self._bundle())):
                yield toast.warning(f"You already have {name}" if name else "Give it a name")
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.busy = True
            changes = nd.add({k: getattr(self, "f_" + k) for k in ("name", "category", "org", "deadline", "apply_by", "link", "notes")},
                             self.org_names)
        problem = await self._save(changes, f"Added in the app: {name}")
        async with self:
            self.busy, self.form_open = False, bool(problem)
        yield toast.error(problem, title="Couldn't save it") if problem else toast.success("Added to your applications", title=name)
        yield NetworkState.load
