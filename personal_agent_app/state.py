"""App-wide state: where the data comes from, refreshing it, checking the server."""
from __future__ import annotations

import dataclasses
import json
import getpass
import os
import platform
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import reflex as rx

from . import about_data, habits_data, icons, live, pics, sample, toast


def _clock(ts: float) -> str:
    return time.strftime("%H:%M", time.localtime(ts))


def _when(ts: float) -> str:
    """'just now', '5 min ago', 'today 14:02', '17 Dec 17:55'."""
    if not ts:
        return "never"
    ago = time.time() - ts
    if ago < 90:
        return "just now"
    if ago < 3600:
        return f"{int(ago // 60)} min ago"
    if time.localtime(ts).tm_yday == time.localtime().tm_yday and ago < 86400:
        return f"today {_clock(ts)}"
    return time.strftime("%-d %b %H:%M", time.localtime(ts))


def user_name() -> str:
    name = os.environ.get("PA_USER_NAME") or live._read_env(live.REPO / ".env").get("PA_USER_NAME", "")
    if name:
        return name
    try:
        import pwd                                  # not on Windows
        full = pwd.getpwnam(getpass.getuser()).pw_gecos.split(",")[0]
        if full.strip():
            return full.split()[0]
    except Exception:
        pass
    return getpass.getuser().capitalize()


LOG_FILE = Path.home() / "Library" / "Logs" / "PersonalAgentApp.log"


def _app_version() -> str:
    parts = []
    try:
        out = subprocess.run(["git", "-C", str(live.REPO), "log", "-1", "--format=%h %cd", "--date=format:%-d %b"],
                             capture_output=True, text=True, timeout=3)
        if out.returncode == 0 and out.stdout.strip():
            parts.append(f"commit {out.stdout.strip()}")
    except Exception:
        pass
    try:
        from importlib.metadata import version
        parts.append(f"Reflex {version('reflex')}")
    except Exception:
        pass
    parts.append(f"Python {platform.python_version()}")
    mac = platform.mac_ver()[0]
    parts.append(f"macOS {mac} ({platform.machine()})" if mac else f"{platform.system()} {platform.release()}")
    return " · ".join(parts)


def _log_tail(token: str, lines: int = 40) -> list[str]:
    """The end of the Mac app's log, without the token or anything that looks like one."""
    try:
        text = LOG_FILE.read_text(errors="replace")
    except OSError:
        return []
    out = []
    for line in text.splitlines()[-lines:]:
        line = re.sub(r"\x1b\[[0-9;]*m", "", line).rstrip()          # terminal colours
        if token and len(token) > 6:
            line = line.replace(token, "<token>")
        line = re.sub(r"(?i)(bearer\s+)\S+", r"\1<token>", line)
        if line.strip() and not set(line.strip()) <= set("─━ "):
            out.append(line[:300])
    return out


def _copy(text: str):
    """To the clipboard: through macOS itself when the app runs there (always works),
    otherwise through the page."""
    if sys.platform == "darwin":
        try:
            subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=True, timeout=5,
                           env={**os.environ, "LANG": "en_US.UTF-8"})
            return toast.success("Paste it into the chat", title="Copied")
        except Exception:
            pass
    return [rx.set_clipboard(text), toast.success("Paste it into the chat", title="Copied")]


class AppState(rx.State):
    step: str = ""                        # what an update is doing now
    _tried_at: float = 0.0                # when the last update began, also one that failed
    # where the data comes from: sample | live | offline | saved | updating
    status: str = "sample"
    fetched_at: float = 0.0
    last_error: str = ""
    configured: bool = False
    loaded_once: bool = False

    # last connection check
    checking: bool = False
    checked_at: float = 0.0
    check_ok: bool = False
    check_error: str = ""
    check_ms: int = 0
    server_name: str = ""
    server_version: str = ""
    tool_count: int = 0
    has_data_tool: bool = False

    # what was fetched, for the Connection page
    data_rows: list[list[str]] = []
    missing: list[str] = []
    problems: list[str] = []
    pages_found: int = 0

    # settings, for the Connection page
    server_url: str = ""
    token_masked: str = ""
    settings_path: str = ""
    cache_path: str = ""
    name: str = ""
    greeting: str = ""

    shortcuts_open: bool = False

    # the "Copy details" window
    details_open: bool = False
    details_busy: bool = False
    details_text: str = ""

    # ── loading ────────────────────────────────────────────────────────────

    def _read_saved(self) -> None:
        url, token = live.settings()
        self.configured = live.configured()
        self.server_url = url or "not set"
        self.token_masked = live.masked(token)
        self.settings_path = str(live.REPO / ".env")
        self.cache_path = str(live.cache_file("about").parent)
        rows, missing, problems, fetched = [], [], [], 0.0
        self.pages_found = 0
        for bundle in live.BUNDLES:
            saved = live.load_cache(bundle)
            if not saved:
                continue
            fetched = max(fetched, saved.get("fetched_at", 0.0))
            rows += [[name, f"{len(items)} item{'s' if len(items) != 1 else ''}"]
                     for name, items in saved.get("rows", {}).items()]
            self.pages_found += len(saved.get("pages", {}))
            missing += saved.get("missing", [])
            problems += saved.get("problems", [])
        self.fetched_at, self.data_rows, self.missing, self.problems = fetched, rows, missing, problems
        saved = fetched > 0
        if self.status in ("sample", "saved") or not self.loaded_once:
            self.status = "saved" if (saved and self.configured) else "sample"

    @rx.event
    def load(self):
        """Every page calls this when it opens."""
        hour = time.localtime().tm_hour
        self.name = user_name()
        part = "morning" if 5 <= hour < 12 else "afternoon" if hour < 18 else "evening"
        self.greeting = f"Good {part}, {self.name}"
        self._read_saved()
        first = not self.loaded_once
        self.loaded_once = True
        if first and self.configured:
            return [AppState.refresh, AppState.check_connection]
        if self.configured and not _running(self, "update") and (
                self.status == "updating" or time.time() - max(self.fetched_at, self._tried_at) > STALE):
            return AppState.refresh                     # interrupted, or left open for a while

    @rx.event(background=True)
    async def refresh(self):
        async with self:
            if _running(self, "update"):
                return
            _starts(self, "update")
            self._tried_at = time.time()
            if not live.configured():
                self._read_saved()
                yield toast.warning("Add the server address and token to .env first",
                                       title="Not set up")
                return
            self.status, self.step = "updating", "Updating…"

        async def tell(text: str) -> None:
            async with self:
                self.step = text
        needs = {HabitsState: ("habits", "hobbies"), AboutState: ("about",), HobbiesState: ("hobbies", "habits"),
                 ReviewState: ("review",), MoviesState: ("hobbies", "habits"), BooksState: ("hobbies", "habits"),
                 ExperiencesState: ("hobbies",), PlacesState: ("hobbies", "habits")}
        from .direction_state import DirectionState
        from .network_state import NetworkState
        needs |= {NetworkState: ("network",), DirectionState: ("direction", "network")}
        shown = {name: _marks(saved) for name in live.BUNDLES if (saved := live.load_cache(name))}
        missing, done = [], False
        # first what the server already has, which comes at once; then what changed in Notion since
        for step, max_age in (("Updating…", live.RECENT), ("Checking Notion…", 5)):
            await tell(step)
            try:
                bundles = await live.fetch_all(max_age=max_age, tell=tell)
            except live.ServerError as err:
                async with self:
                    self.last_error = str(err)
                    self.status = "live" if done else "offline"
                yield toast.error(str(err), title="Couldn't check Notion" if done else "Couldn't update")
                break
            marks = {name: _marks(payload) for name, payload in bundles.items()}
            for name, payload in bundles.items():
                live.save_cache(name, payload)
            async with self:
                self.last_error = ""
                self._read_saved()
                missing = list(self.missing)
                if max_age == 5:
                    self.status = "live"
            done = True
            new = {name for name, mark in marks.items() if mark != shown.get(name)}
            shown.update(marks)
            for page, bundles_used in needs.items():    # only the pages with something new are drawn again
                if new.intersection(bundles_used):
                    yield page.load
        if not done:
            return
        yield HobbiesState.sync_letterboxd(False)
        yield HobbiesState.warm_pictures
        if missing:
            yield toast.info(", ".join(missing), title="Not found in your workspace")

    @rx.event(background=True)
    async def check_connection(self):
        async with self:
            if _running(self, "check"):
                return
            _starts(self, "check")
            self.checking = True
        result = await live.check()
        async with self:
            self.checking = False
            self.checked_at = result["at"]
            self.check_ok = result["ok"]
            self.check_error = result["error"]
            self.check_ms = result["ms"] or 0
            self.server_name = result["server"]
            self.server_version = result["version"]
            self.tool_count = len(result["tools"])
            self.has_data_tool = result["has_data"]

    @rx.event
    def open_settings(self):
        path = live.settings_file()
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-e", str(path)])
            return toast.info("Save it, then press Refresh", title="Opened .env in TextEdit")
        return toast.info(str(path), title="Settings file")

    # ── copy details (to send when something's wrong) ──────────────────────

    @rx.event(background=True)
    async def show_details(self):
        async with self:
            if self.details_busy:
                return
            self.details_busy = True
        result = await live.check() if live.configured() else None     # fresh, so the text is current
        async with self:
            if result:
                self.checked_at, self.check_ok, self.check_error = result["at"], result["ok"], result["error"]
                self.check_ms = result["ms"] or 0
                self.server_name, self.server_version = result["server"], result["version"]
                self.tool_count, self.has_data_tool = len(result["tools"]), result["has_data"]
            self.details_text = self._details()
            self.details_busy = False
            self.details_open = True
            text = self.details_text
        yield _copy(text)

    @rx.event
    def copy_details(self):
        return _copy(self.details_text)

    @rx.event
    def set_details_open(self, value: bool):
        self.details_open = value

    @rx.event
    def set_shortcuts_open(self, value: bool):
        self.shortcuts_open = value

    def _details(self) -> str:
        url, token = live.settings()
        stamp = time.strftime("%-d %b %Y %H:%M")
        lines = [f"Personal Agent: connection details ({stamp})", "",
                 f"App: {_app_version()}",
                 f"Status: {self.status_label}"]
        if self.last_error:
            lines.append(f"Last problem: {self.last_error}")
        lines += [f"Server: {url or 'not set'}",
                  f"Token: {'set (' + live.masked(token) + ')' if token else 'not set'}"]
        if not live.configured():
            lines.append("Check: not set up, so not checked")
        elif self.check_ok:
            lines.append(f"Check: reachable in {self.check_ms} ms · {self.server_label} · {self.tool_count} tools · "
                         f"data tool: {'yes' if self.has_data_tool else 'MISSING'}")
        else:
            lines.append(f"Check: failed: {self.check_error}")
        lines += ["", f"Data (fetched {self.fetched_label}):"]
        lines += [f"  {name}: {count}" for name, count in self.data_rows] or ["  nothing fetched yet"]
        if self.missing:
            lines.append(f"Not found: {', '.join(self.missing)}")
        lines += [f"Problem: {p}" for p in self.problems]
        env = live.REPO / ".env"
        lines += ["", f"Settings file: {env} ({'exists' if env.exists() else 'missing'})",
                  f"Saved data: {live.cache_file('about').parent}"]
        log = _log_tail(token)
        if log:
            lines += ["", f"Last lines of the app's log ({LOG_FILE}):", *log]
        return "\n".join(lines)

    # ── for the page ───────────────────────────────────────────────────────

    @rx.var
    def status_label(self) -> str:
        if self.status == "updating":
            return self.step or "Updating…"
        if self.status == "live":
            return f"Live · {_clock(self.fetched_at)}" if self.fetched_at else "Live"
        if self.status == "offline":
            return f"Offline · saved {_when(self.fetched_at)}" if self.fetched_at else "Offline"
        if self.status == "saved":
            return f"Saved · {_when(self.fetched_at)}"
        return "Sample data"

    @rx.var
    def status_color(self) -> str:
        return {"live": "var(--grass-9)", "offline": "var(--red-9)", "updating": "var(--amber-9)",
                "saved": "var(--gray-9)"}.get(self.status, "var(--amber-9)")

    @rx.var
    def status_sentence(self) -> str:
        if self.status == "live":
            return f"Your data, fetched {_when(self.fetched_at)}."
        if self.status == "offline":
            return ("Showing what was saved " + _when(self.fetched_at) + "." if self.fetched_at
                    else "Nothing saved yet.")
        if self.status == "saved":
            return f"Showing what was saved {_when(self.fetched_at)}. Refresh to update."
        if self.status == "updating":
            return "You can keep using the app meanwhile."
        return "Not connected yet: pages show sample data. Add the server to .env, then Refresh."

    @rx.var
    def fetched_label(self) -> str:
        if not self.fetched_at:
            return "never"
        return f"{_when(self.fetched_at)} · {time.strftime('%-d %b %H:%M', time.localtime(self.fetched_at))}"

    @rx.var
    def checked_label(self) -> str:
        return _when(self.checked_at) if self.checked_at else ""

    @rx.var
    def server_label(self) -> str:
        if not self.server_name:
            return "—"
        return f"{self.server_name} {self.server_version}".strip()


# ── Habits ─────────────────────────────────────────────────────────────────

_jobs: dict[tuple[str, str], Any] = {}


def _running(state, job: str) -> bool:
    """Whether this window's update (or sync, or check) is really still going. Its flag alone can't
    say: when the phone locks or the page reloads, Reflex cancels the work that opening the page
    started, and the flag would stay on for ever."""
    task = _jobs.get((state.router.session.client_token, job))
    return task is not None and not task.done()


def _starts(state, job: str) -> None:
    import asyncio
    for key in [k for k, t in _jobs.items() if t.done()]:
        del _jobs[key]
    _jobs[(state.router.session.client_token, job)] = asyncio.current_task()


STALE = 300                 # seconds: opening a page with older data than this updates it


def _marks(bundle: dict) -> str:
    """Two bundles with the same marks show the same pages."""
    return json.dumps([bundle.get("hashes"), bundle.get("pages"), bundle.get("texts"), bundle.get("missing"),
                       bundle.get("problems"), {k: v for k, v in bundle["rows"].items() if k not in (bundle.get("hashes") or {})}],
                      sort_keys=True)


def _today_iso() -> str:
    import datetime as dt
    return dt.date.today().isoformat()


def _remember_log(name: str, day: str, note: str) -> None:
    """Put a just-written log into the saved data, so it shows before the refetch."""
    saved = live.load_cache("habits")
    if not saved:
        return
    import datetime as dt
    start = dt.datetime.now().astimezone().isoformat(timespec="minutes") if day == "now" else day
    saved.setdefault("rows", {}).setdefault("Habits Log", []).append(
        {"id": "", "page_id": f"local-{time.time()}", "title": name, "last_edited": "",
         "properties": {"Date": {"start": start, "end": None}, "Habit": [name], "Notes": note or None}})
    live.changed_here(saved, "Habits Log")
    live.save_cache("habits", saved)


def _remember_checkin(day: str, fields: dict) -> None:
    """Put a just-written check-in into the saved data, so it shows before the refetch."""
    saved = live.load_cache("habits")
    if not saved:
        return
    names = {"sleep_hours": "Sleep hours", "wakeup_time": "Wake-up time", "morning_energy": "Morning Energy",
             "evening_energy": "Evening Energy", "satisfaction": "Satisfaction",
             "work_satisfaction": "Work Satisfaction", "note": "Note",
             "log_complete": "Log Complete", "day_types": "Day type", "city": "City", "city_until": "City Until",
             "still_there": "Still There"}
    rows = saved.setdefault("rows", {}).setdefault("Daily Check-In", [])
    row = next((r for r in rows if ((r.get("properties", {}).get("Date") or {}).get("start") or "")[:10] == day), None)
    if row is None:
        row = {"id": "", "page_id": f"local-{time.time()}", "title": day, "last_edited": "",
               "properties": {"Date": {"start": day, "end": None}}}
        rows.append(row)
    for key, value in fields.items():
        if key in ("sleep_hours", "wakeup_time"):          # both kept as decimal hours, like in Notion
            try:
                h, _, m = str(value).partition(":")
                value = float(h) + (float(m) / 60 if m else 0)
            except ValueError:
                continue
        elif key == "city":
            value = [value] if value else None
        elif key == "city_until":
            value = {"start": value, "end": None} if value else None
        row["properties"][names[key]] = value
    live.changed_here(saved, "Daily Check-In")
    live.save_cache("habits", saved)


