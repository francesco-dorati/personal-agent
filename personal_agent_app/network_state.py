"""Opportunities (/network): the state of the page and its windows."""
from __future__ import annotations

import dataclasses
import datetime as dt
import re
import time

import reflex as rx

from . import letters_data, live, network_data as nd, page_text, papers_data as papers, sample, supervisors_data as sd, toast
from .hobbies_data import _props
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
class Pick:
    id: str = ""
    name: str = ""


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
    area: str = ""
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
    round: str = ""
    missed: bool = False
    late: bool = False
    soon: bool = False
    starts_label: str = ""
    applied: str = ""
    applied_on: str = ""
    fit: str = ""
    priority: str = ""
    intake_label: str = ""
    intake_keys: list[str] = dataclasses.field(default_factory=list)
    rank: str = ""
    rank_colour: str = ""
    effort: int = 0
    detail: str = ""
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
class Mark:
    """A date in the calendar: a round, a deadline, or the day you chose."""
    id: str = ""
    org: str = ""
    kind: str = ""
    label: str = ""
    date: str = ""
    when: str = ""
    colour: str = ""
    name: str = ""
    yours: bool = False


@dataclasses.dataclass
class Month:
    label: str = ""
    year: str = ""
    now: bool = False
    marks: list[Mark] = dataclasses.field(default_factory=list)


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
class Line:
    """A line of a list in its page. `kind`, `who`: the person, organization or application it names."""
    key: str = ""                        # "section:line", to find it again
    tick: bool = False
    done: bool = False
    text: str = ""
    label: str = ""                      # what you edit (its name, for a link)
    url: str = ""
    kind: str = ""
    who: str = ""
    sub: str = ""
    initials: str = ""


@dataclasses.dataclass
class Section:
    at: int = 0
    key: str = ""
    title: str = ""
    shape: str = ""                      # text | list | todo | people | links
    hint: str = ""
    show: str = ""
    edit: str = ""
    long: bool = False
    start: str = ""
    done: int = 0
    total: int = 0
    lines: list[Line] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Name:
    key: str = ""
    title: str = ""


def _make(kind, d: dict, **extra):
    names = {f.name for f in dataclasses.fields(kind)}
    return kind(**{k: v for k, v in {**d, **extra}.items() if k in names})


@dataclasses.dataclass
class Referee:
    id: str = ""
    name: str = ""
    initials: str = ""
    state: str = ""
    rank: str = ""
    heading: str = ""
    academic: bool = False
    role: str = ""
    org: str = ""
    summary: str = ""
    chosen: int = 0
    sent: int = 0
    could: int = 0                       # applications short of a letter this person can fill


@dataclasses.dataclass
class Letter:
    id: str = ""
    name: str = ""
    state: str = ""
    label: str = ""
    colour: str = ""


@dataclasses.dataclass
class Need:
    """An application and its letters."""
    id: str = ""
    name: str = ""
    org: str = ""
    org_short: str = ""
    kind: str = ""
    kind_colour: str = ""
    detail: str = ""
    date_label: str = ""
    soon: bool = False
    asks: str = ""
    say: str = ""
    say_colour: str = ""
    letters: list[Letter] = dataclasses.field(default_factory=list)
    free: list[Pick] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Supervisor:
    """A professor or a lab you could work with."""
    id: str = ""
    name: str = ""
    url: str = ""
    state: str = ""
    place: str = ""                      # university · department
    org: str = ""
    lab: str = ""
    match_label: str = ""
    match_colour: str = ""
    effort: int = 0
    hard_label: str = ""
    mphils: str = ""
    rank: str = ""
    rank_colour: str = ""
    works: str = ""
    why: str = ""
    openings: str = ""
    notes: str = ""
    email: str = ""
    link: str = ""
    org: str = ""
    org_short: str = ""
    priority: str = ""
    papers: int = 0
    would: str = ""                      # the average of your scores on their papers
    wrote: str = ""
    quiet: bool = False
    person: str = ""
    could_know: bool = False
    opps: list[Opp] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class University:
    """A choice of the filter of Supervisors and Papers."""
    key: str = ""
    title: str = ""
    count: int = 0


@dataclasses.dataclass
class Student:
    """Someone who works with a professor: who you can ask how it is there."""
    id: str = ""
    name: str = ""
    url: str = ""
    role: str = ""
    works: str = ""
    email: str = ""
    link: str = ""
    notes: str = ""
    state: str = ""
    wrote: str = ""
    quiet: bool = False


@dataclasses.dataclass
class SupervisorGroup:
    title: str = ""
    found: list[Supervisor] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Paper:
    """A paper of one of them, and what you think of it."""
    id: str = ""
    name: str = ""
    url: str = ""
    link: str = ""
    idea: str = ""
    work: str = ""
    label: str = ""
    colour: str = ""
    cool: int = 0
    would: int = 0
    reaction: str = ""
    prof: str = ""
    prof_id: str = ""


@dataclasses.dataclass
class PaperGroup:
    key: str = ""
    title: str = ""
    colour: str = ""
    cool: str = ""
    would: str = ""
    rated: int = 0
    total: int = 0
    priority: str = ""                   # of the professor
    papers: list[Paper] = dataclasses.field(default_factory=list)