def _face(d: dict) -> dict:
    """The icon as the page shows it (emoji, image, or a stand-in for the category)."""
    kind, value = icons.show(d.get("icon_kind", ""), d.get("icon", ""), d.get("colour", ""), d.get("category", ""))
    return {**d, "icon_kind": kind, "icon": value}


def _row(r: dict) -> "HabitRow":
    return HabitRow(**{**_face(r), "bars": [Bar(**b) for b in r["bars"]],
                       "fortnight": [Dot(**d) for d in r["fortnight"]]})


def _mini(d: dict | None) -> "Mini":
    if not d:
        return Mini()
    return Mini(**{k: v for k, v in _face(d).items() if k in Mini.__dataclass_fields__})


def _habits_bundle() -> dict:
    saved = live.load_cache("habits") if live.configured() else None
    return saved if saved and (saved.get("rows") or {}).get("Habits") else sample.bundle()


def _remember_log_edit(changes: list[dict]) -> None:
    """Put an edited note or minutes into the saved data, so it shows before the refetch."""
    saved = live.load_cache("habits")
    if not saved:
        return
    new = {c["item"]: c["properties"] for c in changes}
    for r in saved.get("rows", {}).get("Habits Log", []):
        if r.get("page_id") in new:
            edit = dict(new[r["page_id"]])
            if "Date" in edit:                          # "2026-12-26 15:04", as you typed it
                import datetime as dt
                edit["Date"] = {"start": dt.datetime.fromisoformat(edit["Date"]).astimezone().isoformat(), "end": None}
            r["properties"].update(edit)
    live.changed_here(saved, "Habits Log")
    live.save_cache("habits", saved)


def _forget_log(name: str, day: str) -> None:
    """Take a just-removed log out of the saved data (the latest of that habit on that day)."""
    import datetime as dt
    saved = live.load_cache("habits")
    if not saved:
        return
    logs = saved.get("rows", {}).get("Habits Log", [])

    def local_day(stamp: str) -> str:
        if not stamp or len(stamp) <= 10:
            return stamp or ""
        moment = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        return (moment.astimezone() if moment.tzinfo else moment).date().isoformat()

    mine = [i for i, r in enumerate(logs)
            if name in (r.get("properties", {}).get("Habit") or [r.get("title")])
            and local_day(((r.get("properties", {}).get("Date") or {}).get("start")) or "") == day]
    if mine:
        latest = max(mine, key=lambda i: (logs[i]["properties"]["Date"].get("start") or ""))
        del logs[latest]
        live.changed_here(saved, "Habits Log")
        live.save_cache("habits", saved)


def _day_label(day: str) -> str:
    import datetime as dt
    try:
        d = dt.date.fromisoformat(day)
    except ValueError:
        return day
    return f"{d:%a} {d.day} {d:%b}"


@dataclasses.dataclass
class Bar:
    height: str = ""
    colour: str = ""
    tip: str = ""


@dataclasses.dataclass
class Dot:
    iso: str = ""
    state: str = ""
    colour: str = ""
    tip: str = ""


@dataclasses.dataclass
class DayItem:
    id: str = ""
    name: str = ""
    colour: str = ""
    slug: str = ""
    icon_kind: str = ""
    icon: str = ""
    category: str = ""
    done: bool = False
    limit: bool = False
    count: int = 0
    info: str = ""                        # how long it lasted, and your note


@dataclasses.dataclass
class DayNote:
    """Something Notion holds for a day: a journal entry, an interaction, a film."""
    kind: str = ""
    title: str = ""
    meta: str = ""
    url: str = ""


@dataclasses.dataclass
class Mini:
    """A habit in one of the blocks at the top."""
    id: str = ""
    name: str = ""
    colour: str = ""
    slug: str = ""
    category: str = ""
    icon_kind: str = ""
    icon: str = ""
    done: bool = False
    text: str = ""
    big: str = ""


@dataclasses.dataclass
class HabitRow:
    name: str = ""
    colour: str = ""
    id: str = ""
    slug: str = ""
    category: str = ""
    icon_kind: str = ""
    icon: str = ""
    limit: bool = False
    done_today: bool = False
    big: str = ""
    big_label: str = ""
    fortnight: list[Dot] = dataclasses.field(default_factory=list)
    meta: str = ""
    bars: list[Bar] = dataclasses.field(default_factory=list)
    month: int = 0
    month_text: str = ""
    quarter: int = 0
    quarter_text: str = ""
    trend_icon: str = ""
    trend_colour: str = ""
    state: str = ""
    scheme: str = ""
    note: str = ""


@dataclasses.dataclass
class Hint:
    title: str = ""
    lead: str = ""
    body: str = ""
    colour: str = ""


@dataclasses.dataclass
class DayHabit:
    name: str = ""
    colour: str = ""


@dataclasses.dataclass
class Cell:
    blank: bool = False
    typed: bool = False                   # coloured by the kind of day, not by habits
    checked: bool = False
    iso: str = ""
    colour: str = ""
    date: str = ""
    count: str = ""
    habits: list[DayHabit] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class HabitGroup:
    name: str = ""
    colour: str = ""
    rows: list[HabitRow] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class CategoryChip:
    name: str = ""
    colour: str = ""
    category: str = ""
    icon_kind: str = ""
    icon: str = ""


@dataclasses.dataclass
class TypeCount:
    """A kind of day, and how many of them the calendar holds."""
    name: str = ""
    colour: str = ""
    days: int = 0


@dataclasses.dataclass
class Week:
    label: str = ""
    cells: list[Cell] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Stat:
    label: str = ""
    value: str = ""



@dataclasses.dataclass
class LogEntry:
    """One log in its window: what you can change."""
    page_id: str = ""
    time: str = ""
    note: str = ""
    minutes: str = ""
    distance: str = ""
    heart: str = ""
    calories: str = ""


@dataclasses.dataclass
class SleepStage:
    label: str = ""
    colour: str = ""
    value: str = ""
    share: str = "0%"


@dataclasses.dataclass
class SleepTick:
    label: str = ""
    top: str = "0%"


@dataclasses.dataclass
class SleepNight:
    """One column of the Sleep card: when you slept that night."""
    iso: str = ""
    letter: str = ""
    number: str = ""
    shown: bool = False
    guess: bool = False                   # typed by hand: when it began is worked out
    top: str = "0%"
    height: str = "0%"
    chosen: bool = False
    tip: str = ""
    level: str = "0%"                     # the same night as a small bar, by length (the preview)


@dataclasses.dataclass
class SleepShift:
    """How the nights after a habit differ: a bar to the right for more, to the left for less."""
    text: str = ""
    left: str = "0%"
    right: str = "0%"


@dataclasses.dataclass
class SleepEffect:
    id: str = ""
    name: str = ""
    colour: str = ""
    slug: str = ""
    category: str = ""
    icon_kind: str = ""
    icon: str = ""
    nights: int = 0
    bed: SleepShift = dataclasses.field(default_factory=SleepShift)
    slept: SleepShift = dataclasses.field(default_factory=SleepShift)


@dataclasses.dataclass
class ScreenApp:
    name: str = ""
    category: str = ""
    colour: str = ""
    value: str = ""
    width: str = "0%"


@dataclasses.dataclass
class ScreenKind:
    """The average screen time of one kind of day."""
    name: str = ""
    value: str = ""
    width: str = "0%"
    days: int = 0


@dataclasses.dataclass
class ScreenHabit:
    id: str = ""
    name: str = ""
    colour: str = ""
    slug: str = ""
    category: str = ""
    icon_kind: str = ""
    icon: str = ""
    days: int = 0
    phone: SleepShift = dataclasses.field(default_factory=SleepShift)


@dataclasses.dataclass
class CrossLink:
    """a and b, and how often b comes with a and without it."""
    a: Mini = dataclasses.field(default_factory=Mini)
    b: Mini = dataclasses.field(default_factory=Mini)
    label: str = ""
    times: str = ""
    more: bool = True
    on: str = "0%"
    off: str = "0%"
    days: int = 0


@dataclasses.dataclass
class Highlight:
    value: str = ""
    head: str = ""
    text: str = ""
    colour: str = ""


@dataclasses.dataclass
class PlaceValue:
    text: str = ""
    width: str = "0%"
    best: bool = False


@dataclasses.dataclass
class PlaceRow:
    what: Mini = dataclasses.field(default_factory=Mini)
    cells: list[PlaceValue] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class YearStay:
    name: str = ""
    colour: str = ""
    weeks: int = 1


@dataclasses.dataclass
class YearCell:
    iso: str = ""
    colour: str = ""


@dataclasses.dataclass
class DayCell:
    """One day in "Day by day": a bar (height) or a square (colour)."""
    iso: str = ""
    height: str = "0%"
    colour: str = ""
    tip: str = ""


@dataclasses.dataclass
class DayLane:
    label: str = ""
    colour: str = ""
    cells: list[DayCell] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class DayHead:
    iso: str = ""
    number: str = ""
    weekend: bool = False


@dataclasses.dataclass
class DayStay:
    name: str = ""
    colour: str = ""
    days: int = 1


@dataclasses.dataclass
class ScreenDay:
    """A day with little screen time, or a lot, and what was in it."""
    iso: str = ""
    date: str = ""
    value: str = ""
    place: str = ""
    did: list[Mini] = dataclasses.field(default_factory=list)
    logged: bool = True


@dataclasses.dataclass
class YearLane:
    label: str = ""
    colour: str = ""
    cells: list[YearCell] = dataclasses.field(default_factory=list)


class HabitsState(AppState):
    sample: bool = True
    category: str = ""
    categories: list[CategoryChip] = []
    calendar_limits: bool = False
    by_type: bool = False                 # the calendar shows the kind of day instead of the habits
    type_counts: list[TypeCount] = []
    since: str = ""
    subtitle: str = ""
    hints: list[Hint] = []
    rows: list[HabitRow] = []
    weeks: list[Week] = []
    weekdays: list[dict[str, Any]] = []
    ticking: str = ""          # kept for the page; ticks show at once now
    _saving: list[str] = []    # habits being written right now: other ticks go ahead meanwhile
    fortnight_heads: list[str] = []
    groups: list[HabitGroup] = []
    today_done: int = 0
    today_items: list[Mini] = []
    slipping: list[Mini] = []
    quiet: list[Mini] = []
    _icons_tried: bool = False
    # the day at the top: today, or the day clicked in the calendar
    view: str = "habits"                  # what the page shows under the day: "habits", "sleep", "screen" or "analysis"
    habit_bars: list[SleepNight] = []     # the tiles: good habits done on each of the last two weeks' days
    done_count: int = 0
    link_count: int = 0                   # what goes together, and how surely
    link_bars: list[str] = []
    _done_on: dict[str, int] = {}
    day_iso: str = ""
    day_title: str = ""
    day_date: str = ""
    day_is_today: bool = True
    day_future: bool = False
    day_items: list[DayItem] = []
    day_done: list[DayItem] = []
    day_todo: list[DayItem] = []
    day_notes: list[DayNote] = []
    _day_pinned: bool = False             # False: follow today (also past midnight)
    # its check-in
    ci_has: bool = False
    ci_sleep: str = ""
    ci_wake: str = ""
    ci_morning: str = ""
    ci_evening: str = ""
    ci_satisfaction: str = ""             # life outside work
    ci_work: str = ""
    life_level: int = 0                   # the same as taps, 1 (bad) to 5 (great); 0 = not said
    work_level: int = 0
    day_logged: bool = False              # "this day is logged"
    day_types: list[str] = []             # what kind of day it was
    _types_wait: dict[str, list[str]] = {}        # day → the kinds you tapped, still to be written
    log_open: bool = False                # a logged habit's window: its note and minutes
    log_id: str = ""
    log_name: str = ""
    log_colour: str = ""
    log_health: bool = False              # a workout: when it started, distance, heart rate, calories
    log_entries: list[LogEntry] = []
    log_saving: bool = False
    _log_start: list[LogEntry] = []
    ci_note: str = ""
    ci_url: str = ""
    # sleep (sleep_data.py): the chosen day's night, and the two weeks around it
    sleep_any: bool = False
    sleep_has: bool = False
    sleep_title: str = ""
    sleep_hours: str = ""
    sleep_times: str = ""
    sleep_stages: list[SleepStage] = []
    sleep_vitals: list[Stat] = []
    sleep_nights: list[SleepNight] = []
    sleep_ticks: list[SleepTick] = []
    sleep_weeks_all: list[Week] = []      # every night, as a calendar
    # Analysis: what sleep goes with
    sleep_subtitle: str = ""
    sleep_numbers: list[Stat] = []
    sleep_effects: list[SleepEffect] = []
    sleep_after: list[dict[str, Any]] = []
    sleep_longer: str = ""
    sleep_shorter: str = ""
    sleep_weekdays: list[dict[str, Any]] = []
    sleep_weeks: list[dict[str, Any]] = []
    sleep_trend: list[dict[str, Any]] = []
    _sleep: dict[str, Any] = {}
    # screen time (screen_data.py): the chosen day, the two weeks around it, and all the days
    screen_any: bool = False
    screen_has: bool = False
    screen_title: str = ""
    screen_note: str = ""                 # under the tile's number: "mostly social"
    screen_missing: str = ""              # why there's nothing: today's total comes tomorrow
    screen_value: str = ""
    screen_against: str = ""
    screen_parts: list[SleepStage] = []
    screen_apps: list[ScreenApp] = []
    screen_days: list[SleepNight] = []
    screen_numbers: list[Stat] = []
    screen_weeks: list[dict[str, Any]] = []
    screen_series: list[dict[str, str]] = []
    screen_weekdays: list[dict[str, Any]] = []
    screen_most: list[ScreenApp] = []
    screen_habits: list[ScreenHabit] = []  # in Analysis
    screen_places: list[ScreenKind] = []
    screen_kinds: list[ScreenKind] = []
    screen_light: list[ScreenDay] = []
    screen_heavy: list[ScreenDay] = []
    screen_waiting: str = ""              # what isn't clear yet, and how far along it is
    screen_split: str = ""
    screen_bed: SleepShift = SleepShift()
    screen_slept: SleepShift = SleepShift()
    _screen: list[dict[str, Any]] = []
    # Analysis (cross_data.py): different sides of your life together
    links_same: list[CrossLink] = []
    links_after: list[CrossLink] = []
    links_feel: list[CrossLink] = []
    rated_days: int = 0
    highlights: list[Highlight] = []
    place_heads: list[Stat] = []
    place_rows: list[PlaceRow] = []
    days_heads: list[DayHead] = []        # the last four weeks, a column a day
    days_places: list[DayStay] = []
    days_bars: list[DayLane] = []
    days_rows: list[DayLane] = []
    year_weeks: list[Stat] = []
    year_places: list[YearStay] = []
    year_lanes: list[YearLane] = []
    week_iso: str = ""
    week_title: str = ""
    week_place: str = ""
    week_known: str = ""
    week_did: list[Mini] = []
    week_films: list[str] = []
    week_numbers: str = ""
    _faces: list[dict[str, Any]] = []
    # where you were that day (where_data.py), and the window that changes it
    where: str = ""
    where_flag: str = ""
    where_why: str = ""
    where_own: bool = False
    where_city: str = ""
    where_recent: list[str] = []
    where_cities: list[str] = []
    where_open: bool = False
    where_saving: bool = False
    w_city: str = ""
    w_country: str = ""
    w_span: str = "day"                # how long: "day", "until" (w_until) or "still"
    w_until: str = ""
    _where_until: str = ""
    _where_still: bool = False
    # the check-in form
    ci_open: bool = False
    ci_saving: bool = False
    f_sleep: str = ""
    f_wake: str = ""
    f_by_hand: bool = False               # the sleep fields are open
    f_note: str = ""
    _f_start: dict[str, Any] = {}
    # the habits slipping or gone quiet (counted on the Habits tile)
    behind: list[Mini] = []
    # "Log Gym on Tue 8 Dec?" / "Remove…?"
    confirm_open: bool = False
    confirm_remove: bool = False
    confirm_id: str = ""
    confirm_name: str = ""
    confirm_iso: str = ""
    confirm_text: str = ""
    confirm_colour: str = ""
    # the selected habit ("" = all of them)
    selected: str = ""
    habit: HabitRow = HabitRow()
    habit_meta: str = ""
    habit_limit: bool = False
    stats: list[Stat] = []
    days: list[Week] = []
    weekly: list[dict[str, Any]] = []
    per_week: float = 0.0
    weekday_share: list[dict[str, Any]] = []
    times: list[dict[str, Any]] = []
    has_times: bool = False
    # the charts under the cards, with no habit selected
    trend_series: list[dict[str, str]] = []
    trend_stacked: list[dict[str, Any]] = []
    trend_met: list[dict[str, Any]] = []
    momentum: list[dict[str, Any]] = []
    hours: list[dict[str, Any]] = []
    has_hours: bool = False

    @rx.event
    def load(self):
        saved = live.load_cache("habits") if live.configured() else None
        view = habits_data.analyze(saved, category=self.category or None) if saved else {"has_data": False}
        self.sample = not view.get("has_data")
        if self.sample:
            view = habits_data.analyze(sample.bundle(), category=self.category or None)
        self.category = view["category"]
        self.calendar_limits = view["calendar_limits"]
        self.categories = [CategoryChip(**_face(c)) for c in view["categories"]]
        self.since = view["since"]
        self.subtitle = view["subtitle"]
        self.hints = [Hint(**h) for h in view["hints"]]
        self.rows = [_row(r) for r in view["habits"]]
        groups: dict[str, HabitGroup] = {}
        for r in self.rows:
            groups.setdefault(r.category, HabitGroup(name=r.category, colour=r.colour)).rows.append(r)
        self.groups = list(groups.values())
        self.fortnight_heads = view["fortnight_heads"]
        self.today_done = view["today"]["done"]
        self.today_items = [_mini(i) for i in view["today"]["items"]]
        self.slipping = [_mini(i) for i in view["status"]["slipping"]]
        self.quiet = [_mini(i) for i in view["status"]["quiet"]]
        self.behind = self.slipping + self.quiet
        self._done_on = view["done_on"]
        self._fill_insights([habits_data.face(h) for h in view["_judged"]])
        self._fill_day()
        calendar, self.type_counts = view["calendar"], []
        if self.by_type:
            calendar, counts = habits_data.type_calendar(calendar, view["day_types"])
            self.type_counts = [TypeCount(**x) for x in counts]
        self.weeks = [Week(label=w["label"],
                           cells=[Cell(**{**c, "habits": [DayHabit(**x) for x in c["habits"]]}) for c in w["cells"]])
                      for w in calendar]
        self.weekdays = view["weekdays"]
        t = view["trends"]
        self.trend_series, self.trend_stacked, self.trend_met = t["series"], t["stacked"], t["met"]
        self.momentum, self.hours, self.has_hours = t["momentum"], t["hours"], t["has_hours"]
        if self.selected and not self._fill_detail(self.selected):
            self.selected = ""
        wanted = [r["icon"] for r in view["habits"] + view["categories"] if r["icon_kind"] == "notion"]
        if icons.missing(wanted) and not self._icons_tried:
            self._icons_tried = True
            return HabitsState.get_icons(wanted)

    # ── one habit, selected on the page ─────────────────────────────────────

    def _fill_detail(self, key: str) -> bool:
        d = habits_data.detail(_habits_bundle(), key)
        if not d.get("found"):
            return False
        r = d["row"]
        self.habit = _row(r)
        self.habit_meta, self.habit_limit = d["meta"], d["limit"]
        from . import screen_data, sleep_data
        self.stats = [Stat(**x) for x in d["stats"] + sleep_data.after_habit(self._sleep.get("effects", []), r["name"])
                      + screen_data.for_habit(self._screen, r["name"])]
        self.days = [Week(label=w["label"],
                          cells=[Cell(**{**c, "habits": [DayHabit(**x) for x in c["habits"]]}) for c in w["cells"]])
                     for w in d["calendar"]]
        self.weekly = d["weekly"]
        self.per_week = d["weekly"][-1]["target"] if d["weekly"] else 0.0
        self.weekday_share, self.times, self.has_times = d["weekdays"], d["times"], d["has_times"]
        return True

    @rx.event
    def select(self, key: str):
        """Click a habit: the page turns to it (click it again, or Esc, for all of them)."""
        if self.view != "habits":
            self.view, self.selected = "habits", ""
        if key == self.selected or not self._fill_detail(key):
            self.selected = ""
        else:
            self.selected = key

    @rx.event
    def show(self, view: str):
        self.view = view
        if view == "analysis":
            self._fill_cross()

    @rx.event
    def select_if(self, key: str):
        """A habit's name in Analysis: open it (films and meetings have no page here)."""
        if key:
            self.selected = ""
            self.select(key)

    @rx.event
    def unselect(self):
        self.selected = ""

    # ── logging ────────────────────────────────────────────────────────────

    @rx.event(background=True)
    async def tick(self, habit_id: str, name: str):
        """The tick on a card: done today."""
        async for out in self._log(habit_id, name, "now", ""):
            yield out

    @rx.event(background=True)
    async def log_day(self, habit_id: str, name: str, day: str, note: str):
        """'Forgot one?': done on a past day."""
        async for out in self._log(habit_id, name, day, note):
            yield out

    # ── confirming a day ───────────────────────────────────────────────────

    @rx.event
    def ask(self, habit_id: str, name: str, iso: str, state: str, colour: str):
        """A day on a card, or a ticked tick: ask before logging or removing."""
        if state == "future":
            return
        if not iso:
            iso = _today_iso()
        remove = state == "done"
        self.confirm_id, self.confirm_name, self.confirm_iso = habit_id, name, iso
        self.confirm_remove, self.confirm_colour = remove, colour
        when = "today" if iso == _today_iso() else "on " + _day_label(iso)
        self.confirm_text = (f"Remove {name} {when}?" if remove else f"Log {name} {when}?")
        self.confirm_open = True

    @rx.event
    def set_confirm_open(self, value: bool):
        self.confirm_open = value

    @rx.event
    def confirm(self):
        self.confirm_open = False
        if self.confirm_remove:
            return HabitsState.unlog(self.confirm_id, self.confirm_name, self.confirm_iso)
        return HabitsState.log_day(self.confirm_id, self.confirm_name,
                                   "now" if self.confirm_iso == _today_iso() else self.confirm_iso, "")

    @rx.event
    def press(self, habit_id: str, name: str, colour: str):
        """The round tick: log today at once; if already ticked, ask before removing."""
        row = next((r for r in self.rows if r.id == habit_id), None)
        if row is not None and row.done_today and not row.limit:
            return HabitsState.ask(habit_id, name, _today_iso(), "done", colour)
        return HabitsState.tick(habit_id, name)

    @rx.event(background=True)
    async def unlog(self, habit_id: str, name: str, day: str):
        """Remove a day's log: the server moves it to Notion's trash (restorable for 30 days)."""
        async with self:
            if f"{habit_id}-{day}" in self._saving:
                return
            if not live.configured():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self._saving = [*self._saving, f"{habit_id}-{day}"]
            before = live.load_cache("habits")
            _forget_log(name, day)                  # shows at once; put back if the server refuses
        yield HabitsState.load
        problem = ""
        try:
            await live.unlog_habit(habit_id or name, day)
        except live.ServerError as err:
            problem = str(err)
        async with self:
            self._saving = [x for x in self._saving if x != f"{habit_id}-{day}"]
            if problem and before:
                live.save_cache("habits", before)
        if problem:
            yield toast.error(problem, title=f"Couldn't remove {name}")
        else:
            when = "today" if day == _today_iso() else _day_label(day)
            yield toast.success("In Notion's trash: restore it there within 30 days if needed",
                                   title=f"Removed {name}, {when}")
        async for out in self._look_again():
            yield out

    async def _look_again(self):
        """The habits as the server has them, once nothing is being written (a tick still on its way
        would disappear for a moment)."""
        async with self:
            if self._saving:
                return
        try:
            bundle = (await live.fetch_all(["habits"]))["habits"]
        except live.ServerError:
            yield HabitsState.load
            return
        async with self:
            if not self._saving:
                live.save_cache("habits", bundle)
        yield HabitsState.load

    async def _log(self, habit_id: str, name: str, day: str, note: str):
        """Log a habit (today, or a past day you forgot): written at once by the server."""
        async with self:
            if habit_id in self._saving:
                return
            row = next((r for r in self.rows if r.id == habit_id), None)
            if row is not None and not row.limit:
                if day == "now" and row.done_today:
                    return                          # already ticked today: a click on a ticked box does nothing
                dot = next((d for d in row.fortnight if d.iso == day), None)
                if dot is not None and dot.state in ("done", "future"):
                    return
            if day != "now" and day > _today_iso():
                return
            if not live.configured():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self._saving = [*self._saving, habit_id]
            shown = _today_iso() if day == "now" else day
            _remember_log(name, day, note)          # shows at once; taken back if the server refuses
        yield HabitsState.load
        message = problem = ""
        try:
            message = await live.log_habit(habit_id or name, day, note)
        except live.ServerError as err:
            problem = str(err)
        async with self:
            self._saving = [x for x in self._saving if x != habit_id]
        if problem:
            _forget_log(name, shown)
            yield toast.error(problem, title=f"Couldn't log {name}")
            yield HabitsState.load
            return
        _remember_checkin(shown, {"log_complete": True})        # the server ticks the day too
        when = "today" if day == "now" else _day_label(day)
        notes = [line[6:] for line in message.splitlines() if line.startswith("Note: ")]
        yield toast.success(" ".join(notes) or "Saved to your Habits Log", title=f"{name}: {when}")
        yield HabitsState.load
        from . import books_data
        if books_data.is_reading_habit(name):
            yield BooksState.ask_page("" if day == "now" else day)        # which book, which page?
        async for out in self._look_again():
            yield out

    @rx.event(background=True)
    async def warm_pictures(self):
        """After a refresh: keep a copy of every cover and poster, so the pages open with them."""
        rows = (live.load_cache("hobbies") or {}).get("rows") or {}
        urls = [u for name, prop in (("Books", "Cover"), ("Movies", "Poster")) for r in rows.get(name) or []
                for u in ((r.get("properties") or {}).get(prop) or []) if isinstance(u, str)]
        await pics.warm(urls)

    @rx.event(background=True)
    async def get_icons(self, names: list[str]):
        """Save Notion's icons on this computer (once), then draw them in the habits' colours."""
        if await icons.fetch(names):
            yield HabitsState.load

    # ── the day at the top ─────────────────────────────────────────────────

    def _fill_day(self):
        import datetime as dt
        today = dt.date.today()
        if not self._day_pinned or not self.day_iso or self.day_iso > today.isoformat():
            self.day_iso, self._day_pinned = today.isoformat(), False
        d = habits_data.day_view(_habits_bundle(), self.day_iso)
        day = dt.date.fromisoformat(self.day_iso)
        self.day_is_today, self.day_future = day == today, d["future"]
        self.day_title = ("Today" if day == today else "Yesterday" if day == today - dt.timedelta(days=1)
                          else f"{day:%A}")
        self.day_date = f"{day.day} {day:%B}" + (f" {day.year}" if day.year != today.year else "")
        self.day_items = [DayItem(**{k: v for k, v in _face(i).items() if k in DayItem.__dataclass_fields__})
                          for i in d["items"]]
        self.day_done = [i for i in self.day_items if i.done]
        self.day_todo = [i for i in self.day_items if not i.done or i.limit]
        self.day_notes = ([DayNote(kind="journal", **x) for x in d["journal"]]
                          + [DayNote(kind="people", **x) for x in d["people"]]
                          + [DayNote(kind="movie", **x) for x in d["movies"]])
        c = d["checkin"] or {}
        num = lambda v: "" if v is None else f"{v:g}"        # noqa: E731
        self.ci_has = bool(c)
        self.ci_sleep, self.ci_wake = num(c.get("sleep")), c.get("wake", "")
        self.ci_morning, self.ci_evening = num(c.get("morning")), num(c.get("evening"))
        self.ci_satisfaction, self.ci_note = num(c.get("satisfaction")), c.get("note", "")
        self.ci_work = num(c.get("work"))
        self.life_level, self.work_level = self._level(self.ci_satisfaction), self._level(self.ci_work)
        self.day_logged, self.ci_url = bool(c.get("logged")), c.get("url", "")
        self.day_types = c.get("types", [])
        self._fill_sleep()
        self._fill_screen()
        self._fill_where()

    def _fill_sleep(self):
        from . import sleep_data
        n = sleep_data.view(_habits_bundle(), self.day_iso)
        self.sleep_any, self.sleep_has, self.sleep_title = n["any"], n["has"], n["title"]
        self.sleep_hours, self.sleep_times = n["hours"], n["times"]
        self.sleep_stages = [SleepStage(**{k: v for k, v in x.items() if k != "hours"}) for x in n["stages"]]
        self.sleep_vitals = [Stat(**x) for x in n["vitals"]]
        self.sleep_nights = [SleepNight(**x) for x in n["columns"]]
        self.sleep_ticks = [SleepTick(**x) for x in n["ticks"]]
        self.habit_bars = [SleepNight(iso=x.iso, chosen=x.chosen, level=f"{min(100, 20 * self._done_on.get(x.iso, 0))}%")
                           for x in self.sleep_nights]
        self.done_count = self._done_on.get(self.day_iso, 0)

    def _fill_screen(self):
        from . import screen_data
        habits = _habits_bundle()
        v = screen_data.view(habits, self.day_iso)
        self.screen_any, self.screen_has, self.screen_title = v["any"], v["has"], v["title"]
        self.screen_note, self.screen_missing = v["note"], v["missing"]
        self.screen_value, self.screen_against = v["value"], v["against"]
        self.screen_parts = [SleepStage(**x) for x in v["parts"]]
        self.screen_apps = [ScreenApp(**x) for x in v["apps"]]
        self.screen_days = [SleepNight(**x) for x in v["columns"]]
        if self.sleep_has and (before := screen_data.day_before(habits, self.day_iso)):
            self.sleep_vitals = [*self.sleep_vitals, Stat(value=before, label="screen time, day before")]

    @rx.event(background=True)
    async def set_app_category(self, app: str, category: str):
        """An app counts as something else: shown at once, taken back if the server refuses."""
        async with self:
            if not live.configured():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
        from . import screen_data
        saved = live.load_cache("habits") or {}
        was = screen_data.recategorise(saved, app, category)
        if was:
            live.changed_here(saved, "Daily Check-In")
            live.save_cache("habits", saved)
        yield HabitsState.load
        try:
            await live.set_app_category(app, category)
        except live.ServerError as err:
            saved = live.load_cache("habits") or {}
            if was and screen_data.recategorise(saved, app, was):
                live.changed_here(saved, "Daily Check-In")
                live.save_cache("habits", saved)
            yield toast.error(str(err), title="Couldn't change it")
            yield HabitsState.load

    def _fill_insights(self, faces: list[dict]):
        from . import screen_data, sleep_data, where_data
        habits = _habits_bundle()
        x = sleep_data.insights(habits, faces)
        self._sleep = {"effects": x["effects"]}
        self.sleep_weeks_all = [Week(label=w["label"], cells=[Cell(**c) for c in w["cells"]])
                                for w in sleep_data.calendar(habits)]
        self.sleep_subtitle = x["subtitle"]
        self.sleep_numbers = [Stat(**i) for i in x["numbers"]]
        self.sleep_effects = [SleepEffect(**{**_face(e), "nights": e["nights"], "bed": SleepShift(**e["bed"]),
                                             "slept": SleepShift(**e["slept"])}) for e in x["effects"]]
        self.sleep_after = x["after"]["data"]
        self.sleep_longer, self.sleep_shorter = x["after"]["longer"], x["after"]["shorter"]
        self.sleep_weekdays, self.sleep_weeks, self.sleep_trend = x["weekdays"], x["weeks"], x["stages"]
        x = screen_data.insights(habits)
        self.screen_numbers, self.screen_most = [Stat(**i) for i in x["numbers"]], [ScreenApp(**i) for i in x["most"]]
        self.screen_weeks, self.screen_series, self.screen_weekdays = x["weeks"], x["series"], x["weekdays"]
        at = where_data.finder(habits, _movies_bundle())
        place = lambda d: at(d.isoformat())["city"]        # noqa: E731
        self._screen = screen_data.with_habits(habits, faces, place)
        self.screen_habits = [ScreenHabit(**{**_face(e), "days": e["days"], "phone": SleepShift(**e["phone"])}) for e in self._screen[:8]]
        usual = screen_data.averages(habits, place)
        self.screen_places, self.screen_kinds = [ScreenKind(**k) for k in usual["places"]], [ScreenKind(**k) for k in usual["kinds"]]
        after = screen_data.nights_after(habits)
        self.screen_split, self.screen_bed, self.screen_slept = after["split"], SleepShift(**after["bed"]), SleepShift(**after["slept"])
        self.screen_waiting = " ".join(
            (["No habit goes clearly with more or less screen time yet, comparing days in the same place."] if not self._screen else [])
            + ([f"What the night after a lot of screen time is like shows up after {2 * sleep_data.ENOUGH} nights: {after['nights']} so far."]
               if not after["split"] and after["nights"] < 2 * sleep_data.ENOUGH else [])) if x["numbers"] else ""
        self._faces = faces
        self._fill_cross()

    def _fill_cross(self):
        """Analysis: the tile always, the page itself only while it's open."""
        from . import cross_data, where_data
        habits = _habits_bundle()
        x = cross_data.analyze(habits, self._faces, where_data.finder(habits, _movies_bundle()), self._sleep["effects"])
        found = sorted(x["same"] + x["after"], key=lambda i: -i["_far"])
        self.link_count = len(found)
        self.link_bars = [f"{max(15, round(100 * i['_far'] / found[0]['_far']))}%" for i in found[:14]]
        if self.view != "analysis":
            return
        def link(i: dict) -> CrossLink:
            return CrossLink(a=_mini(i["a"]), b=_mini(i.get("b")), label=i.get("label", ""), times=i["times"], more=i["more"],
                             on=f"{i['on']}%", off=f"{i['off']}%", days=i["days"])
        self.links_same, self.links_after = [link(i) for i in x["same"][:6]], [link(i) for i in x["after"][:6]]
        self.links_feel, self.rated_days = [link(i) for i in x["feel"][:6]], x["rated"]
        self.highlights = [Highlight(**i) for i in x["highlights"]]
        self.place_heads = [Stat(label=f"{c['days']} days", value=c["name"]) for c in x["places"]["cities"]]
        self.place_rows = [PlaceRow(what=_mini(r), cells=[PlaceValue(**v) for v in r["values"]]) for r in x["places"]["rows"]]
        lane = lambda n: DayLane(label=n["label"], colour=n.get("colour", ""), cells=[DayCell(**c) for c in n["cells"]])      # noqa: E731
        days = x["days"]
        self.days_heads, self.days_places = [DayHead(**i) for i in days["heads"]], [DayStay(**i) for i in days["places"]]
        self.days_bars, self.days_rows = [lane(n) for n in days["bars"]], [lane(n) for n in days["rows"]]
        ends = [[ScreenDay(**{**i, "did": [_mini(e) for e in i["did"]]}) for i in x["extremes"][k]] for k in ("light", "heavy")]
        self.screen_light, self.screen_heavy = ends
        self.year_weeks = [Stat(value=w["iso"], label=w["label"]) for w in x["year"]["weeks"]]
        self.year_places = [YearStay(**p) for p in x["year"]["places"]]
        self.year_lanes = [YearLane(label=n["label"], colour=n["colour"], cells=[YearCell(**c) for c in n["cells"]])
                           for n in x["year"]["lanes"]]
        if self.year_weeks and self.week_iso not in {w.value for w in self.year_weeks}:
            self.week_iso = self.year_weeks[-1].value
        if self.week_iso:
            w = x["week"](self.week_iso)
            self.week_title, self.week_place, self.week_known = w["title"], w["place"], w["known"]
            self.week_did = [Mini(**{**dataclasses.asdict(_mini(e)), "big": f"{e['n']}×"}) for e in w["did"]]
            self.week_films, self.week_numbers = w["films"], w["numbers"]

    @rx.event
    def pick_week(self, iso: str):
        self.week_iso = iso
        self._fill_cross()

    # ── where you were ─────────────────────────────────────────────────────

    def _fill_where(self):
        from . import countries, experiences_data, places_data, where_data
        habits, hobbies = _habits_bundle(), _movies_bundle()
        w = where_data.where(habits, hobbies, self.day_iso)
        self.where, self.where_city, self.where_why, self.where_own = w["label"], w["city"], w["why"], w["own"]
        self._where_until, self._where_still = w["until"], w["still"]
        country = places_data.city_countries(hobbies).get(w["city"], "") or w["label"].rsplit(", ", 1)[-1]
        self.where_flag = countries.flag(country)
        self.where_recent = where_data.recent(habits, hobbies)
        self.where_cities = experiences_data.names(hobbies, "Cities")

    @rx.var
    def where_is_new(self) -> bool:
        """The city typed isn't one of yours: the window asks its country too."""
        name = self.w_city.strip().lower()
        return bool(name) and name not in {c.lower() for c in self.where_cities}

    @rx.event
    def open_where(self):
        self.w_city = self.w_country = ""
        # today goes on until the next change; a past day is just that day, unless you say more
        self.w_until = self._where_until
        self.w_span = ("still" if self._where_still else "until" if self._where_until else "day") if self.where_own else (
            "still" if self.day_is_today else "day")
        self.where_open = True

    @rx.event
    def set_w_span(self, value: str | list[str]):
        if value in ("day", "until", "still"):
            self.w_span = value

    @rx.event
    def set_w_until(self, value: str):
        self.w_until = value

    @rx.event
    def set_where_open(self, value: bool):
        self.where_open = value

    @rx.event
    def set_w_city(self, value: str):
        self.w_city = value

    @rx.event
    def set_w_country(self, value: str):
        self.w_country = value

    @rx.event(background=True)
    async def save_where(self, city: str):
        """Where you were that day, for as long as the window says: written in the day's check-in at
        once. "" takes it off."""
        from . import experiences_data, places_data
        async with self:
            city = city.strip()
            if self.where_saving or (not city and not self.where_own):
                return
            if not live.configured():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            if city and self.w_span == "until" and self.w_until <= self.day_iso:
                yield toast.warning("Pick the last day you were there")
                return
            self.where_saving = True
            span = {"city_until": self.w_until if city and self.w_span == "until" else "",
                    "still_there": bool(city) and self.w_span == "still"}
            day, country = self.day_iso, self.w_country
            known = next((c for c in self.where_cities if c.lower() == city.lower()), "")
        try:
            if city and not known:
                countries = experiences_data.names(_movies_bundle(), "Countries")
                await live.save_changes(places_data.add({"name": city, "country": country, "been": "VISITED"}, False,
                                                        countries), f"Added in the app: {city}")
            await live.log_checkin(day, {"city": known or city, **span})
        except live.ServerError as err:
            async with self:
                self.where_saving = False
            yield toast.error(str(err)[:400], title="Couldn't save where you were", duration=12000)
            return
        _remember_checkin(day, {"city": known or city, **span})
        if city and not known:
            try:
                await live.refresh_places()
            except live.ServerError:
                pass
        async with self:
            self.where_saving = self.where_open = False
            self._fill_day()
        yield PlacesState.load

    @rx.event
    def open_day(self, iso: str):
        """A day in the calendar: the panel at the top shows it."""
        if not iso:
            return
        self.day_iso, self._day_pinned = iso, True
        self._fill_day()

    @rx.event
    def shift_day(self, days: int):
        import datetime as dt
        day = dt.date.fromisoformat(self.day_iso or _today_iso()) + dt.timedelta(days=days)
        if day > dt.date.today():
            return
        self.day_iso, self._day_pinned = day.isoformat(), True
        self._fill_day()

    @rx.event
    def go_today(self):
        self._day_pinned = False
        self._fill_day()

    @rx.event
    def log_on_day(self, habit_id: str, name: str):
        """'+ Log habit' on the day at the top."""
        item = next((i for i in self.day_items if i.id == habit_id), None)
        if self.day_future or (item is not None and item.done and not item.limit):
            return                                  # nothing to do: a future day, or already logged
        return HabitsState.log_day(habit_id, name, "now" if self.day_is_today else self.day_iso, "")

    # ── one log: its note and minutes ──────────────────────────────────────

    @rx.event
    def open_log(self, habit_id: str, name: str, colour: str):
        """A habit on the day at the top: its window."""
        self.log_id, self.log_name, self.log_colour = habit_id, name, colour
        self.log_entries = [LogEntry(**x) for x in habits_data.day_logs(_habits_bundle(), name, self.day_iso)]
        self.log_health = any(r.name == name and r.category == "Health" for r in self.rows) or any(
            x.distance or x.heart or x.calories for x in self.log_entries)
        self._log_start = [dataclasses.replace(x) for x in self.log_entries]
        self.log_open = True

    @rx.event
    def set_log_open(self, value: bool):
        self.log_open = value

    @rx.event
    def set_log(self, i: int, field: str, value: str):
        if field in ("time", "note", *habits_data.LOG_NUMBERS):
            self.log_entries = [dataclasses.replace(x, **{field: value}) if n == i else x
                                for n, x in enumerate(self.log_entries)]

    @rx.event
    def remove_log(self):
        """Remove it, from its window: it asks first."""
        self.log_open = False
        return HabitsState.ask(self.log_id, self.log_name, self.day_iso, "done", self.log_colour)

    @rx.event(background=True)
    async def save_log(self):
        """Write what changed in the note and the minutes to the Habits Log, at once: it's your entry."""
        async with self:
            if self.log_saving:
                return
            if not live.configured():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            name, day, changes = self.log_name, self.day_iso, []
            for old, new in zip(self._log_start, self.log_entries):
                props: dict[str, Any] = {}
                if new.note.strip() != old.note:
                    props["Notes"] = new.note.strip() or None
                if new.time != old.time and new.time:
                    props["Date"] = f"{day} {new.time}"
                for field, column in habits_data.LOG_NUMBERS.items():
                    value = getattr(new, field).strip()
                    if value != getattr(old, field):
                        try:
                            props[column] = float(value.replace(",", ".")) if value else None
                        except ValueError:
                            yield toast.error(f"{column} is a number", title="Not saved")
                            return
                if props and new.page_id.startswith("local-"):
                    yield toast.warning("This log is still being saved: try again in a few seconds")
                    return
                if props:
                    changes.append({"operation": "UPDATE", "database": "Habits Log", "item": new.page_id, "properties": props})
            if not changes:
                self.log_open = False
                return
            self.log_saving = True
        problem = ""
        try:
            await live.save_changes(changes, f"Edited in the app: {name}, {day}")
            _remember_log_edit(changes)
        except live.ServerError as err:
            problem = str(err)
        async with self:
            self.log_saving = False
            self.log_open = bool(problem)              # what you wrote stays there if it wasn't saved
        if problem:
            yield toast.error(problem, title="Couldn't save it")
        yield HabitsState.load

    # ── the check-in form ──────────────────────────────────────────────────

    @staticmethod
    def _level(value: str) -> int:
        try:
            return max(1, min(5, int(float(value) / 20 + 0.5)))
        except ValueError:
            return 0

    @rx.event
    def open_checkin(self, by_hand: bool = False):
        self._fill_form()
        self.f_by_hand = by_hand
        self.ci_open = True

    @rx.event(background=True)
    async def rate_day(self, side: str, level: int):
        """How work or life went that day, in one tap: saved at once."""
        async with self:
            if not live.configured():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            if self.ci_saving or level == getattr(self, f"{side}_level"):
                return
            day, field = self.day_iso, "work_satisfaction" if side == "work" else "satisfaction"
            self.ci_saving = True
            setattr(self, f"{side}_level", level)
        problem = ""
        try:
            await live.log_checkin(day, {field: level * 20})
            _remember_checkin(day, {field: level * 20})
        except live.ServerError as err:
            problem = str(err)
        async with self:
            self.ci_saving = False
        if problem:
            yield toast.error(problem, title="Couldn't save it")
        yield HabitsState.load

    @rx.event(background=True)
    async def toggle_logged(self):
        """The day's "logged" box: shown at once, taken back if the server refuses."""
        async with self:
            if not live.configured():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            if self.ci_saving or self.day_future:
                return
            day, wanted = self.day_iso, not self.day_logged
            self.ci_saving, self.day_logged = True, wanted
        problem = ""
        _remember_checkin(day, {"log_complete": wanted})
        try:
            await live.set_logged(day, wanted)
        except live.ServerError as err:
            problem = str(err)
            _remember_checkin(day, {"log_complete": not wanted})
        async with self:
            self.ci_saving = False
        if problem:
            yield toast.error(problem, title="Couldn't mark the day")
        yield HabitsState.load

    @rx.event(background=True)
    async def toggle_type(self, name: str):
        """A kind of day, on or off: shown at once and saved one after the other, so two quick taps both count.
        Saying what kind of day it was marks the day as logged."""
        async with self:
            if not live.configured():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            if self.day_future:
                return
            day = self.day_iso
            wanted = [n for n, _, _ in habits_data.DAY_TYPES if (n in self.day_types) != (n == name)]
            before = live.load_cache("habits")
            _remember_checkin(day, {"day_types": wanted or None, **({"log_complete": True} if wanted else {})})
            self._types_wait = {**self._types_wait, day: wanted}
            self._fill_day()
            if "day type" in self._saving:
                return                                  # the save under way takes this one too
            self._saving = [*self._saving, "day type"]
        yield HabitsState.load
        problem = ""
        while True:
            async with self:
                if problem or not self._types_wait:
                    self._types_wait = {}
                    self._saving = [x for x in self._saving if x != "day type"]
                    break
                day = next(iter(self._types_wait))
                kinds = list(self._types_wait[day])         # a plain list: what the state hands out can't be sent
                self._types_wait = {d: k for d, k in self._types_wait.items() if d != day}
            try:
                await live.save_day_types(day, kinds)
            except live.ServerError as err:
                problem = str(err)
        if problem:
            if before:
                live.save_cache("habits", before)
            yield toast.error(problem, title="Couldn't save the kind of day")
            yield HabitsState.load
        async for out in self._look_again():
            yield out

    @rx.event
    def show_by_hand(self):
        self.f_by_hand = True

    def _fill_form(self):
        self.f_sleep, self.f_wake, self.f_note = self.ci_sleep, self.ci_wake, self.ci_note
        if self.f_wake and len(self.f_wake.split(":")[0]) == 1:
            self.f_wake = "0" + self.f_wake               # the time field wants 08:00
        self._f_start = self._form()

    def _form(self) -> dict:
        return {"sleep_hours": self.f_sleep, "wakeup_time": self.f_wake, "note": self.f_note}

    @rx.event
    def set_ci_open(self, value: bool):
        self.ci_open = value

    @rx.event
    def set_f_sleep(self, value: str):
        self.f_sleep = value

    @rx.event
    def set_f_wake(self, value: str):
        self.f_wake = value

    @rx.event
    def set_f_note(self, value: str):
        self.f_note = value

    @rx.event(background=True)
    async def save_checkin(self):
        """Write the fields that changed to the day's Daily Check-In (at once: it's your entry)."""
        async with self:
            if self.ci_saving:
                return
            if not live.configured():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            form, start, day = self._form(), dict(self._f_start), self.day_iso
            changed = {k: v for k, v in form.items() if v != start.get(k)}
            fields: dict[str, Any] = {}
            for key, value in changed.items():
                if key == "sleep_hours":
                    if str(value).strip():
                        fields[key] = str(value).strip()
                elif key == "wakeup_time":
                    if value:
                        fields[key] = value
                else:
                    fields[key] = value
            if not fields:
                self.ci_open = False
                return
            self.ci_saving = True
        try:
            await live.log_checkin(day, fields)
        except live.ServerError as err:
            async with self:
                self.ci_saving = False
            yield toast.error(str(err), title="Couldn't save the check-in")
            return
        _remember_checkin(day, fields)
        async with self:
            self.ci_saving, self.ci_open = False, False
        yield toast.success("Saved to your Daily Check-In", title=f"Check-in: {_day_label(day)}")
        yield HabitsState.load
        try:
            bundles = await live.fetch_all(["habits"])
            live.save_cache("habits", bundles["habits"])
        except live.ServerError:
            return
        yield HabitsState.load

    @rx.event
    def set_category(self, name: str):
        """The filter chips: one category, or "" for all."""
        self.category = "" if name == self.category else name
        self.by_type = False
        return HabitsState.load

    @rx.event
    def show_types(self):
        """The last chip: the calendar shows what kind of day each was (all the habits stay below)."""
        self.by_type = not self.by_type
        self.category = self.selected = ""
        return HabitsState.load