class NetworkState(AppState):
    sample: bool = True
    missing: bool = False
    subtitle: str = "What to apply to"
    view: str = "university"             # university | jobs | programs | references
    counts: dict[str, int] = {}          # open ones in each tab, and "<tab>:apply" the ones to apply to
    intake: str = "?"                    # "?" until one is chosen: the nearest; "" all of them
    intakes: list[Kind] = []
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
    dated: bool = False                  # does the timeline have anything
    sent: int = 0
    answers: int = 0
    offers: int = 0
    ways: list[Way] = []
    # people and organizations
    people_groups: list[PeopleGroup] = []
    # reference letters
    referees: list[Referee] = []
    r_can_rank: bool = False
    needs: list[Need] = []
    o_need: Need = Need()                # of the application that's open
    r_names: list[str] = []
    r_agreed: int = 0
    r_to_ask: int = 0
    r_to_find: int = 0
    r_missing: bool = False
    # possible supervisors
    showing: str = "applications"        # in University: applications | supervisors | papers
    s_groups: list[SupervisorGroup] = []
    s_counts: dict[str, int] = {}
    s_by_org: bool = False               # grouped by university, or one list by rank
    s_sort: str = ""                     # supervisors_data.SORTS
    u_key: str = ""                      # only this university, in Supervisors and in Papers
    u_title: str = ""
    s_unis: list[University] = []
    k_unis: list[University] = []
    s_state: str = ""                    # only the ones with this status
    s_missing: bool = False
    s_open: bool = False                 # the window of one: "" for a new one
    s_id: str = ""
    s_url: str = ""
    s_form: dict[str, str] = {}
    s_opps: list[str] = []
    s_others: int = 0                    # linked applications that are closed
    s_problem: str = ""
    # the page of one (/network/supervisor/<id>)
    v: Supervisor = Supervisor()
    v_open: bool = False
    v_papers: list[Paper] = []
    v_students: list[Student] = []
    v_so_far: str = ""
    z_open: bool = False                 # the window of a student: "" for a new one
    z_id: str = ""
    z_url: str = ""
    z_form: dict[str, str] = {}
    z_problem: str = ""
    v_text: str = ""                     # its page in Notion
    v_reading: bool = False
    v_editing: bool = False
    v_draft: str = ""
    v_writing: bool = False
    # their papers
    k_missing: bool = False
    k_by: str = "direction"              # direction | professor
    k_to_rate: bool = False              # only the ones without your scores
    k_total: int = 0
    k_left: int = 0
    k_groups: list[PaperGroup] = []
    k_open: bool = False                 # the window of one: "" for a new one
    k_id: str = ""
    k_url: str = ""
    k_form: dict[str, str] = {}
    k_problem: str = ""
    k_profs: list[Pick] = []
    k_gone: Paper = Paper()              # "Delete it?"
    k_asking: bool = False
    _scores: dict[str, dict] = {}        # yours, on their way to Notion
    _scoring: bool = False
    study: list[Opp] = []                # what one can be for
    o_supervisors: list[Supervisor] = [] # of the application that's open
    p_supervises: list[Opp] = []         # what the open person could supervise
    org_groups: list[OrgGroup] = []
    org_names: list[str] = []
    watching_open: bool = False
    # an application's own page (/network/<id>)
    opp_open: bool = False
    reading: bool = False                # its text is being fetched
    _reading_at: float = 0.0
    sections: list[Section] = []
    could_have: list[Name] = []          # sections it doesn't have
    in_order: bool = True                # its page in Notion has the app's structure
    names: list[str] = []                # who and what @ can name
    line: str = ""                       # the line being edited, "section:line"
    part: int = -1                       # the section being edited as text
    p_title: str = ""
    p_text: str = ""
    writing: bool = False                # on its way to Notion
    _want: str = ""                      # the text you made, until Notion has it
    _want_for: str = ""
    _undo: list[str] = []
    can_undo: bool = False
    editing: bool = False                # the Modify form
    deleting: bool = False               # "Delete it?"
    e: dict[str, str] = {}
    countries: list[str] = []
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
    p_referee: str = ""
    org_open: bool = False
    g: Org = Org()
    new_task: str = ""
    new_due: str = ""
    # the window of a task
    task_open: bool = False
    t_id: str = ""                       # "" for a new one
    t_url: str = ""
    t_title: str = ""
    t_due: str = ""
    t_importance: str = "NORMAL"
    t_waiting: bool = False
    t_opps: list[str] = []
    t_intakes: list[Kind] = []
    t_others: int = 0                    # linked applications that are closed
    t_people: list[Pick] = []
    t_notes: str = ""
    t_reading: bool = False
    t_problem: str = ""
    _t_was: str = ""
    _t_old: dict = {}
    quick_opps: list[Opp] = []           # what it can be for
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
        top = nd.ahead(bundle, today, texts)
        self.items = [Ahead(**x) for x in top["items"]]
        self.missed = [_make(Opp, o) for o in top["missed"]]
        self.undated = [_make(Opp, o) for o in top["undated"][:4]]
        self.undated_count = len(top["undated"])
        self.quick_opps = [_make(Opp, o) for o in opps if o["stage"]]
        self.open_count, self.to_apply = len(live_ones), sum(o["stage"] == "to-apply" for o in live_ones)
        self.subtitle = f"{self.to_apply} to apply" if self.to_apply else f"{self.open_count} open"
        self.counts = {k: sum(o["area"] == a and (o["stage"] == "to-apply" or not only) for o in live_ones)
                       for a in nd.AREAS for k, only in ((a, False), (f"{a}:apply", True))}
        self._fill(opps, today)
        people = nd.people(bundle, today)
        self.people_groups = [PeopleGroup(key=g["key"], title=g["title"], people=[
            _make(Person, p, talks=[Talk(**t) for t in p["talks"][:12]]) for p in g["people"]]) for g in people]
        self._fill_letters(bundle, opps, texts)
        self.s_missing = sd.DATABASE not in (bundle.get("rows") or {})
        self.study = [_make(Opp, o) for o in opps if o["stage"] and o["area"] == "university"]
        orgs = nd.organizations(bundle, today)
        self.org_groups = [OrgGroup(key=g["key"], title=g["title"], orgs=[
            _make(Org, x, opps=[_make(Opp, o) for o in x["opps"]]) for x in g["orgs"]]) for g in orgs]
        self.org_names = sorted((x["name"] for g in orgs for x in g["orgs"]), key=str.lower)
        # what's open stays open, with the new data
        if self.opp_open:
            self._show_opp(self.o.id, opps, bundle)
        if self.v_open:
            self._show_supervisor(self.v.id)
        if self.person_open:
            self._show_person(self.p.id, bundle)
        if self.org_open:
            self.g = next((x for g in self.org_groups for x in g.orgs if x.id == self.g.id), self.g)

    def _fill(self, opps: list[dict], today: dt.date):
        opps = [o for o in opps if o["area"] == self.view]
        past = nd.past(opps)
        self.sent, self.answers, self.offers, self.ways = past["sent"], past["answers"], past["offers"], [Way(**w) for w in past["ways"]]
        if self.kind not in {k["key"] for k in nd.categories(opps)}:
            self.kind = ""
        found = nd.intakes([o for o in opps if self.kind in ("", o["category"])]) if self.view == "university" else []
        self.intakes = [Kind(**x) for x in found]
        if self.intake and self.intake not in {x["key"] for x in found} and found:
            self.intake = found[0]["key"]
        chosen = nd.for_intake(opps, self.intake if found else "", today)
        both = self.view == "university" and self.showing == "supervisors"
        everyone = sd.build(self._bundle(), opps, today)
        self.s_unis = [University(**u) for u in sd.universities(everyone)]
        self.u_title = next((u.title for u in self.s_unis if u.key == self.u_key), "")
        self.u_key = self.u_key if self.u_title else ""                      # (the last one there is gone)
        here = sd.at(everyone, self.u_key)
        self.kinds = [Kind(**k) for k in nd.categories(opps if both else chosen)]
        if both:                                                             # (here it's how many supervisors)
            self.kinds = [dataclasses.replace(k, count=sum(any(o["category"] == k.key for o in s["opps"]) for s in here)) for k in self.kinds]
        if self.kind and self.kind not in {k.key for k in self.kinds}:       # (none in this intake: it stays, at zero)
            self.kinds = [*self.kinds, Kind(key=self.kind, label=nd.CATEGORIES.get(self.kind, self.kind))]
        fit = [s for s in here if not self.kind or any(o["category"] == self.kind for o in s["opps"])]
        self.s_counts = sd.counts(fit)
        self.s_groups = [SupervisorGroup(title=g["title"], found=[self._supervisor(s) for s in g["found"]]) for g in sd.groups(sd.ordered(here, self.s_sort), self.s_state, self.kind, by_org=self.s_by_org)]
        self._fill_papers(everyone)
        self.stages = [OppGroup(key=g["key"], title=g["title"], colour=g["colour"], opps=[_make(Opp, o) for o in g["opps"]])
                       for g in nd.groups(chosen, self.kind)]
        mine = [o for o in opps if o["stage"]]                               # the timeline has all of them, whatever the filters
        self.months = [Month(label=m["label"], year=m["year"], now=m["now"], marks=[Mark(**x) for x in m["marks"]])
                       for m in nd.road(mine, today)]
        self.dated = any(m.marks for m in self.months)

    @rx.event
    def show(self, view: str):
        self.view = view
        if view in nd.AREAS:
            self.kind, self.showing = "", "applications"
            self._again()

    # ── possible supervisors ──────────────────────────────────────────────

    @staticmethod
    def _supervisor(s: dict) -> Supervisor:
        return _make(Supervisor, s, opps=[_make(Opp, o) for o in s["opps"] if o["stage"]])

    def _supervisors(self) -> list[dict]:
        bundle = self._bundle()
        return sd.build(bundle, nd.opportunities(bundle, texts=self._texts()))

    @rx.event
    def show_in_university(self, what: str):
        self.showing = what
        self._again()

    @rx.event
    def pick_state(self, state: str):
        self.s_state = state
        self._again()

    @rx.event
    def group_supervisors(self, by_org: bool):
        self.s_by_org = by_org
        self._again()

    @rx.event
    def sort_supervisors(self, by: str):
        self.s_sort = by
        self._again()

    @rx.event
    def open_supervisor_page(self, item: str):
        self.person_open = self.org_open = False
        return rx.redirect(f"/network/supervisor/{item}")

    def _show_supervisor(self, item: str) -> bool:
        found = next((s for s in self._supervisors() if s["id"] == item), None)
        self.v_open = found is not None
        if found:
            self.v = self._supervisor(found)
            self.v_papers = [_make(Paper, p) for p in papers.of(papers.build(self._bundle()), item)]
            students = sd.students(self._bundle(), found["name"])
            self.v_students, self.v_so_far = [_make(Student, s) for s in students], sd.so_far(students)
        return self.v_open

    @rx.event
    def open_supervisor_route(self):
        """/network/supervisor/<id> was opened."""
        item = str(self.router.page.params.get("supervisor", "") or "")
        self.opp_open = self.person_open = self.org_open = False
        if item != self.v.id:
            self.v_editing, self.v_text = False, ((live.load_cache("supervisor-pages") or {}).get(item) or "") if live.configured() else ""
        if not self._show_supervisor(item):
            return rx.redirect("/network")
        if self.sample:
            self.v_text = sample.SUPERVISOR_TEXT if self.v.lab else ""
            return None
        self.v_reading = True
        return NetworkState.read_supervisor

    @rx.event(background=True)
    async def read_supervisor(self):
        """What its page in Notion says."""
        async with self:
            item = self.v.id
        try:
            text = ((await live.fetch_item(item)) or {}).get("content") or ""
        except live.ServerError:
            text = None                                                     # (what was read last time stays)
        if text is not None:
            live.save_cache("supervisor-pages", {**(live.load_cache("supervisor-pages") or {}), item: text})
        async with self:
            if self.v.id == item:
                self.v_reading = False
                if text is not None and not self.v_editing:
                    self.v_text = text

    @rx.event
    def edit_supervisor_text(self, on: bool):
        self.v_editing, self.v_draft = on, self.v_text

    @rx.event
    def set_v_draft(self, text: str):
        self.v_draft = text

    @rx.event(background=True)
    async def save_supervisor_text(self):
        async with self:
            if self.v_writing:
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            item, text, was = self.v.id, self.v_draft.strip(), self.v_text
            if text == was.strip():
                self.v_editing = False
                return
            self.v_writing = True
        problem = ""
        try:
            await live.write_page(item, sd.DATABASE, text, was)
        except live.ServerError as err:
            problem = str(err)[:400]
        async with self:
            self.v_writing = False
            if not problem:
                live.save_cache("supervisor-pages", {**(live.load_cache("supervisor-pages") or {}), item: text})
                if self.v.id == item:
                    self.v_editing, self.v_text = False, text
        if problem:
            yield toast.error(problem, title="Couldn't save it")
        else:
            yield NetworkState.read_supervisor

    @rx.event(background=True)
    async def rank_supervisor(self, item: str, rank: str):
        """Your priority; the same one again takes it off."""
        async for x in self._change_supervisor(item, lambda s, _: [{"operation": "UPDATE", "database": sd.DATABASE, "item": item,
                                                                    "properties": {"Priority": None if s["priority"] == rank else rank}}], "Priority, in the app"):
            yield x

    # ── their papers ──────────────────────────────────────────────────────

    def _fill_papers(self, everyone: list[dict]):
        bundle = self._bundle()
        self.k_missing, found = papers.DATABASE not in (bundle.get("rows") or {}), papers.build(bundle)
        self.k_unis = [University(**u) for u in sd.universities(everyone, found)]
        if self.u_key:
            ids = {s["id"] for s in sd.at(everyone, self.u_key)}
            found = [p for p in found if p["prof_id"] in ids or not p["prof_id"] and self.u_key == sd.NOWHERE]
        self.k_total, self.k_left = len(found), sum(not p["would"] for p in found)
        rank = {s["id"]: s["priority"] for s in everyone}
        self.k_groups = [_make(PaperGroup, g, priority=rank.get(g["key"], ""), papers=[_make(Paper, p) for p in g["papers"]])
                         for g in papers.groups(found, self.k_by, self.k_to_rate and self.k_left > 0)]
        self.k_profs = sorted((Pick(id=s["id"], name=s["name"]) for s in everyone), key=lambda x: x.name.lower())

    @rx.event
    def pick_university(self, key: str):
        self.u_key = key
        self._again()

    @rx.event
    def group_papers(self, by: str):
        self.k_by = by
        self._again()

    @rx.event
    def only_to_rate(self):
        self.k_to_rate = not self.k_to_rate
        self._again()

    @rx.event
    def rate(self, item: str, name: str, value: int | str):
        """Your score (the same one again takes it off) or your reaction. It shows at once; `send_scores` takes it to Notion."""
        old = next((p for p in papers.build(self._bundle()) if p["id"] == item), None)
        if old is None or name not in papers.YOURS:
            return None
        value = value.strip() if isinstance(value, str) else value
        if value == old[name]:
            if name == "reaction":
                return None
            value = 0
        if not self._can_save():
            return toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
        change = {papers.YOURS[name]: value or None}
        self._scores = {**self._scores, item: {**self._scores.get(item, {}), **change}}
        live.patch_row(papers.DATABASE, item, change, "network")
        self._after_score()
        return NetworkState.send_scores

    def _after_score(self):
        self._again()
        if self.v_open:
            self._show_supervisor(self.v.id)

    @rx.event(background=True)
    async def send_scores(self):
        """One writer, that goes on until there's nothing new: you can score the next one meanwhile."""
        async with self:
            if self._scoring:
                return
            self._scoring = True
        problem = ""
        while True:
            async with self:
                todo, self._scores = {k: dict(v) for k, v in self._scores.items()}, {}          # (plain ones: the state's own can't leave it)
                if not todo or problem:
                    break
            try:
                await live.save_changes([{"operation": "UPDATE", "database": papers.DATABASE, "item": k, "properties": v} for k, v in list(todo.items())[:25]], "My scores, in the app")
            except Exception as err:                                        # (whatever it is, you hear of it, and the next score isn't stuck behind it)
                problem = str(err)[:400] or type(err).__name__
            async with self:                                                # (more than one save can hold, or new ones: the next round)
                self._scores = {**dict(list(todo.items())[25:]), **self._scores}
        try:
            fresh = (await live.fetch_all(["network"]))["network"]
        except live.ServerError:
            fresh = None
        async with self:
            self._scoring = False
            again = bool(self._scores)
            if fresh:
                live.save_cache("network", fresh)
                for k, v in self._scores.items():                           # given while it was being read
                    live.patch_row(papers.DATABASE, k, v, "network")
        if problem:
            yield toast.error(problem, title="Couldn't save your score")
        yield NetworkState.load
        if again:
            yield NetworkState.send_scores

    @rx.event
    def open_paper(self, item: str, prof: str = ""):
        """Its window; "" a new one, of this professor."""
        old = next((p for p in papers.build(self._bundle()) if p["id"] == item), None)
        if item and old is None:
            return
        self.k_id, self.k_url, self.k_problem = item, old["url"] if old else "", ""
        self.k_form = {k: old[k] for k in [*papers.FIELDS, "prof_id"]} if old else {**dict.fromkeys(papers.FIELDS, ""), "prof_id": prof}
        self.k_open = True

    @rx.event
    def set_k_open(self, value: bool):
        self.k_open = value

    @rx.event
    def set_k(self, name: str, value: str):
        if name in self.k_form:
            self.k_form, self.k_problem = {**self.k_form, name: "" if name == "direction" and value == self.k_form[name] else value}, ""

    @rx.event
    def ask_delete_paper(self, item: str):
        found = next((p for p in papers.build(self._bundle()) if p["id"] == item), None)
        if found:
            self.k_gone, self.k_asking, self.k_open = _make(Paper, found), True, False

    @rx.event
    def set_k_asking(self, value: bool):
        self.k_asking = value

    @rx.event(background=True)
    async def delete_paper(self):
        """To Notion's trash, with its scores."""
        async with self:
            self.k_asking = False
            if self.busy:
                yield toast.warning("Still saving: try again in a moment")
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.busy, item, name = True, self.k_gone.id, self.k_gone.name
            self._scores = {k: dict(v) for k, v in self._scores.items() if k != item}
        problem = ""
        try:
            await live.remove_paper(item)
            live.drop_row(papers.DATABASE, item, "network")
        except live.ServerError as err:
            problem = str(err)[:400]
            if "remove_paper" in problem and ("no `" in problem or "nknown tool" in problem):
                problem = "Update the server on the Jetson first"
        async with self:
            self.busy = False
        if problem:
            yield toast.error(problem, title="Couldn't delete it", duration=12000)
            return
        yield toast.success("Restore it from Notion's trash within 30 days", title=f"{name} deleted")
        yield NetworkState.load

    @rx.event(background=True)
    async def save_paper(self):
        async with self:
            if self.busy:
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            old = next((p for p in papers.build(self._bundle()) if p["id"] == self.k_id), None)
            changes, self.k_problem = papers.change(self.k_form, old)
            if self.k_problem:
                return
            if not changes:
                self.k_open = False
                return
            self.busy = True
        problem = await self._save(changes, "A paper, in the app")
        async with self:
            self.busy = False
            self.k_problem, self.k_open = problem, bool(problem)
        yield NetworkState.load

    @rx.event
    def open_supervisor(self, item: str):
        """Its window; "" a new one, for the application that's open."""
        old = next((s for s in self._supervisors() if s["id"] == item), None)
        if item and old is None:
            return
        self.person_open = False
        self.s_id, self.s_url, self.s_problem = item, old["url"] if old else "", ""
        here = self.o if self.opp_open else Opp()
        self.s_form = {k: old[k] for k in [*sd.FIELDS, "org"]} if old else {**dict.fromkeys(sd.FIELDS, ""), "state": "FOUND", "org": here.org.split(", ")[0] or (self.u_key if self.showing == "supervisors" and not self.opp_open and self.u_key != sd.NOWHERE else "")}
        self.s_opps = [o["id"] for o in old["opps"]] if old else [here.id] if here.id else []
        self.s_others = len(set(self.s_opps) - {o.id for o in self.study})
        self.s_open = True

    @rx.event
    def set_s_open(self, value: bool):
        self.s_open = value

    @rx.event
    def set_s(self, name: str, value: str):
        if name in self.s_form:
            self.s_form = {**self.s_form, name: "" if name in sd.CHOICES and value == self.s_form[name] else value}
            self.s_problem = ""

    @rx.event
    def toggle_s_opp(self, item: str):
        self.s_opps = [x for x in self.s_opps if x != item] if item in self.s_opps else [*self.s_opps, item]

    @rx.event(background=True)
    async def save_supervisor(self):
        async with self:
            if self.busy:
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            old = next((s for s in self._supervisors() if s["id"] == self.s_id), None)
            orgs = {r.get("title") or "": nd._key(r) for r in nd.rows(self._bundle(), "Organizations")}
            changes, self.s_problem = sd.change({**self.s_form, "opps": list(self.s_opps)}, old, orgs)
            if self.s_problem:
                return
            if not changes:
                self.s_open = False
                return
            self.busy = True
        problem = await self._save(changes, "A possible supervisor, in the app")
        async with self:
            self.busy = False
            self.s_problem = problem
            self.s_open = bool(problem)
        yield NetworkState.load

    async def _change_supervisor(self, item: str, make, reason: str):
        """make(the supervisor, your People): the changes. Yields the messages."""
        async with self:
            if self.busy:
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            found = next((s for s in [*self._supervisors(), *sd.students(self._bundle())] if s["id"] == item), None)
            if found is None:
                return
            changes, self.busy = make(found, nd.rows(self._bundle(), "People")), True
        problem = await self._save(changes, reason)
        async with self:
            self.busy = False
        if problem:
            yield toast.error(problem, title="Couldn't save it")
        yield NetworkState.load

    @rx.event(background=True)
    async def set_supervisor(self, item: str, state: str):
        async for x in self._change_supervisor(item, lambda s, _: [sd.set_state(s, state)], "Supervisor, in the app"):
            yield x

    @rx.event(background=True)
    async def wrote_today(self, item: str):
        """An email sent, to a professor or a student."""
        async for x in self._change_supervisor(item, lambda s, _: [sd.wrote_today(s)], "Email sent, in the app"):
            yield x

    @rx.event
    def open_student(self, item: str):
        """Their window; "" a new one, of the professor whose page is open."""
        old = next((s for s in sd.students(self._bundle()) if s["id"] == item), None)
        if item and old is None:
            return
        self.z_id, self.z_url, self.z_problem = item, old["url"] if old else "", ""
        self.z_form = {k: old[k] for k in sd.STUDENT} if old else {**dict.fromkeys(sd.STUDENT, ""), "state": "FOUND"}
        self.z_open = True

    @rx.event
    def set_z_open(self, value: bool):
        self.z_open = value

    @rx.event
    def set_z(self, name: str, value: str):
        if name in self.z_form:
            self.z_form, self.z_problem = {**self.z_form, name: value}, ""

    @rx.event(background=True)
    async def save_student(self):
        async with self:
            if self.busy:
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            old = next((s for s in sd.students(self._bundle()) if s["id"] == self.z_id), None)
            changes, self.z_problem = sd.change_student(dict(self.z_form), old, self.v.id)
            if self.z_problem:
                return
            if not changes:
                self.z_open = False
                return
            self.busy = True
        problem = await self._save(changes, "A student of a possible supervisor, in the app")
        async with self:
            self.busy = False
            self.z_problem, self.z_open = problem, bool(problem)
        yield NetworkState.load

    @rx.event(background=True)
    async def supervisor_to_people(self, item: str):
        """They answered: they're in your People from now on."""
        async for x in self._change_supervisor(item, sd.into_people, "They replied: into People, in the app"):
            yield x

    @rx.event(background=True)
    async def line_to_supervisor(self, key: str):
        """A name written under "People to contact", into Supervisors (or the one you have there, for this application too)."""
        async with self:
            line = next((r for x in self.sections for r in x.lines if r.key == key), None)
            if self.busy or line is None:
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            name, _, rest = line.text.partition(":")
            name = re.split(r"\s*(?:,|\(|\s[-–—·]\s)", name)[0].strip()
            old = next((s for s in self._supervisors() if sd.plain(s["name"]) == sd.plain(name)), None)
            here = self.o
            change = {"operation": "UPDATE", "database": sd.DATABASE, "item": old["id"], "properties": {"Opportunities": [*(o["id"] for o in old["opps"]), here.id]}} if old else \
                {"operation": "CREATE", "database": sd.DATABASE, "properties": {k: v for k, v in {
                    "Name": name, "Status": "FOUND", "Works On": rest.strip(), "Website": line.url if line.url.startswith("http") else "",
                    "Organization": here.org.split(", ")[:1] if here.org else "", "Opportunities": [here.id]}.items() if v}}
            self.busy = True
        problem = await self._save([change], f"A possible supervisor for {here.name}")
        async with self:
            self.busy = False
        if problem:
            yield toast.error(problem, title="Couldn't add them")
        yield NetworkState.load

    # ── reference letters ─────────────────────────────────────────────────

    def _fill_letters(self, bundle: dict, opps: list[dict], texts: dict):
        self.r_missing = letters_data.DATABASE not in (bundle.get("rows") or {})
        found = letters_data.build(bundle, opps, texts)
        able = [p for p in found["people"] if p["state"] != "DECLINED"]
        self.referees = [_make(Referee, p, could=len(letters_data.could_use(found, p))) for p in found["people"]]
        self.needs = [_make(Need, o, letters=[_make(Letter, x) for x in o["letters"]],
                            free=[Pick(id=p["id"], name=p["name"]) for p in able if all(x["person"] != p["id"] for x in o["letters"])]) for o in found["needs"]]
        self.r_can_rank = found["can_rank"]
        self.r_names, self.r_agreed, self.r_to_ask, self.r_to_find = found["names"], found["agreed"], found["to_ask"], found["missing"]

    def _letters(self) -> dict:
        bundle, texts = self._bundle(), self._texts()
        return letters_data.build(bundle, nd.opportunities(bundle, texts=texts), texts)

    async def _change_letters(self, make, reason: str):
        """make(): the changes, from the data as it is now. Yields the messages."""
        async with self:
            if self.busy:
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            changes = make(self._letters())
            if not changes:
                return
            self.busy = True
        problem = await self._save(changes, reason)
        async with self:
            self.busy = False
        if problem:
            yield toast.error(problem, title="Couldn't save it")
        yield NetworkState.load

    @rx.event(background=True)
    async def set_referee(self, person: str, state: str):
        async for x in self._change_letters(lambda _: [{"operation": "UPDATE", "database": "People", "item": person, "properties": {"Referee": state or None}}], "Referee, in the app"):
            yield x

    @rx.event(background=True)
    async def rank_referee(self, person: str, rank: str):
        async for x in self._change_letters(lambda _: [{"operation": "UPDATE", "database": "People", "item": person, "properties": {"Referee Rank": rank or None}}], "Who to ask first, in the app"):
            yield x

    @rx.event(background=True)
    async def add_referee(self, form: dict):
        def make(found):
            change = letters_data.new_referee(found, str(form.get("name") or ""), bool(form.get("academic")))
            return [change] if change else []
        async for x in self._change_letters(make, "Added as a referee in the app"):
            yield x

    @rx.event(background=True)
    async def set_letter(self, letter: str, state: str):
        async for x in self._change_letters(lambda _: [{"operation": "UPDATE", "database": letters_data.DATABASE, "item": letter, "properties": {"Status": state}}], "Letter, in the app"):
            yield x

    @rx.event(background=True)
    async def choose_referee(self, person: str, opp: str):
        def make(found):
            who = next((p for p in found["people"] if p["id"] == person), None)
            return letters_data.choose(found, who, [o for o in found["needs"] if o["id"] == opp]) if who else []
        async for x in self._change_letters(make, "Chosen for a letter in the app"):
            yield x

    @rx.event(background=True)
    async def use_for_all(self, person: str):
        def make(found):
            who = next((p for p in found["people"] if p["id"] == person), None)
            return letters_data.choose(found, who, letters_data.could_use(found, who)) if who else []
        async for x in self._change_letters(make, "Chosen for the applications that need a letter, in the app"):
            yield x

    @rx.event
    def pick_intake(self, key: str):
        self.intake = key
        self._again()

    def _again(self):
        today = dt.date.today()
        self._fill(nd.opportunities(self._bundle(), today, self._texts()), today)

    @rx.event
    def pick_kind(self, key: str):
        self.kind = "" if key == self.kind else key
        self._again()

    # ── the windows ────────────────────────────────────────────────────────

    def _show_opp(self, item: str, opps: list[dict], bundle: dict) -> bool:
        found = next((o for o in opps if o["id"] == item), None)
        if found is None:
            self.opp_open = False
            return False
        self.o = _make(Opp, found)
        self.o_questions = found["questions"]
        self.o_need = next((x for x in self.needs if x.id == item), Need())
        texts = self._texts()
        self.o_supervisors = [self._supervisor(s) for s in sd.of(sd.build(bundle, opps), item)]
        more = nd.about(bundle, found, self._page_now(item), dt.date.today())
        self._draw(more["sections"], self._page_now(item))
        self.names = sorted({x["name"] for x in nd.pages(bundle) if x["name"]}, key=str.lower)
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
        self.p_referee = next((x.state for x in self.referees if x.id == item), "")
        self.p_todo = [_make(Todo, t) for t in nd.tasks(bundle, dt.date.today()) if found.name in t["people"]]
        self.p_supervises = [_make(Opp, o) for s in self._supervisors() if s["person"] == item for o in s["opps"] if o["stage"]]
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
            self.open_parts, self.new_task, self.new_due = [], "", ""
            self.editing, self.line, self.part, self._undo, self.can_undo = False, "", -1, [], False
            self.deleting = False
        self.person_open = self.org_open = self.v_open = False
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
        """A line at the top: the application itself, or the task."""
        return self.open_opp(item) if kind == "send" else self.open_task(item)

    @rx.event
    def open_org(self, item: str):
        found = next((x for g in self.org_groups for x in g.orgs if x.id == item), None)
        if found:
            self.g, self.org_open = found, True

    @rx.event
    def open_org_named(self, names: str):
        """The organization of an application or a supervisor (the first one, of more)."""
        found = next((x for g in self.org_groups for x in g.orgs if x.name in names.split(", ")), None)
        return self.open_org(found.id) if found else None

    @rx.event
    def was_deleted(self, item: str):
        """Something was deleted: close its window, and leave its page."""
        self.person_open = self.person_open and self.p.id != item
        self.org_open = self.org_open and self.g.id != item
        self.task_open = self.task_open and self.t_id != item
        self.s_open = self.s_open and self.s_id != item
        self.z_open = self.z_open and self.z_id != item
        if self.v_open and self.v.id == item:
            self.v_open = False
            return rx.redirect("/network")
        return None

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
                values = {k: ({"start": v, "end": None} if k in ("Apply By", "Applied On", "Deadline", "Due", "Last Contact") and v else v)
                          for k, v in c["properties"].items() if not (c["database"] in ("Commitments", letters_data.DATABASE, sd.DATABASE, papers.DATABASE) and isinstance(v, list))}      # (IDs, where names go)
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
    def set_deleting(self, value: bool):
        self.deleting = value

    @rx.event(background=True)
    async def delete(self):
        """To Notion's trash, and back to the list."""
        async with self:
            if self.busy:
                return
            self.deleting = False
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.busy = True
            item, name = self.o.id, self.o.name
        problem = ""
        try:
            await live.remove_opportunity(item)
            live.drop_row("Opportunities", item, "network")
        except live.ServerError as err:
            problem = str(err)[:400]
        async with self:
            self.busy = False
        if problem:
            yield toast.error(problem, title="Couldn't delete it", duration=12000)
            return
        yield toast.success("Restore it from Notion's trash within 30 days", title=f"{name} deleted")
        yield rx.redirect("/network")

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

    def _page_now(self, item: str) -> str:
        """Its text: what you just wrote, or what Notion had."""
        return self._want if self._want_for == item else (self._texts().get(item) or {}).get("text") or ""

    def _draw(self, found: list[dict], text: str):
        them = [{"name": s.name} for s in self.o_supervisors]                # they have their own place above
        found = [{**x, "rows": [r for r in x["rows"] if not sd.named_in(r["text"], them)]} if x["key"] == "people" else x for x in found]
        self.sections = [_make(Section, x, done=sum(r["done"] for r in x["rows"]), total=sum(r["tick"] for r in x["rows"]),
                               lines=[_make(Line, r, key=f"{x['at']}:{r['at']}") for r in x["rows"]]) for x in found]
        self.could_have, self.in_order = [Name(**x) for x in page_text.missing(text)], page_text.tidy(text)

    def _set_page(self, text: str, keep: bool = True):
        """Show the new text now; `write_page` takes it to Notion."""
        item, before = self.o.id, self._page_now(self.o.id)
        if text == before:
            return None
        if not self._can_save():
            return toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
        if item not in self._texts():
            return toast.warning("Its page hasn't been read yet: try again in a moment")
        if self._want_for and self._want_for != item:
            return toast.warning("Still saving the other page: try again in a moment")
        if keep:
            self._undo, self.can_undo = [*self._undo[-19:], before], True
        self._want, self._want_for = text, item
        self._draw(nd.sections(self._bundle(), text), text)
        return NetworkState.write_page

    @rx.event(background=True)
    async def write_page(self):
        """What you changed, to Notion: one writer, that goes on until there's nothing new to write."""
        async with self:
            if self.writing or not self._want_for:
                return
            self.writing, item = True, self._want_for
        problem = ""
        while not problem:
            async with self:
                saved = self._texts().get(item) or {}
                text, was = self._want, saved.get("text") or ""
                if text == was:
                    break
            if not saved.get("links"):
                problem = "Update the server on the Jetson first"          # an old one drops the links: they'd be lost
                break
            try:
                await live.write_page(item, "Opportunities", text, was)
            except live.ServerError as err:
                problem = str(err)
                if "write_page" in problem and ("no `" in problem or "nknown tool" in problem):
                    problem = "Update the server on the Jetson first"
            if not await self._reread(item) and not problem:
                problem = "It was saved, but the page couldn't be read again: refresh"
            async with self:
                if self._want == text:                                      # nothing new meanwhile: as Notion has it
                    break
        async with self:
            if problem and self._want_for == item:
                self._undo, self.can_undo = [], False
                if self.p_text and self.part < 0:
                    problem += " Your text is still in the box."
                    self.part = next((x.at for x in self.sections if x.title == self.p_title), -1)
            elif not problem and self.part < 0:
                self.p_text = ""
            self.writing, self._want, self._want_for = False, "", ""
        if problem:
            yield toast.error(problem[:400], title="Couldn't save the page")
        yield NetworkState.load

    async def _reread(self, item: str) -> bool:
        """The page as it is in Notion now."""
        try:
            page = await live.fetch_item(item)
        except live.ServerError:
            return False
        texts = live.load_cache("network-pages") or {}
        texts[item] = {"edited": "", "text": (page or {}).get("content") or "", "links": bool((page or {}).get("links"))}
        live.save_cache("network-pages", texts)
        return True

    def _named(self, text: str) -> str:
        return page_text.link_names(text, nd.pages(self._bundle()))

    @staticmethod
    def _place(key: str) -> tuple[int, int]:
        at, _, row = key.partition(":")
        return int(at), int(row)

    @rx.event
    def undo(self):
        if self._undo:
            before, self._undo = self._undo[-1], self._undo[:-1]
            self.can_undo, self.line, self.part = bool(self._undo), "", -1
            return self._set_page(before, keep=False)

    @rx.event
    def put_in_order(self):
        return self._set_page(page_text.organize(self._page_now(self.o.id)))

    @rx.event
    def tick_line(self, key: str, done: bool):
        return self._set_page(page_text.tick(self._page_now(self.o.id), *self._place(key), done))

    @rx.event
    def edit_line(self, key: str):
        self.line, self.part = key, -1

    @rx.event
    def save_line(self, key: str, form: dict):
        self.line = ""
        words = self._named(str(form.get("words") or ""))
        return self._set_page(page_text.set_row(self._page_now(self.o.id), *self._place(key), words, str(form.get("url") or "")))

    @rx.event
    def remove_line(self, key: str):
        self.line = ""
        return self._set_page(page_text.set_row(self._page_now(self.o.id), *self._place(key), ""))

    @rx.event
    def add_line(self, at: int, form: dict):
        words = str(form.get("words") or "").strip()
        key = next((x.key for x in self.sections if x.at == at), "")
        if key == "people" and not words.startswith("@") and "@" + words.lower() in {"@" + p["name"].lower() for p in nd.pages(self._bundle()) if p["kind"] == "person"}:
            words = "@" + words                                             # someone you have
        return self._set_page(page_text.add_row(self._page_now(self.o.id), at, self._named(words)))

    @rx.event
    def edit_part(self, at: int):
        found = next((x for x in self.sections if x.at == at), None)
        if found:
            self.part, self.line, self.p_title, self.p_text = at, "", found.title, found.edit

    @rx.event
    def stop_editing(self):
        self.part, self.line, self.p_text = -1, "", ""

    @rx.event
    def set_part(self, name: str, value: str):
        if name in ("p_title", "p_text"):
            setattr(self, name, value)

    @rx.event
    def name_in_part(self, name: str):
        """Someone, added at the end of what you're writing."""
        self.p_text = f"{self.p_text.rstrip(' ')}{' ' if self.p_text[-1:].strip() else ''}@{name} "

    @rx.event
    def save_part(self):
        at, self.part = self.part, -1
        out = self._set_page(page_text.set_section(self._page_now(self.o.id), at, self.p_title, self._named(self.p_text)))
        if out is None:
            self.p_text = ""
        return out

    @rx.event
    def remove_part(self, at: int):
        self.part, self.p_text = -1, ""
        return self._set_page(page_text.drop_section(self._page_now(self.o.id), at))

    @rx.event
    def add_part(self, name: str):
        """A section it doesn't have; a text opens to be written."""
        before = {x.title for x in self.sections}
        out = self._set_page(page_text.add_section(self._page_now(self.o.id), name))
        new = next((x for x in self.sections if x.title not in before), None)
        if new and new.shape == "text":
            self.part, self.line, self.p_title, self.p_text = new.at, "", new.title, ""
        return out

    @rx.event
    def add_own_part(self, form: dict):
        return NetworkState.add_part(str(form.get("name") or "").strip()) if str(form.get("name") or "").strip() else None

    @rx.event
    def open_named(self, kind: str, item: str):
        """Someone or something named in the text, here in the app."""
        return self.open_person(item) if kind == "person" else self.open_org(item) if kind == "org" else self.open_opp(item)

    @rx.event
    def follow(self, label: str):
        """A name inside a text: its link says who or what it is."""
        ids = {page_text.page_id(u) for t, u in page_text._LINK.findall(self._page_now(self.o.id)) if t == label}
        found = next((x for x in nd.pages(self._bundle()) if page_text.page_id(x["url"]) in ids), None)
        return NetworkState.open_named(found["kind"], found["id"]) if found else None

    @rx.event(background=True)
    async def add_person(self, key: str):
        """A name written in its page, into your People."""
        async with self:
            line = next((r for x in self.sections for r in x.lines if r.key == key), None)
            found = next((o for o in nd.opportunities(self._bundle()) if o["id"] == self.o.id), None)
            if self.busy or line is None or found is None:
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.busy, words = True, line.text
            linked = any("Opportunities" in _props(r) for r in nd.rows(self._bundle(), "People"))
            name = re.split(r"\s*(?:,|:|\(|\s[-–—·]\s)", words)[0].strip()
        problem = await self._save([nd.new_person(name, found, linked)], f"To contact for {found['name']}")
        async with self:
            self.busy = False
            if not problem and self.o.id == found["id"]:
                now = next((r for x in self.sections for r in x.lines if r.key == key and r.text == words), None)
                step = self._set_page(page_text.set_row(self._page_now(self.o.id), *self._place(key), self._named("@" + words))) if now else None
        if problem:
            yield toast.error(problem, title="Couldn't add them")
        else:
            yield toast.success("Added to your People", title=name)
            if step is not None:
                yield step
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
        """The day you want to send it, the deadline, the notes (saved when you leave them) or the priority."""
        async with self:
            now = {"Apply By": self.o.apply_by, "Deadline": self.o.deadline, "Notes": self.o.notes, "Priority": self.o.priority}
            value = value.strip()
            if prop not in now or value == now[prop].strip():
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            item, name = self.o.id, self.o.name
            if prop == "Priority":
                self.o = dataclasses.replace(self.o, priority=value)        # shown at once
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

    # ── the window of a task ───────────────────────────────────────────────

    def _task(self, form: dict):
        names = {o.id: o.name for o in self.quick_opps} | {p.id: p.name for g in self.people_groups for p in g.people}
        self.t_title, self.t_due, self.t_importance, self.t_waiting = form["title"], form["due"], form["importance"], form["waiting"]
        self.t_opps, self.t_people = form["opps"], [Pick(id=x, name=names.get(x, x)) for x in form["people"]]
        opps = nd.opportunities(self._bundle(), texts=self._texts())
        self.t_intakes = [Kind(**x) for x in nd.intakes([o for o in opps if o["stage"] == "to-apply" and o["area"] == "university"]) if x["key"] != "none"]
        open_ones = {o.id for o in self.quick_opps}
        self.t_others = sum(x not in open_ones for x in self.t_opps)
        self.t_problem = ""
        self.task_open = True

    @rx.event
    def new_task_window(self, who: str = ""):
        """who: "opp" or "person", for the one that's open; "" from the top of the page. What was typed there comes along."""
        self.t_id, self.t_url, self.t_notes, self._t_was, self.t_reading, self._t_old = "", "", "", "", False, {}
        self._task({"title": self.new_task if who else "", "due": self.new_due if who else "", "importance": "NORMAL", "waiting": False,
                    "opps": [self.o.id] if who == "opp" else [], "people": [self.p.id] if who == "person" else []})
        self.person_open = False

    @rx.event
    def open_task(self, item: str):
        form = nd.task_form(self._bundle(), item)
        if form is None:
            return None
        self.t_id, self.t_url, self.t_notes, self._t_was, self._t_old = item, form["url"], "", "", form
        self.t_reading = self._can_read()
        self._task(form)
        self.person_open = False
        return NetworkState.read_task

    @rx.event(background=True)
    async def read_task(self):
        """Its notes: the text of its page."""
        async with self:
            item = self.t_id
            if not self.t_reading:
                return
        try:
            text = ((await live.fetch_item(item)) or {}).get("content") or ""
            problem = ""
        except live.ServerError as err:
            text, problem = "", f"Couldn't read its notes: {err}"[:200]
        async with self:
            if self.t_id == item and self.t_reading:
                self.t_notes = self._t_was = text
                self.t_problem, self.t_reading = problem, bool(problem)      # (notes that weren't read can't be changed)

    def _fine(self):
        """What was wrong is being put right (but not notes that couldn't be read)."""
        if not self.t_reading:
            self.t_problem = ""

    @rx.event
    def set_task(self, name: str, value: str):
        if name in ("title", "due", "importance", "notes"):
            setattr(self, f"t_{name}", value)
            self._fine()

    @rx.event
    def set_task_open(self, value: bool):
        self.task_open = value

    @rx.event
    def toggle_waiting(self):
        self.t_waiting = not self.t_waiting

    @rx.event
    def toggle_task_opp(self, item: str):
        self.t_opps = [x for x in self.t_opps if x != item] if item in self.t_opps else [*self.t_opps, item]
        self._fine()

    @rx.event
    def pick_task_opps(self, which: str):
        """All the ones to apply to, those of one intake, or none. The closed ones it had stay."""
        open_ones = {o.id for o in self.quick_opps}
        chosen = [o.id for o in self.quick_opps if o.stage == "to-apply" and (which == "all" or which in o.intake_keys)] if which else []
        self.t_opps = [x for x in self.t_opps if x not in open_ones] + chosen
        self._fine()

    @rx.event
    def add_task_person(self, item: str):
        found = next((p for g in self.people_groups for p in g.people if p.id == item), None)
        if found and item not in {x.id for x in self.t_people}:
            self.t_people = [*self.t_people, Pick(id=found.id, name=found.name)]
            self._fine()

    @rx.event
    def drop_task_person(self, item: str):
        self.t_people = [x for x in self.t_people if x.id != item]

    @rx.event(background=True)
    async def save_task(self):
        async with self:
            if self.busy:
                return
            new = {"title": self.t_title, "due": self.t_due, "importance": self.t_importance, "waiting": self.t_waiting,
                   "opps": list(self.t_opps), "people": [x.id for x in self.t_people]}
            item, notes, was = self.t_id, self.t_notes, self._t_was
            change, self.t_problem = nd.task_change(new, dict(self._t_old) if item else None, item, notes)
            rewrite = bool(item) and not self.t_reading and notes.strip() != was.strip()
            if self.t_problem:
                return
            if not change and not rewrite:
                self.task_open = False
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.busy = True
        problem = await self._save([change], f"{'Changed' if item else 'Added'} in the app: {new['title'].strip()}") if change else ""
        if not problem and rewrite:
            try:
                await live.write_page(item, "Commitments", notes.strip(), was)
            except live.ServerError as err:
                problem = f"The rest is saved, the notes aren't: {err}"[:300]
        async with self:
            self.busy = False
            self.t_problem = problem
            if not problem:
                self.task_open, self.new_task, self.new_due = False, "", ""
        if not problem:
            far = new["due"] > (dt.date.today() + dt.timedelta(days=nd.DAYS)).isoformat()
            yield toast.success("It's in To do from 30 days before; until then on the page of what it's for" if far else "Saved in Notion",
                                title="Changed" if item else "Added")
        yield NetworkState.load

    @rx.event(background=True)
    async def drop_task(self):
        """Not needed any more: it stays in Notion as DROPPED."""
        async with self:
            if self.busy or not self.t_id or not self._can_save():
                return
            self.busy, item = True, self.t_id
        problem = await self._save([{"operation": "UPDATE", "database": "Commitments", "item": item, "properties": {"Status": "DROPPED"}}], "Dropped in the app")
        async with self:
            self.busy, self.t_problem, self.task_open = False, problem, bool(problem)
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