# ── About me ───────────────────────────────────────────────────────────────

@dataclasses.dataclass
class Chip:
    icon: str = ""
    text: str = ""


@dataclasses.dataclass
class KeyValue:
    key: str = ""
    value: str = ""


@dataclasses.dataclass
class Language:
    name: str = ""
    level: str = ""
    dots: int = 0


@dataclasses.dataclass
class NowItem:
    icon: str = ""
    title: str = ""
    sub: str = ""


@dataclasses.dataclass
class Item:
    kind: str = ""
    text: str = ""


@dataclasses.dataclass
class Section:
    heading: str = ""
    bullets: list[Item] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Direction:
    key: str = ""
    name: str = ""
    colour: str = ""
    icon: str = ""
    found: bool = False
    summary: str = ""
    count: str = ""
    sections: list[Section] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Horizon:
    name: str = ""
    colour: str = ""
    count: int = 0
    width: str = ""


@dataclasses.dataclass
class PriorityItem:
    rank: str = ""
    title: str = ""
    desc: str = ""
    horizon: str = ""


@dataclasses.dataclass
class PriorityCell:
    rank: str = ""
    title: str = ""


@dataclasses.dataclass
class PriorityGroup:
    group: str = ""
    colour: str = ""
    count: int = 0
    top: str = ""
    bullets: list[PriorityItem] = dataclasses.field(default_factory=list)
    cells: list[list[PriorityCell]] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class MonthCell:
    state: str = ""
    colour: str = ""


@dataclasses.dataclass
class Limit:
    title: str = ""
    text: str = ""
    hardness: str = ""
    when: str = ""
    applies: str = ""
    unless: str = ""
    cells: list[MonthCell] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Preference:
    title: str = ""
    desc: str = ""
    strength: str = ""
    dots: int = 0
    applies: str = ""


@dataclasses.dataclass
class Rule:
    title: str = ""
    desc: str = ""


def _direction(d: dict) -> Direction:
    return Direction(key=d["key"], name=d["name"], colour=d["colour"], icon=d["icon"], found=d["found"],
                     summary=d["summary"], count=d["count"],
                     sections=[Section(heading=s["heading"], bullets=[Item(**i) for i in s["bullets"]])
                               for s in d["sections"]])


class AboutState(AppState):
    sample: bool = True
    person: str = ""
    tagline: str = ""
    chips: list[Chip] = []
    identity: list[KeyValue] = []
    languages: list[Language] = []
    now: list[NowItem] = []
    directions: list[Direction] = []
    current: Direction = Direction()
    priorities_total: int = 0
    horizons: list[Horizon] = []
    groups: list[PriorityGroup] = []
    months: list[str] = []
    limits: list[Limit] = []
    preferences: list[Preference] = []
    rules: list[Rule] = []
    missing_pages: list[str] = []
    _picked: str = ""

    @rx.event
    def load(self):
        saved = live.load_cache("about") if live.configured() else None
        view = about_data.analyze(saved) if saved else {"has_data": False}
        self.sample = not view.get("has_data")
        if self.sample:
            view = about_data.analyze(sample.about_bundle())
        prof = view["profile"]
        self.person, self.tagline = prof["name"], prof["tagline"]
        self.chips = [Chip(**c) for c in prof["chips"]]
        self.identity = [KeyValue(**i) for i in prof["identity"]]
        self.languages = [Language(**lang) for lang in prof["languages"]]
        self.now = [NowItem(**n) for n in prof["now"]]
        self.directions = [_direction(d) for d in view["directions"]]
        self.priorities_total = view["priorities_total"]
        self.horizons = [Horizon(**h) for h in view["horizons"]]
        self.groups = [PriorityGroup(group=g["group"], colour=g["colour"], count=g["count"], top=g["top"],
                                     bullets=[PriorityItem(**i) for i in g["bullets"]],
                                     cells=[[PriorityCell(**c) for c in col] for col in g["cells"]])
                       for g in view["groups"]]
        self.months = view["months"]
        self.limits = [Limit(**{**lim, "cells": [MonthCell(**c) for c in lim["cells"]]}) for lim in view["limits"]]
        self.preferences = [Preference(**p) for p in view["preferences"]]
        self.rules = [Rule(**r) for r in view["rules"]]
        self.missing_pages = [m for m in view.get("missing", []) if m.endswith("Direction") or m == "Profile"]
        if self._picked:
            self._pick(self._picked)

    def _pick(self, key: str):
        self._picked = key
        self.current = next((d for d in self.directions if d.key == key), Direction(name=key.title()))

    @rx.event
    def pick(self, key: str):
        self._pick(key)


# ── one habit's page ───────────────────────────────────────────────────────

class HabitPage(HabitsState):
    """/habits/<name> (old links): open Habits with that habit selected."""

    @rx.event
    def open(self):
        key = str(self.router.page.params.get("habit", "") or "")
        if key in ("sleep", "screen", "analysis"):
            self.selected = ""
            self.show(key)
            return rx.redirect("/habits")
        self.view = "habits"
        self.selected = key if key and self._fill_detail(key) else ""
        return rx.redirect("/habits")


# ── Hobbies ────────────────────────────────────────────────────────────────

@dataclasses.dataclass
class WeekSquare:
    colour: str = ""
    tip: str = ""


@dataclasses.dataclass
class Hobby:
    name: str = ""
    url: str = ""
    status_label: str = ""
    scheme: str = "gray"
    category: str = ""
    colour: str = ""
    icon_kind: str = ""
    icon: str = ""
    goal: str = ""
    extra: str = ""
    habit_name: str = ""
    habit_slug: str = ""
    habit_text: str = ""
    habit_scheme: str = "gray"
    weeks: list[WeekSquare] = dataclasses.field(default_factory=list)       # the last 12 weeks
    weeks_from: str = ""
    lately: str = ""


@dataclasses.dataclass
class HobbyGroup:
    title: str = ""
    active: bool = False
    hobbies: list[Hobby] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Book:
    title: str = ""
    author: str = ""
    verdict: str = ""
    scheme: str = "gray"
    category: str = ""
    url: str = ""


@dataclasses.dataclass
class Shelf:
    title: str = ""
    size: int = 0
    books: list[Book] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Film:
    title: str = ""
    url: str = ""
    poster: str = ""
    meta: str = ""
    stars: str = ""
    date: str = ""
    comment: str = ""


@dataclasses.dataclass
class MovieCard:
    id: str = ""
    title: str = ""
    url: str = ""
    poster: str = ""
    big: str = ""
    year_text: str = ""
    directors: str = ""
    countries: str = ""
    genres: str = ""
    language: str = ""
    runtime_text: str = ""
    stars: str = ""
    last: str = ""
    first: str = ""
    times: int = 0
    rewatched: bool = False
    comment: str = ""
    meta: str = ""


@dataclasses.dataclass
class Pick:
    """A film you haven't seen, from your watchlist."""
    key: str = ""
    tmdb: int = 0
    title: str = ""
    year_text: str = ""
    directors: str = ""
    genres: str = ""
    countries: str = ""
    language: str = ""
    runtime_text: str = ""
    overview: str = ""
    poster: str = ""
    big: str = ""
    link: str = ""
    note: str = ""                                    # when you added it


def _pick(f: dict, where: str, i: int) -> "Pick":
    year = f.get("year")
    runtime = f.get("runtime")
    note = f"added {_added(f['added'])}" if f.get("added") else ""
    return Pick(key=f"{where}-{i}", tmdb=int(f.get("tmdb") or 0), title=f.get("title") or "", year_text=str(year) if year else "",
                directors=", ".join(f.get("directors") or []), genres=", ".join(f.get("genres") or []),
                countries=", ".join(f.get("countries") or []), language=f.get("language") or "",
                runtime_text=f"{runtime} min" if runtime else "", overview=f.get("overview") or "",
                poster=pics.small(f.get("poster")), big=pics.big(f.get("poster")), link=f.get("link") or "",
                note=note)


def _added(day: str) -> str:
    try:
        return time.strftime("%-d %b %Y", time.strptime(day[:10], "%Y-%m-%d"))
    except ValueError:
        return day


@dataclasses.dataclass
class Bar2:
    name: str = ""
    films: int = 0
    avg: str = ""


def _export_file(z, name: str) -> str:
    """A file from Letterboxd's export .zip. The export also has deleted/ and orphaned/ folders
    with files of the same name (often empty): the one at the top, else the longest, is yours."""
    found = [m for m in z.namelist() if m.rsplit("/", 1)[-1].lower() == name]
    mine = [m for m in found if not re.search(r"(^|/)(deleted|orphaned)/", m.lower())] or found
    if not mine:
        return ""
    best = min(mine, key=lambda m: (m.count("/"), -z.getinfo(m).file_size))
    return z.read(best).decode("utf-8", "replace")


def _movies_bundle() -> dict:
    saved = live.load_cache("hobbies") if live.configured() else None
    return saved if saved and (saved.get("rows") or {}).get("Movies") else sample.hobbies_bundle()


def _synced(message: str) -> tuple[int, int, int]:
    """(written, waiting in To review, failed) from the server's sync answer; servers that only
    propose say "Proposed N change(s)"."""
    m = re.match(r"Synced (\d+), (\d+) to review(?:, (\d+) failed)?", message)
    if m:
        return int(m[1]), int(m[2]), int(m[3] or 0)
    return 0, sum(int(n) for n in re.findall(r"^Proposed (\d+) change", message, re.M)), 0


def _card(f: dict) -> "MovieCard":
    kept = {k: v for k, v in f.items() if k in MovieCard.__dataclass_fields__}
    return MovieCard(**{**kept, "poster": pics.small(f["poster"]), "big": pics.big(f["poster"])})


class HobbiesState(AppState):
    sample: bool = True
    posters: list[MovieCard] = []
    subtitle: str = ""
    groups: list[HobbyGroup] = []
    shelves: list[Shelf] = []
    book_count: int = 0
    films: list[Film] = []
    film_count: int = 0
    film_avg: str = ""
    film_month: int = 0
    per_month: list[dict[str, Any]] = []
    syncing: bool = False
    sync_note: str = ""
    _icons_tried: bool = False

    @rx.event
    def load(self):
        note = (live.load_cache("letterboxd") or {})
        if note.get("at") and not self.sync_note:
            when = time.strftime("%-d %b, %H:%M", time.localtime(note["at"]))
            self.sync_note = f"Synced {when}" if note.get("ok") else ""
        saved = live.load_cache("hobbies") if live.configured() else None
        from . import hobbies_data
        view = hobbies_data.analyze(saved, _habits_bundle()) if saved else {"has_data": False}
        self.sample = not view.get("has_data")
        if self.sample:
            view = hobbies_data.analyze(sample.hobbies_bundle(), sample.bundle())
        self.subtitle = view["subtitle"]
        self.groups = [HobbyGroup(title=g["title"], active=g["title"] == "Active", hobbies=[
            Hobby(**{**{k: v for k, v in _face(h).items() if k in Hobby.__dataclass_fields__},
                     "weeks": [WeekSquare(**w) for w in h["weeks"]]}) for h in g["hobbies"]])
                       for g in view["groups"]]
        self.shelves = [Shelf(title=s["title"], size=s["count"], books=[Book(**b) for b in s["books"]])
                        for s in view["shelves"]]
        self.book_count = view["books"]
        self.films = [Film(**{k: v for k, v in f.items() if k in Film.__dataclass_fields__}) for f in view["films"]]
        self.film_count, self.film_avg, self.film_month = view["film_count"], view["avg"], view["this_month"]
        self.per_month = view["per_month"]
        from . import movies_data
        self.posters = [_card(f) for f in movies_data.films(_movies_bundle()) if f["poster"]][:14]
        wanted = [h["icon"] for g in view["groups"] for h in g["hobbies"] if h["icon_kind"] == "notion"]
        if icons.missing(wanted) and not self._icons_tried:
            self._icons_tried = True
            return HobbiesState.get_icons(wanted)

    @rx.event(background=True)
    async def warm_pictures(self):
        """After a refresh: keep a copy of every cover and poster, so the pages open with them."""
        rows = (live.load_cache("hobbies") or {}).get("rows") or {}
        urls = [u for name, prop in (("Books", "Cover"), ("Movies", "Poster")) for r in rows.get(name) or []
                for u in ((r.get("properties") or {}).get(prop) or []) if isinstance(u, str)]
        await pics.warm(urls)

    @rx.event(background=True)
    async def get_icons(self, names: list[str]):
        if await icons.fetch(names):
            yield HobbiesState.load

    @rx.event(background=True)
    async def sync_letterboxd(self, asked: bool = True):
        """Letterboxd → Movies. The server writes your diary's changes at once; only uncertain
        matches wait in To review. On its own after a refresh (at most hourly, quietly), or when
        you press Sync."""
        async with self:
            if _running(self, "sync") or not live.configured():
                if asked and not live.configured():
                    yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            last = (live.load_cache("letterboxd") or {}).get("at", 0)
            if not asked and time.time() - last < 3600:
                return
            _starts(self, "sync")
            self.syncing = True
        try:
            message = await live.sync_letterboxd()
            ok = True
        except live.ServerError as err:
            message, ok = str(err), False
        live.save_cache("letterboxd", {"at": time.time(), "message": message[:500], "ok": ok})
        written, waiting, failed = _synced(message) if ok else (0, 0, 0)
        when = time.strftime("%-d %b, %H:%M")
        async with self:
            self.syncing = False
            self.sync_note = "Couldn't sync" if not ok else f"Synced {when}" + (
                f" · {waiting} to review" if waiting else "") + (f" · {failed} failed" if failed else "")
        if not ok:
            if asked:
                yield toast.error(message[:300], title="Couldn't sync Letterboxd")
            return
        if written or waiting:
            parts = ([f"{written} change{'s' if written != 1 else ''} saved to Notion"] if written else []) + (
                [f"{waiting} to check in To review"] if waiting else [])
            yield toast.success(" · ".join(parts), title="Letterboxd")
            try:
                for name, bundle in (await live.fetch_all(["hobbies", "habits", "review"])).items():
                    live.save_cache(name, bundle)
            except live.ServerError:
                pass
            yield HobbiesState.load
            yield MoviesState.load
            yield HabitsState.load
            yield ReviewState.load
        elif asked:
            yield toast.info("Nothing new in your diary", title="Letterboxd")


# ── To review ──────────────────────────────────────────────────────────────

@dataclasses.dataclass
class Field:
    key: str = ""
    before: str = ""
    value: str = ""
    edited: bool = False


@dataclasses.dataclass
class ReviewItem:
    n: int = 0
    op: str = ""
    db: str = ""
    name: str = ""
    fields: list[Field] = dataclasses.field(default_factory=list)
    body: str = ""
    body_count: str = ""
    warnings: list[str] = dataclasses.field(default_factory=list)
    edited: bool = False
    needs_confirm: bool = False
    url: str = ""
    row_edited: str = ""
    rewrites: bool = False
    counts: str = ""                           # "3 added, 2 changed", once its page was read


@dataclasses.dataclass
class DiffLine:
    kind: str = ""                             # box | item | sub | text
    text: str = ""
    url: str = ""
    done: bool = False
    state: str = ""                            # same | added | changed | removed
    before: str = ""


@dataclasses.dataclass
class DiffProp:
    name: str = ""
    value: str = ""
    before: str = ""
    state: str = ""
    edited: bool = False
    url: str = ""


@dataclasses.dataclass
class DiffSection:
    title: str = ""
    state: str = ""
    lines: list[DiffLine] = dataclasses.field(default_factory=list)
    gone: list[DiffLine] = dataclasses.field(default_factory=list)
    many: bool = False                         # too many removed lines to show at once


@dataclasses.dataclass
class DiffPage:
    n: int = 0
    title: str = ""
    is_new: bool = False
    counts: str = ""
    props: list[DiffProp] = dataclasses.field(default_factory=list)
    sections: list[DiffSection] = dataclasses.field(default_factory=list)
    gone: list[DiffLine] = dataclasses.field(default_factory=list)
    many: bool = False
    warnings: list[str] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Batch:
    id: str = ""
    when: str = ""
    by: str = ""
    reason: str = ""
    summary: str = ""
    size: int = 0
    ids: list[int] = dataclasses.field(default_factory=list)
    changes: list[ReviewItem] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class DoneItem:
    n: int = 0
    op: str = ""
    db: str = ""
    name: str = ""
    when: str = ""
    url: str = ""


class ReviewState(AppState):
    sample: bool = True
    count: int = 0
    subtitle: str = ""
    batches: list[Batch] = []
    done: list[DoneItem] = []
    busy: list[int] = []                       # queue numbers being approved or declined
    # the confirmation window (approve all, a guarded change, or decline with a reason)
    ask_open: bool = False
    ask_action: str = ""                       # approve | approve-confirmed | reject
    ask_ids: list[int] = []
    ask_title: str = ""
    ask_text: str = ""
    ask_reason: str = ""
    # the change that's open, as its page
    open_n: int = 0
    page: DiffPage = DiffPage()
    page_problem: str = ""
    shown_gone: list[str] = []                 # sections whose removed lines are open
    shown_why: list[str] = []                  # batches whose request is open
    _reading: bool = False

    def _changes(self) -> dict:
        return sample.changes() if self.sample else live.load_cache("review-changes") or {}

    @rx.event
    def load(self):
        from . import change_data, review_data
        saved = live.load_cache("review") if live.configured() else None
        view = review_data.analyze(saved) if saved else {"has_data": False}
        self.sample = not view.get("has_data")
        if self.sample:
            view = review_data.analyze(sample.review_bundle())
        self.count = view["count"]
        self.subtitle = f"{view['count']} waiting" if view["count"] else "Nothing waiting"
        known = self._changes()

        def counts(i: dict) -> str:
            got = known.get(str(i["n"])) or {}
            return change_data.view(got["page"])["counts"] if got.get("edited") == i["row_edited"] else ""
        self.batches = [Batch(id=b["id"], when=b["when"], by=b["by"], reason=b["reason"], summary=b["summary"], size=len(b["items"]),
                              ids=[i["n"] for i in b["items"]],
                              changes=[ReviewItem(**{k: v for k, v in i.items()
                                                     if k in ReviewItem.__dataclass_fields__ and k != "fields"},
                                                  fields=[Field(**f) for f in i["fields"]], counts=counts(i),
                                                needs_confirm=any("explicit yes" in w for w in i["warnings"]))
                                     for i in b["items"]])
                        for b in view["batches"]]
        self.done = [DoneItem(**d) for d in view["done"]]
        waiting = [i.n for b in self.batches for i in b.changes]
        if self.open_n not in waiting:
            self.open_n = waiting[0] if len(waiting) == 1 else 0
        if self.open_n:
            self._show_change(self.open_n)
        if not self.sample and "review" in str(self.router.page.path) and any(not i.counts for b in self.batches for i in b.changes):
            return ReviewState.read_changes

    # ── a change, as its page ─────────────────────────────────────────────

    def _show_change(self, n: int) -> bool:
        from . import change_data
        got = self._changes().get(str(n))
        if not got:
            self.page = DiffPage()
            return False
        v = change_data.view(got["page"])

        def lines(found: list[dict]) -> list[DiffLine]:
            return [DiffLine(**{k: x[k] for k in ("kind", "text", "url", "done", "state", "before")}) for x in found]
        from .review_data import _warning
        self.page = DiffPage(n=n, title=v["title"], is_new=v["create"], counts=v["counts"], props=[DiffProp(**p) for p in v["props"]],
                             sections=[DiffSection(title=s["title"], state=s["state"], lines=lines(s["lines"]), gone=lines(s["gone"]),
                                                   many=change_data.many(s["gone"])) for s in v["sections"]],
                             gone=lines(v["gone"]), many=change_data.many(v["gone"]), warnings=[_warning(w) for w in v["warnings"]])
        return True

    @rx.event
    def open_change(self, n: int):
        self.shown_gone, self.page_problem = [], ""
        self.open_n = 0 if n == self.open_n else n
        if self.open_n and (not self._show_change(n) or not self.sample):
            return ReviewState.read_change(n)

    async def _read_change(self, n: int) -> str:
        """Returns what went wrong, or ""."""
        try:
            got = await live.change(n)
        except live.ServerError as err:
            text = str(err)
            return "Update the server on the Jetson to see the whole page" if "`change`" in text or "nknown tool" in text else text[:300]
        edited = next((i.row_edited for b in self.batches for i in b.changes if i.n == n), "")
        waiting = {str(i.n) for b in self.batches for i in b.changes}
        live.save_cache("review-changes", {**{k: v for k, v in (live.load_cache("review-changes") or {}).items() if k in waiting},
                                           str(n): {"edited": edited, "page": got}})
        return ""

    @rx.event(background=True)
    async def read_change(self, n: int):
        """The one you opened, as it is now."""
        problem = await self._read_change(n)
        async with self:
            if self.open_n == n:
                self.page_problem = problem
                self._show_change(n)

    @rx.event(background=True)
    async def read_changes(self):
        """The others, one after the other, to say how much each changes."""
        async with self:
            if self._reading:
                return
            self._reading = True
            todo = [i.n for b in self.batches for i in b.changes if not i.counts]
        problem = ""
        for n in todo:
            problem = await self._read_change(n)
            if problem:
                break
            yield ReviewState.fill_counts
        async with self:
            self._reading = False

    @rx.event
    def fill_counts(self):
        from . import change_data
        known = self._changes()
        self.batches = [dataclasses.replace(b, changes=[dataclasses.replace(
            i, counts=change_data.view(known[str(i.n)]["page"])["counts"] if (known.get(str(i.n)) or {}).get("edited") == i.row_edited else i.counts)
            for i in b.changes]) for b in self.batches]
        if self.open_n and self.page.n != self.open_n:
            self._show_change(self.open_n)

    @rx.event
    def toggle_gone(self, title: str):
        self.shown_gone = [x for x in self.shown_gone if x != title] if title in self.shown_gone else [*self.shown_gone, title]

    @rx.event
    def toggle_why(self, batch: str):
        self.shown_why = [x for x in self.shown_why if x != batch] if batch in self.shown_why else [*self.shown_why, batch]

    # ── deciding ──────────────────────────────────────────────────────────

    @rx.event
    def approve_one(self, n: int, name: str, needs_confirm: bool):
        if needs_confirm:
            self.ask_action, self.ask_ids = "approve-confirmed", [n]
            self.ask_title = f"Approve #{n}?"
            self.ask_text = (f"“{name}” closes or deletes something, or changes a date, so it needs your explicit yes. "
                             "It's written to Notion as soon as you approve.")
            self.ask_open = True
            return
        return ReviewState.decide("approve", [n], "")

    @rx.event
    def approve_batch(self, ids: list[int]):
        self.ask_action, self.ask_ids = "approve", list(ids)
        self.ask_title = f"Approve all {len(ids)}?"
        self.ask_text = "Each change is written to Notion as its page shows."
        self.ask_open = True

    @rx.event
    def reject_some(self, ids: list[int], label: str):
        self.ask_action, self.ask_ids, self.ask_reason = "reject", list(ids), ""
        self.ask_title = f"Decline {label}?"
        self.ask_text = "Nothing is written. A reason helps the assistant next time (optional)."
        self.ask_open = True

    @rx.event
    def set_ask_open(self, value: bool):
        self.ask_open = value

    @rx.event
    def set_ask_reason(self, value: str):
        self.ask_reason = value

    @rx.event
    def ask_yes(self):
        self.ask_open = False
        return ReviewState.decide(self.ask_action, list(self.ask_ids), self.ask_reason)

    @rx.event(background=True)
    async def decide(self, action: str, ids: list[int], reason: str):
        """Approve (then apply) or decline queue rows: your own decision, made on this page."""
        async with self:
            if set(ids) & set(self.busy):
                return
            if not live.configured():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.busy = self.busy + list(ids)
            order = [i.n for b in self.batches for i in b.changes]
            onward = next((n for n in order[order.index(self.open_n) + 1:] if n not in ids), 0) if self.open_n in ids and self.open_n in order else 0
        label = f"#{ids[0]}" if len(ids) == 1 else f"{len(ids)} changes"
        written: list[int] = []
        try:
            if action == "reject":
                await live.reject(ids, reason.strip())
                title, message = f"Declined {label}", "Nothing was written"
            else:
                said = []
                for n in ids:                       # one at a time: each shows as done when it is, and if one fails the rest still wait
                    await live.approve([n], confirmed=action == "approve-confirmed")
                    said.append(await live.apply([n]))
                    written.append(n)
                    async with self:
                        self.busy = [x for x in self.busy if x != n]
                        self.batches = [dataclasses.replace(b, size=len(left), ids=[i.n for i in left], changes=left) for b in self.batches
                                        if (left := [i for i in b.changes if i.n != n])]
                        self.count = sum(b.size for b in self.batches)
                failed = [line for text in said for line in text.splitlines() if "FAILED" in line or "NOT applied" in line]
                if failed:
                    raise live.ServerError(" ".join(failed))
                title = f"Applied {label}"
                message = " ".join(line.strip() for line in said[0].splitlines()[:3] if line.strip())[:300] if len(said) == 1 else "All written to Notion"
        except live.ServerError as err:
            async with self:
                self.busy = [n for n in self.busy if n not in ids]
            if action != "reject" and ("answer in time" in str(err) or "still being saved" in str(err)):
                yield toast.warning("The server is still writing it. Look again in a minute, no need to approve it again.", title="Taking long", duration=12000)
            else:
                done = f" ({len(written)} of {len(ids)} were written)" if written and len(ids) > 1 else ""
                yield toast.error(str(err)[:400], title=f"Couldn't finish {label}{done}", duration=12000)
            yield ReviewState.reload
            return
        yield toast.success(message, title=title)
        # what was just written shows at once: films, books, habits and their numbers too
        names = ["review"] if action == "reject" else ["review", "hobbies", "habits", "network", "direction"]
        try:
            for name, bundle in (await live.fetch_all(names)).items():
                live.save_cache(name, bundle)
        except live.ServerError:
            pass
        async with self:
            self.busy = [n for n in self.busy if n not in ids]
        yield ReviewState.load
        if onward:                                  # the next one opens by itself
            yield ReviewState.open_change(onward)
        if action != "reject":
            yield HabitsState.load
            yield HobbiesState.load
            yield MoviesState.load
            yield BooksState.load
            yield ExperiencesState.load
            yield PlacesState.load

    @rx.event(background=True)
    async def reload(self):
        """Fetch the queue again (after a refusal, so the page shows what's really there)."""
        try:
            bundles = await live.fetch_all(["review"])
            live.save_cache("review", bundles["review"])
        except live.ServerError:
            return
        yield ReviewState.load


# ── Movies (/hobbies/movies) ───────────────────────────────────────────────

class MoviesState(AppState):
    sample: bool = True
    films: list[MovieCard] = []
    count: int = 0
    watches: int = 0
    rewatched: int = 0
    avg: str = ""
    hours: str = ""
    avg_runtime: str = ""
    this_month: int = 0
    per_month: list[dict[str, Any]] = []
    ratings: list[dict[str, Any]] = []
    genres: list[dict[str, Any]] = []
    decades: list[dict[str, Any]] = []
    languages: list[dict[str, Any]] = []
    directors: list[Bar2] = []
    favourites: str = ""
    # your watchlist
    picks: list[Pick] = []
    picks_size: int = 0
    picks_genres: list[str] = []
    picks_genre: str = ""
    _picks_data: dict = {}
    picks_loading: bool = False
    picks_note: str = ""
    pick_open: bool = False
    pick: Pick = Pick()
    films_all: bool = False
    # the film window
    film_open: bool = False
    film: MovieCard = MovieCard()
    film_notes: str = ""
    film_notes_loading: bool = False
    _notes: dict[str, str] = {}

    @rx.event
    def load(self):
        from . import movies_data
        saved = live.load_cache("hobbies") if live.configured() else None
        view = movies_data.analyze(saved) if saved else {"has_data": False}
        self.sample = not view.get("has_data")
        if self.sample:
            view = movies_data.analyze(sample.hobbies_bundle())
        self.films = [_card(f) for f in view["films"]]
        for key in ("count", "watches", "rewatched", "avg", "hours", "avg_runtime", "this_month", "per_month",
                    "ratings", "genres", "decades", "languages"):
            setattr(self, key, view[key])
        self.directors = [Bar2(**d) for d in view["directors"]]
        self.favourites = ", ".join(view["favourites"])
        self._show_picks(live.load_cache("watchlist") if not self.sample else sample.watchlist())
        fetched = (live.load_cache("watchlist") or {}).get("at", 0)
        if not self.sample and live.configured() and time.time() - fetched > 24 * 3600 and not self.picks_loading:
            return MoviesState.fetch_picks
        wanted = str(self.router.page.params.get("film", "") or "")
        if wanted:
            return MoviesState.open_film(wanted)

    # ── your watchlist ──────────────────────────────────────────────────────

    def _show_picks(self, data: dict | None):
        data = data or {}
        self._picks_data = data
        films = data.get("films") or []
        self.picks_genres = [g for g, _ in Counter(g for f in films for g in f.get("genres") or []).most_common(8)]
        if self.picks_genre not in self.picks_genres:
            self.picks_genre = ""
        self.picks_size = data.get("size", len(films))
        self.picks = [_pick(f, "w", i) for i, f in enumerate(films)
                      if not self.picks_genre or self.picks_genre in (f.get("genres") or [])]

    @rx.event
    def set_picks_genre(self, genre: str):
        self.picks_genre = "" if genre == self.picks_genre else genre
        self._show_picks(self._picks_data)

    @rx.event
    def toggle_films_all(self):
        self.films_all = not self.films_all

    @rx.event(background=True)
    async def fetch_picks(self):
        """The watchlist from the server (the first time can take a minute: TMDB lookups)."""
        async with self:
            if self.picks_loading or not live.configured():
                return
            self.picks_loading, self.picks_note = True, ""
        try:
            data = await live.movie_watchlist()
        except live.ServerError as err:
            async with self:
                self.picks_loading, self.picks_note = False, str(err)[:200]
            return
        live.save_cache("watchlist", {**data, "at": time.time()})
        async with self:
            self.picks_loading = False
            self._show_picks(data)

    @rx.event
    def open_pick(self, key: str):
        found = next((p for p in self.picks if p.key == key), None)
        if found is not None:
            self.pick, self.pick_open = found, True

    @rx.event
    def set_pick_open(self, value: bool):
        self.pick_open = value

    @rx.event
    def open_film(self, film_id: str):
        film = next((f for f in self.films if f.id == film_id), None)
        if film is None:
            return
        self.film, self.film_open = film, True
        self.film_notes = self._notes.get(film_id, "")
        if film_id not in self._notes and live.configured() and not self.sample:
            self.film_notes_loading = True
            return MoviesState.load_notes(film_id)

    @rx.event
    def set_film_open(self, value: bool):
        self.film_open = value

    # ── importing Letterboxd's export (the whole diary) ──────────────────

    import_open: bool = False
    importing: bool = False
    import_note: str = ""
    import_failed: bool = False
    _diary: str = ""
    _reviews: str = ""
    _watchlist: str = ""

    @rx.event
    def set_import_open(self, value: bool):
        self.import_open = value

    @rx.event
    async def handle_export(self, files: list[rx.UploadFile]):
        """The export as dropped: the .zip Letterboxd gives, or diary.csv (and reviews.csv)."""
        import io
        import zipfile
        diary = reviews = watchlist = ""
        for f in files:
            data = await f.read()
            name = (f.name or "").lower()
            if name.endswith(".zip"):
                try:
                    with zipfile.ZipFile(io.BytesIO(data)) as z:
                        diary, reviews = _export_file(z, "diary.csv"), _export_file(z, "reviews.csv")
                        watchlist = _export_file(z, "watchlist.csv")
                except zipfile.BadZipFile:
                    return toast.error("That .zip couldn't be opened", title="Letterboxd export")
            elif name.endswith("reviews.csv"):
                reviews = data.decode("utf-8", "replace")
            elif name.endswith("watchlist.csv"):
                watchlist = data.decode("utf-8", "replace")
            elif name.endswith(".csv"):
                diary = data.decode("utf-8", "replace")
        if not diary:
            return toast.warning("No diary.csv in what you dropped: drop the .zip from Letterboxd",
                                    title="Letterboxd export")
        self._diary, self._reviews, self._watchlist = diary, reviews, watchlist
        return MoviesState.send_export

    @rx.event(background=True)
    async def send_export(self):
        async with self:
            if self.importing:
                return
            if not live.configured():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.importing = True
            diary, reviews, watchlist = self._diary, self._reviews, self._watchlist
        try:
            message = await live.import_letterboxd(diary, reviews, watchlist)
            ok = True
        except live.ServerError as err:
            message, ok = str(err), False
        async with self:
            self.importing = False
            if ok:
                self._diary = self._reviews = self._watchlist = ""
        if not ok:
            async with self:
                self.import_note, self.import_failed = message[:300], True
            yield toast.error(message[:300], title="Couldn't import the export")
            return
        async with self:
            self.import_note, self.import_failed = message.split(":")[0][:200], False
        yield toast.success(message[:300], title="Letterboxd export", duration=10000)
        # follow the server's background job until it's done
        import asyncio
        for _ in range(240):                                  # up to 20 minutes
            await asyncio.sleep(5)
            try:
                st = await live.letterboxd_status()
            except live.ServerError:
                continue
            state = st.get("state", "")
            async with self:
                if state == "running":
                    self.import_note = "Importing… " + (st.get("message") or "")
                elif state == "done":
                    self.import_note = (f"Done: {st.get('proposed', 0)} changes are waiting in To review"
                                        if st.get("proposed") else "Done: " + (st.get("message") or "nothing new"))
                elif state == "failed":
                    self.import_note, self.import_failed = "The import stopped: " + (st.get("message") or "?"), True
            if state in ("done", "failed"):
                if state == "done":
                    yield MoviesState.fetch_picks           # the watchlist may be new
                if state == "done" and st.get("proposed"):
                    try:
                        bundles = await live.fetch_all(["review"])
                        live.save_cache("review", bundles["review"])
                    except live.ServerError:
                        pass
                    yield ReviewState.load
                    yield toast.success(f"{st.get('proposed')} changes in To review", title="Letterboxd import")
                elif state == "failed":
                    yield toast.error(st.get("message", "")[:300], title="The Letterboxd import stopped",
                                         duration=15000)
                return

    @rx.event(background=True)
    async def load_notes(self, film_id: str):
        """The film's page text in Notion (your notes), fetched when its window opens."""
        try:
            page = await live.fetch_item(film_id)
            text = ((page or {}).get("content") or "").strip()
        except live.ServerError:
            text = ""
        async with self:
            self._notes = {**self._notes, film_id: text}
            if self.film.id == film_id:
                self.film_notes = text
            self.film_notes_loading = False


# ── Books ─────────────────────────────────────────────────────────────────

@dataclasses.dataclass
class BookCard:
    id: str = ""
    title: str = ""
    url: str = ""
    author: str = ""
    status: str = ""
    verdict: str = ""
    verdict_raw: str = ""
    scheme: str = "gray"
    category: str = ""
    language: str = ""
    isbn: str = ""
    cover: str = ""
    big: str = ""
    year_text: str = ""
    pages: int = 0
    page: int = 0
    pct: int = 0
    progress: str = ""
    subjects: str = ""
    why: str = ""
    started_text: str = ""
    finished_text: str = ""
    since: str = ""


@dataclasses.dataclass
class BookShelf:
    title: str = ""
    size: int = 0
    books: list[BookCard] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Edition:
    """A book as a catalogue knows it: found by ISBN, or one edition of a title."""
    isbn: str = ""
    title: str = ""
    authors: str = ""
    year_text: str = ""
    pages_text: str = ""
    publisher: str = ""
    language: str = ""
    subjects: str = ""
    cover: str = ""


@dataclasses.dataclass
class BookPick:
    key: str = ""
    book_id: str = ""
    title: str = ""
    authors: str = ""
    year_text: str = ""
    pages_text: str = ""
    cover: str = ""
    big: str = ""
    link: str = ""
    rating_text: str = ""
    subjects: str = ""
    why_short: str = ""


@dataclasses.dataclass
class BookRow:
    title: str = ""
    kind: str = ""
    picks: list[BookPick] = dataclasses.field(default_factory=list)


def _book_card(b: dict) -> BookCard:
    from . import books_data
    since = ""
    if b.get("days") is not None:
        since = "started today" if b["days"] == 0 else f"day {b['days'] + 1}"
    return BookCard(
        id=b["id"], title=b["title"], url=b["url"], author=b["author"], status=b["status"], verdict=b["verdict"],
        verdict_raw=b["verdict_raw"], scheme=b["scheme"], category=b["category"], language=b["language"],
        isbn=b["isbn"], cover=pics.small(b["cover"]), big=pics.big(b["cover"]), year_text=str(b["year"]) if b["year"] else "", pages=b["pages"] or 0,
        page=b["page"] or 0, pct=b["pct"], progress=books_data.progress_text(b), subjects=", ".join(b["subjects"]),
        why=b["why"], started_text=b["started_text"], finished_text=b["finished_text"], since=since)


def _edition(d: dict) -> Edition:
    authors = d.get("authors") or []
    return Edition(isbn=d.get("isbn") or "", title=d.get("title") or "",
                   authors=", ".join(authors) if isinstance(authors, list) else str(authors),
                   year_text=str(d.get("year") or ""), pages_text=f"{d['pages']} pages" if d.get("pages") else "",
                   publisher=d.get("publisher") or "", language=(d.get("language") or "").title(),
                   subjects=", ".join(d.get("subjects") or []), cover=pics.small(d.get("cover")))


def _book_pick(b: dict, where: str, i: int, where_kind: str = "") -> BookPick:
    why = [str(w) for w in b.get("why") or []]
    authors = b.get("authors") or []
    return BookPick(key=f"{where}-{i}", book_id=b["key"] if where_kind == "shelf" else "", title=b.get("title") or "", authors=", ".join(a for a in authors if a),
                    year_text=str(b.get("year") or ""), pages_text=f"{b['pages']} pages" if b.get("pages") else "",
                    cover=pics.small(b.get("cover")), big=pics.big(b.get("cover")), link=b.get("link") or "",
                    rating_text=f"{b['rating']:.1f}★ on Open Library" if b.get("rating") else "",
                    subjects=", ".join(b.get("subjects") or []), why_short=why[0] if why else "")


def _same_title(a: str, b: str) -> bool:
    """'Siddartha' ~ 'Siddhartha' (a typo, accents, punctuation)."""
    import difflib
    import unicodedata

    def key(t):
        t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
        return re.sub(r"[^a-z0-9]+", " ", t).strip()
    ka, kb = key(a), key(b)
    return bool(ka and kb) and (ka == kb or difflib.SequenceMatcher(None, ka, kb).ratio() >= 0.86)


def _books_bundle() -> dict | None:
    saved = live.load_cache("hobbies") if live.configured() else None
    return saved if saved and (saved.get("rows") or {}).get("Books") is not None else None


class BooksState(AppState):
    sample: bool = True
    reading: list[BookCard] = []
    strip: list[BookCard] = []
    shelves: list[BookShelf] = []
    count: int = 0
    finished: int = 0
    this_year: int = 0
    pages_read: int = 0
    avg_pages: int = 0
    avg_days: int = 0
    want: int = 0
    abandoned: int = 0
    per_year: list[dict[str, Any]] = []
    categories: list[dict[str, Any]] = []
    languages: list[dict[str, Any]] = []
    verdicts: list[dict[str, Any]] = []
    subjects: list[dict[str, Any]] = []
    missing_isbn: int = 0
    missing_details: int = 0
    saving: bool = False
    filling: bool = False
    _all: list[dict] = []

    @rx.event
    def load(self):
        self._fill()
        self._show_picks(live.load_cache("book-suggestions") if not self.sample else sample.book_suggestions())
        fetched = (live.load_cache("book-suggestions") or {}).get("at", 0)
        if not self.sample and live.configured() and time.time() - fetched > 12 * 3600 and not self.picks_loading:
            return BooksState.fetch_picks
        wanted = str(self.router.page.params.get("book", "") or "")
        if wanted:
            return BooksState.open_book(wanted)

    def _fill(self):
        from . import books_data
        bundle = _books_bundle()
        view = books_data.analyze(bundle) if bundle else {"has_data": False}
        self.sample = not view.get("has_data")
        if self.sample:
            view = books_data.analyze(sample.hobbies_bundle())
        cards = [_book_card(b) for b in view["books"]]
        self._all = view["books"]
        self.reading = [c for c in cards if c.status == "Reading"]
        self.strip = (self.reading + [c for c in cards if c.status == "Finished"]
                      + [c for c in cards if c.status not in ("Reading", "Finished")])
        self.shelves = [BookShelf(title=title, size=len(group), books=group) for key, title in books_data.SHELVES[1:]
                        for group in [[c for c in cards if c.status == key]]]
        for key in ("count", "finished", "this_year", "pages_read", "avg_pages", "avg_days", "want", "abandoned",
                    "per_year", "categories", "languages", "verdicts", "subjects", "missing_isbn",
                    "missing_details"):
            setattr(self, key, view[key])
        if self.book_open:
            self.book = next((c for c in cards if c.id == self.book.id), self.book)

    async def _after_save(self):
        """Fetch Books again so the page shows what was written."""
        try:
            bundles = await live.fetch_all(["hobbies"])
            live.save_cache("hobbies", bundles["hobbies"])
        except live.ServerError:
            pass

    @rx.event(background=True)
    async def save(self, fields: dict, title: str):
        """Your change, saved: proposed, approved and applied in one go (you pressed Save)."""
        async with self:
            if self.saving:
                return
            if not live.configured() or self.sample:
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.saving = True
        try:
            message = await live.save_book(**fields)
        except live.ServerError as err:
            async with self:
                self.saving = False
            yield toast.error(str(err)[:400], title=f"Couldn't save {title}", duration=12000)
            return
        nothing = message.startswith("Nothing to change")
        await self._after_save()
        async with self:
            self.saving = False
            self.add_open = self.page_open = False
            self.found = Edition()
            self.add_isbn = ""
        if nothing:
            yield toast.info(message[:200], title=title)
        else:
            yield toast.success("Saved to Books", title=title)
        yield BooksState.load
        yield HobbiesState.load

    @rx.event(background=True)
    async def fill_details(self):
        """Details for every book with an ISBN that lacks them: proposals, waiting in To review."""
        async with self:
            if self.filling or not live.configured() or self.sample:
                return
            self.filling = True
        try:
            message = await live.fill_books()
        except live.ServerError as err:
            async with self:
                self.filling = False
            yield toast.error(str(err)[:300], title="Couldn't fill the details")
            return
        ids = live.queue_ids(message)
        async with self:
            self.filling = False
        if ids:
            yield toast.success(f"{len(ids)} book{'s' if len(ids) != 1 else ''} to check in To review",
                                   title="Details found")
            yield ReviewState.reload
        else:
            yield toast.info(message.splitlines()[0][:200], title="Nothing to fill")

    # ── one book's window ─────────────────────────────────────────────────

    book_open: bool = False
    book: BookCard = BookCard()
    book_notes: str = ""
    book_notes_loading: bool = False
    page_input: str = ""
    editions: list[Edition] = []
    editions_loading: bool = False
    editions_note: str = ""
    isbn_input: str = ""
    _book_notes: dict[str, str] = {}

    @rx.event
    def open_book(self, book_id: str):
        found = next((b for b in self._all if b["id"] == book_id), None)
        if found is None:
            return
        self.book, self.book_open = _book_card(found), True
        self.page_input = str(found["page"] or "") if found["status"] == "Reading" else ""
        self.editions, self.editions_note, self.isbn_input = [], "", ""
        self.found, self.look_note = Edition(), ""
        self.book_notes = self._book_notes.get(book_id, "")
        if book_id not in self._book_notes and live.configured() and not self.sample:
            self.book_notes_loading = True
            return BooksState.load_notes(book_id)

    @rx.event
    def set_book_open(self, value: bool):
        self.book_open = value

    @rx.event
    def set_page_input(self, value: str):
        self.page_input = value

    @rx.event
    def set_isbn_input(self, value: str):
        self.isbn_input = value

    @rx.event(background=True)
    async def load_notes(self, book_id: str):
        try:
            page = await live.fetch_item(book_id)
            text = ((page or {}).get("content") or "").strip()
        except live.ServerError:
            text = ""
        async with self:
            self._book_notes = {**self._book_notes, book_id: text}
            if self.book.id == book_id:
                self.book_notes = text
            self.book_notes_loading = False

    @rx.event
    def save_page(self):
        try:
            page = int(self.page_input.strip())
        except ValueError:
            return toast.warning("Type the page you reached, e.g. 120", title="Page")
        return BooksState.save({"book": self.book.id, "page": page}, self.book.title)

    @rx.event
    def set_status(self, status: str | list[str]):
        status = status if isinstance(status, str) else (status or [''])[0]
        return BooksState.save({"book": self.book.id, "status": status}, self.book.title)

    @rx.event
    def set_verdict(self, verdict: str | list[str]):
        verdict = verdict if isinstance(verdict, str) else (verdict or [''])[0]
        return BooksState.save({"book": self.book.id, "verdict": verdict}, self.book.title)

    @rx.event
    def save_isbn(self):
        """The ISBN typed or scanned in the book's window: the book gets it, and what it lacks."""
        if not self.isbn_input.strip():
            return
        return BooksState.save({"book": self.book.id, "isbn": self.isbn_input.strip()}, self.book.title)

    @rx.event
    def choose_edition(self, isbn: str):
        return BooksState.save({"book": self.book.id, "isbn": isbn}, self.book.title)

    @rx.event(background=True)
    async def find_editions(self):
        """Editions of this book in the catalogue, to pick the one you own."""
        async with self:
            if self.editions_loading or not live.configured() or self.sample:
                return
            self.editions_loading, self.editions_note = True, ""
            title, author, language = self.book.title, self.book.author, self.book.language
        try:
            found = await live.book_lookup(title=title, author=author, language=language.upper())
        except live.ServerError as err:
            found, note = [], str(err)[:200]
        else:
            note = "" if found else "No editions found: type the ISBN on the back, or scan it"
        async with self:
            self.editions = [_edition(e) for e in (found or [])[:6]]
            self.editions_loading, self.editions_note = False, note

    # ── adding a book ─────────────────────────────────────────────────────

    add_open: bool = False
    add_isbn: str = ""
    add_status: str = "Want to read"
    found: Edition = Edition()
    found_in_books: str = ""
    looking: bool = False
    look_note: str = ""

    @rx.event
    def set_add_open(self, value: bool):
        self.add_open = value
        if value:
            self.add_isbn, self.found, self.look_note, self.add_status = "", Edition(), "", "Want to read"

    @rx.event
    def set_add_isbn(self, value: str):
        self.add_isbn = value

    @rx.event
    def set_add_status(self, value: str | list[str]):
        value = value if isinstance(value, str) else (value or [''])[0]
        self.add_status = value

    @rx.event(background=True)
    async def look_up(self, which: str = "add"):
        """The ISBN typed or scanned (in Add a book, or in a book's window): what the catalogue
        knows, shown before anything is saved."""
        async with self:
            isbn = (self.add_isbn if which == "add" else self.isbn_input).strip()
            if not isbn or self.looking:
                return
            if not live.configured() or self.sample:
                self.look_note = "Connect the server first (Connection, ⌘9)"
                return
            self.looking, self.look_note, self.found, self.found_in_books = True, "", Edition(), ""
        try:
            d = await live.book_lookup(isbn=isbn)
            edition, note = _edition(d), ""
        except live.ServerError as err:
            edition, note = Edition(), str(err)[:240]
        async with self:
            self.looking, self.found, self.look_note = False, edition, note
            if edition.isbn and which == "add":
                have = next((b for b in self._all if b["isbn"] and b["isbn"].replace("-", "") == edition.isbn), None)
                like = next((b for b in self._all if _same_title(b["title"], edition.title)), None)
                self.found_in_books = have["id"] if have else ""
                if have:
                    self.look_note = f"Already in Books: {have['title']}"
                elif like:
                    self.look_note = (f"Looks like {like['title']}, already in Books: open it there and use this "
                                      "ISBN, so it isn't added twice")

    @rx.event
    def add_book(self):
        if not self.found.isbn:
            return
        if self.found_in_books:                     # that edition is already there: open it instead
            self.add_open = False
            return BooksState.open_book(self.found_in_books)
        fields = {"isbn": self.found.isbn}
        if self.add_status != "Want to read":
            fields["status"] = self.add_status
        return BooksState.save(fields, self.found.title)

    # ── which page? (after ticking the reading habit, or from the page) ───

    page_open: bool = False
    page_book: str = ""
    page_day: str = ""

    @rx.event
    def ask_page(self, day: str = ""):
        """After you log your reading habit: which book, and which page did you get to?"""
        if not self._all:
            self._fill()
        reading = [b for b in self._all if b["status"] == "Reading"]
        if not reading or self.sample:
            return
        self.page_book = reading[0]["id"]
        self.page_input = ""
        self.page_day = day
        self.page_open = True

    @rx.event
    def set_page_open(self, value: bool):
        self.page_open = value

    @rx.event
    def set_page_book(self, value: str):
        self.page_book = value

    @rx.event
    def save_page_for(self):
        try:
            page = int(self.page_input.strip())
        except ValueError:
            return toast.warning("Type the page you reached, e.g. 120", title="Page")
        book = next((b for b in self._all if b["id"] == self.page_book), None)
        if book is None:
            return
        fields = {"book": book["id"], "page": page}
        if self.page_day:
            fields["date"] = self.page_day
        return BooksState.save(fields, book["title"])

    # ── what to read next ─────────────────────────────────────────────────

    book_rows: list[BookRow] = []
    picks_loading: bool = False
    picks_note: str = ""
    pick_open: bool = False
    pick: BookPick = BookPick()

    def _show_picks(self, data: dict | None):
        data = data or {}
        self.book_rows = [BookRow(title=r["title"], kind=r.get("kind", ""),
                                  picks=[_book_pick(b, f"r{n}", i, r.get("kind", ""))
                                         for i, b in enumerate(r.get("books") or [])])
                          for n, r in enumerate(data.get("rows") or [])
                          if r.get("books") or r.get("kind") == "shelf"]
        if data.get("note") and not self.picks_note:
            self.picks_note = data["note"]

    @rx.event(background=True)
    async def fetch_picks(self):
        async with self:
            if self.picks_loading or not live.configured():
                return
            self.picks_loading, self.picks_note = True, ""
        try:
            data = await live.book_suggestions()
        except live.ServerError as err:
            async with self:
                self.picks_loading, self.picks_note = False, str(err)[:200]
            return
        live.save_cache("book-suggestions", {**data, "at": time.time()})
        async with self:
            self.picks_loading = False
            self._show_picks(data)

    @rx.event
    def open_pick(self, key: str):
        found = next((p for row in self.book_rows for p in row.picks if p.key == key), None)
        if found is not None and found.book_id:
            return BooksState.open_book(found.book_id)          # on your shelf: its own window
        if found is not None:
            self.pick, self.pick_open = found, True

    @rx.event
    def set_pick_open(self, value: bool):
        self.pick_open = value


# ── Experiences (on /hobbies) ─────────────────────────────────────────────

@dataclasses.dataclass
class Experience:
    id: str = ""
    name: str = ""
    url: str = ""
    start: str = ""
    end: str = ""
    when: str = ""
    type: str = ""
    icon: str = ""
    city: str = ""
    country: str = ""
    place: str = ""
    people: str = ""
    verdict: str = ""
    verdict_raw: str = ""
    scheme: str = "gray"
    highlight: str = ""


@dataclasses.dataclass
class Moment:
    kind: str = ""
    title: str = ""
    meta: str = ""
    url: str = ""


class ExperiencesState(AppState):
    sample: bool = True
    items_: list[Experience] = []
    size: int = 0
    countries: list[str] = []
    cities: list[str] = []
    _city_countries: dict[str, str] = {}
    view_open: bool = False
    one: Experience = Experience()
    moments: list[Moment] = []
    # the form
    form_open: bool = False
    editing: str = ""
    saving: bool = False
    f_name: str = ""
    f_start: str = ""
    f_end: str = ""
    f_type: str = "Travel"
    f_city: str = ""
    f_country: str = ""
    f_people: str = ""
    f_verdict: str = ""
    f_highlight: str = ""
    _people: list[str] = []

    @rx.event
    def load(self):
        from . import experiences_data as ex, places_data
        saved = live.load_cache("hobbies") if live.configured() else None
        self.sample = not saved
        bundle = saved or sample.hobbies_bundle()
        self.items_ = [Experience(**e) for e in ex.experiences(bundle)]
        self.size = len(self.items_)
        self.countries, self._people = ex.names(bundle, "Countries"), ex.names(bundle, "People")
        self.cities, self._city_countries = ex.names(bundle, "Cities"), places_data.city_countries(bundle)
        if self.view_open:
            self.one = next((e for e in self.items_ if e.id == self.one.id), self.one)

    @rx.event
    def open_one(self, item: str):
        from . import experiences_data as ex
        found = next((e for e in self.items_ if e.id == item), None)
        if found is None:
            return
        self.one, self.view_open = found, True
        bundle = (live.load_cache("hobbies") if live.configured() else None) or sample.hobbies_bundle()
        inside = ex.meanwhile(bundle, dataclasses.asdict(found))
        self.moments = [Moment(**m) for m in inside + (
            [] if found.type == ex.LIVING else ex.during(_habits_bundle(), found.start, found.end))]

    @rx.event
    def set_view_open(self, value: bool):
        self.view_open = value

    @rx.event
    def open_form(self, edit: bool = False):
        e = self.one if edit else Experience(type="Travel")
        self.editing = e.id
        self.f_name, self.f_start, self.f_end = ("" if not edit else e.name), e.start, e.end
        self.f_type, self.f_city, self.f_country = e.type, e.city, e.country
        self.f_people, self.f_verdict, self.f_highlight = e.people, e.verdict_raw, e.highlight
        self.view_open, self.form_open = False, True

    @rx.event
    async def log_here(self):
        """Log an experience in the place that's open."""
        places = await self.get_state(PlacesState)
        self.open_form(False)
        self.f_country = places.v.name if places.v_is_country else places.v_country
        self.f_city = "" if places.v_is_country else places.v.name
        places.view_open = False

    @rx.event
    async def open_from_place(self, item: str):
        (await self.get_state(PlacesState)).view_open = False
        self.open_one(item)

    @rx.event
    def set_form_open(self, value: bool):
        self.form_open = value

    @rx.event
    def set_field(self, name: str, value: str | list[str]):
        if name in ("name", "start", "end", "type", "city", "country", "people", "verdict", "highlight"):
            setattr(self, "f_" + name, value if isinstance(value, str) else (value or [""])[0])

    @rx.event(background=True)
    async def save(self):
        """Your experience, saved at once (you pressed Save on what the form shows)."""
        from . import experiences_data as ex
        async with self:
            if self.saving:
                return
            if not self.f_name.strip() or not self.f_start:
                yield toast.warning("Give it a name and a date")
                return
            if not live.configured() or self.sample:
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.saving = True
            form = {k: getattr(self, "f_" + k) for k in ("name", "start", "end", "type", "city", "country", "people",
                                                         "verdict", "highlight")}
            changes = ex.changes(form, self.editing, self.countries, self._city_countries, self._people)
        try:
            await live.save_changes(changes, f"Logged in the app: {form['name'].strip()}")
        except live.ServerError as err:
            async with self:
                self.saving = False
            yield toast.error(str(err)[:400], title="Couldn't save it", duration=12000)
            return
        try:
            live.save_cache("hobbies", (await live.fetch_all(["hobbies"]))["hobbies"])
        except live.ServerError:
            pass
        async with self:
            self.saving = self.form_open = False
        yield toast.success("Saved to Experiences", title=form["name"].strip())
        yield ExperiencesState.load
        yield PlacesState.load


# ── Places (/hobbies/places, and the card on /hobbies) ────────────────────

@dataclasses.dataclass
class City:
    id: str = ""
    name: str = ""
    url: str = ""
    flag: str = ""
    been: str = ""
    liked: str = ""
    live: str = ""
    country: str = ""
    notes: str = ""
    trips: int = 0


@dataclasses.dataclass
class Country:
    id: str = ""
    name: str = ""
    url: str = ""
    flag: str = ""
    been: str = ""
    liked: str = ""
    live: str = ""
    trips: int = 0
    orgs: int = 0
    opps: int = 0
    cities: list[City] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class PlaceGroup:
    key: str = ""
    title: str = ""
    countries: list[Country] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class PlaceTrip:
    id: str = ""
    title: str = ""
    when: str = ""
    text: str = ""
    living: bool = False


class PlacesState(AppState):
    sample: bool = True
    missing: bool = False
    groups: list[PlaceGroup] = []
    lived: list[Country] = []
    visited: list[Country] = []
    countries: list[str] = []          # yours
    all_countries: list[str] = []      # yours and every other, as suggestions
    summary: str = ""
    now: str = ""                      # where you are today
    # the open place: a country, or a city shown with the same fields
    view_open: bool = False
    v: Country = Country()
    v_is_country: bool = False
    v_country: str = ""
    v_notes: str = ""
    v_trips: list[PlaceTrip] = []
    orgs: list[str] = []
    opps: list[str] = []
    work_open: bool = False
    renaming: bool = False
    r_name: str = ""
    r_country: str = ""
    new_city: str = ""
    busy: bool = False
    remove_open: bool = False
    # the form
    form_open: bool = False
    f_is_country: bool = False
    f_name: str = ""
    f_country: str = ""
    f_been: str = "VISITED"
    f_liked: str = ""
    f_live: str = ""
    f_notes: str = ""

    def _bundle(self) -> dict:
        saved = live.load_cache("hobbies") if live.configured() else None
        return saved or sample.hobbies_bundle()

    @rx.event
    def load(self):
        from . import countries as world, experiences_data as ex, places_data
        bundle = self._bundle()
        self.sample = bool(bundle.get("sample"))
        self.missing = not {"Countries", "Cities"} <= set(bundle.get("rows") or {})
        self.groups = [PlaceGroup(key=g["key"], title=g["title"], countries=[
            Country(**{**c, "cities": [City(**x) for x in c["cities"]]}) for c in g["countries"]])
            for g in places_data.places(bundle)]
        self.lived = [c for g in self.groups if g.key == "LIVED" for c in g.countries if c.id]
        self.visited = [c for g in self.groups if g.key == "VISITED" for c in g.countries if c.id]
        self.countries = ex.names(bundle, "Countries")
        self.all_countries = sorted({*self.countries, *world.NAMES})
        n, cities = len(self.lived) + len(self.visited), sum(
            x.been != "NEVER" for g in self.groups for c in g.countries for x in c.cities)
        self.summary = f"{n} {'country' if n == 1 else 'countries'} · {cities} {'city' if cities == 1 else 'cities'}"
        from . import where_data
        self.now = where_data.where(_habits_bundle(), bundle, _today_iso())["label"]
        if self.view_open:
            self._show(self.v.id)

    def _show(self, item: str) -> bool:
        """Put a place in the window. False if it's gone."""
        from . import places_data
        for c in (c for g in self.groups for c in g.countries):
            if item and c.id == item:
                self.v, self.v_is_country, self.v_country, self.v_notes = c, True, "", ""
                break
            x = next((x for x in c.cities if x.id == item), None)
            if x is not None:
                self.v = Country(id=x.id, name=x.name, url=x.url, flag=x.flag, been=x.been, liked=x.liked,
                                 live=x.live, trips=x.trips)
                self.v_is_country, self.v_country, self.v_notes = False, x.country, x.notes
                break
        else:
            self.view_open = False
            return False
        bundle = self._bundle()
        self.v_trips = [PlaceTrip(**t) for t in places_data.trips(bundle, self.v.name, self.v_is_country)]
        self.orgs, self.opps = places_data.work(bundle, self.v.name) if self.v_is_country else ([], [])
        return True

    @rx.event
    def open_place(self, item: str):
        self.work_open = self.renaming = False
        self.new_city = ""
        if self._show(item):
            self.view_open = True

    @rx.event
    def open_country_of_city(self):
        found = next((c.id for g in self.groups for c in g.countries if c.name == self.v_country), "")
        if found:
            self.open_place(found)

    @rx.event
    def set_view_open(self, value: bool):
        self.view_open = value

    @rx.event
    def toggle_work(self):
        self.work_open = not self.work_open

    @rx.event
    def start_rename(self):
        self.renaming, self.r_name, self.r_country = True, self.v.name, self.v_country

    @rx.event
    def stop_rename(self):
        self.renaming = False

    @rx.event
    def set_remove_open(self, value: bool):
        self.remove_open = value

    @rx.event
    def set_text(self, name: str, value: str):
        if name in ("r_name", "r_country", "new_city", "f_name", "f_country", "f_notes"):
            setattr(self, name, value)

    def _can_save(self) -> bool:
        return live.configured() and not self.sample

    # one tap (or leaving the notes) saves that one thing: shown at once, put back if it fails
    @rx.event(background=True)
    async def rate(self, name: str, value: str):
        from . import places_data
        if name not in ("been", "liked", "live", "notes"):
            return
        async with self:
            item, is_country, title = self.v.id, self.v_is_country, self.v.name
            if name == "notes":
                old = next((x.notes for g in self.groups for c in g.countries for x in c.cities if x.id == item), "")
                value = value.strip()
                if value == old.strip():
                    return
            elif value == getattr(self.v, name):
                value = ""                                  # tapped again: cleared
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            if name == "notes":
                self.v_notes = value
            else:
                self.v = dataclasses.replace(self.v, **{name: value})
        database, prop = "Countries" if is_country else "Cities", places_data.field(name, is_country)
        try:
            await live.save_changes([{"operation": "UPDATE", "database": database, "item": item,
                                      "properties": {prop: value or None}}], f"Changed in the app: {title}")
            live.patch_row(database, item, {prop: value or None})
        except live.ServerError as err:
            yield toast.error(str(err)[:400], title="Couldn't save it", duration=12000)
        yield PlacesState.load

    async def _apply(self, changes: list[dict], reason: str) -> str:
        """Save, then fetch the places again. Returns what went wrong, or ""."""
        try:
            await live.save_changes(changes, reason)
        except live.ServerError as err:
            return str(err)[:400]
        try:
            await live.refresh_places()
        except live.ServerError:
            pass
        return ""

    def _have(self, name: str, is_country: bool, but: str = "") -> bool:
        name = name.strip().lower()
        return any(name == p.name.lower() and p.id != but for g in self.groups for c in g.countries
                   for p in ([c] if is_country else c.cities))

    @rx.event(background=True)
    async def save_name(self):
        from . import places_data
        async with self:
            if self.busy:
                return
            name = self.r_name.strip()
            if not name or self._have(name, self.v_is_country, self.v.id):
                yield toast.warning(f"You already have {name}" if name else "Give it a name")
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.busy = True
            changes = places_data.rename(self.v.id, name, self.r_country, self.v_is_country, self.countries, self.v.been)
        problem = await self._apply(changes, f"Renamed in the app: {name}")
        async with self:
            self.busy = False
            self.renaming = bool(problem)
        if problem:
            yield toast.error(problem, title="Couldn't save it", duration=12000)
        yield PlacesState.load
        yield ExperiencesState.load

    @rx.event(background=True)
    async def add_here(self):
        """A city typed in its country's window."""
        from . import places_data
        async with self:
            name = self.new_city.strip()
            if self.busy or not name:
                return
            if self._have(name, False):
                yield toast.warning(f"You already have {name}")
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.busy = True
            changes = places_data.add({"name": name, "country": self.v.name, "been": "VISITED"}, False, self.countries)
        problem = await self._apply(changes, f"Added in the app: {name}")
        async with self:
            self.busy = False
            if not problem:
                self.new_city = ""
        if problem:
            yield toast.error(problem, title="Couldn't add it", duration=12000)
        yield PlacesState.load
        yield ExperiencesState.load

    @rx.event(background=True)
    async def remove(self):
        async with self:
            if self.busy:
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.busy = True
            item, is_country, name = self.v.id, self.v_is_country, self.v.name
        try:
            await live.remove_place(item, is_country)
        except live.ServerError as err:
            async with self:
                self.busy = False
            yield toast.error(str(err)[:400], title="Couldn't remove it", duration=12000)
            return
        try:
            await live.refresh_places()
        except live.ServerError:
            pass
        async with self:
            self.busy = self.view_open = False
        yield toast.success("Restore it from Notion's trash within 30 days", title=f"{name} removed")
        yield PlacesState.load
        yield ExperiencesState.load

    # the form
    @rx.event
    def open_form(self):
        self.f_is_country, self.form_open = False, True
        self._clear()

    def _clear(self):
        self.f_name = self.f_country = self.f_notes = self.f_liked = self.f_live = ""
        self.f_been = "VISITED"

    @rx.event
    def set_form_open(self, value: bool):
        self.form_open = value

    @rx.event
    def set_kind(self, value: str | list[str]):
        self.f_is_country = value == "country"

    @rx.event
    def pick(self, name: str, value: str):
        if name in ("been", "liked", "live"):
            setattr(self, "f_" + name, "" if getattr(self, "f_" + name) == value else value)

    @rx.event(background=True)
    async def save_new(self, another: bool = False):
        from . import places_data
        async with self:
            if self.busy:
                return
            name = self.f_name.strip()
            if not name or self._have(name, self.f_is_country):
                yield toast.warning(f"You already have {name}" if name else "Give it a name")
                return
            if not self._can_save():
                yield toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.busy = True
            form = {k: getattr(self, "f_" + k) for k in ("name", "country", "been", "liked", "live", "notes")}
            changes = places_data.add(form, self.f_is_country, self.countries)
        problem = await self._apply(changes, f"Added in the app: {name}")
        async with self:
            self.busy = False
            if not problem:
                country = self.f_country
                self._clear()
                self.f_country = country if another else ""
                self.form_open = another
        yield (toast.error(problem, title="Couldn't save it", duration=12000) if problem
               else toast.success("Added to your places", title=name))
        yield PlacesState.load
        yield ExperiencesState.load
