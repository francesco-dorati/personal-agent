"""App-wide state: where the data comes from, refreshing it, checking the server."""
from __future__ import annotations

import dataclasses
import getpass
import os
import platform
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import reflex as rx

from . import about_data, habits_data, icons, live, sample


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
            return rx.toast.success("Paste it into the chat", title="Copied")
        except Exception:
            pass
    return [rx.set_clipboard(text), rx.toast.success("Paste it into the chat", title="Copied")]


class AppState(rx.State):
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

    @rx.event(background=True)
    async def refresh(self):
        async with self:
            if self.status == "updating":
                return
            if not live.configured():
                self._read_saved()
                yield rx.toast.warning("Add the server address and token to .env first",
                                       title="Not set up")
                return
            self.status = "updating"
        try:
            bundles = await live.fetch_all()
        except live.ServerError as err:
            async with self:
                self.last_error = str(err)
                self.status = "offline"
            yield rx.toast.error(str(err), title="Couldn't update")
            return
        for name, payload in bundles.items():
            live.save_cache(name, payload)
        async with self:
            self.last_error = ""
            self.status = "live"
            self._read_saved()
            self.status = "live"
            missing = list(self.missing)
        yield HabitsState.load
        yield AboutState.load
        if missing:
            yield rx.toast.info(", ".join(missing), title="Not found in your workspace")

    @rx.event(background=True)
    async def check_connection(self):
        async with self:
            if self.checking:
                return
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
            return rx.toast.info("Save it, then press Refresh", title="Opened .env in TextEdit")
        return rx.toast.info(str(path), title="Settings file")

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
            return "Updating…"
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
            return "Fetching your data…"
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
class Week:
    label: str = ""
    cells: list[Cell] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Stat:
    label: str = ""
    value: str = ""


@dataclasses.dataclass
class LogLine:
    date: str = ""
    time: str = ""
    note: str = ""



class HabitsState(AppState):
    sample: bool = True
    category: str = ""
    categories: list[CategoryChip] = []
    calendar_limits: bool = False
    since: str = ""
    subtitle: str = ""
    hints: list[Hint] = []
    rows: list[HabitRow] = []
    weeks: list[Week] = []
    weekdays: list[dict[str, Any]] = []
    compare_ok: bool = False
    compare_title: str = ""
    compare_note: str = ""
    compare_empty: str = ""
    compare_with: str = ""
    compare_data: list[dict[str, Any]] = []
    ticking: str = ""          # the habit being logged right now (its ID)
    fortnight_heads: list[str] = []
    groups: list[HabitGroup] = []
    today_done: int = 0
    today_items: list[Mini] = []
    on_track: list[Mini] = []
    slipping: list[Mini] = []
    quiet: list[Mini] = []
    _icons_tried: bool = False
    # the day window (click a day in the calendar)
    day_open: bool = False
    day_iso: str = ""
    day_label: str = ""
    day_future: bool = False
    day_items: list[DayItem] = []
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
    recent: list[LogLine] = []
    add_date: str = ""
    add_note: str = ""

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
        self.on_track = [_mini(i) for i in view["status"]["track"]]
        self.slipping = [_mini(i) for i in view["status"]["slipping"]]
        self.quiet = [_mini(i) for i in view["status"]["quiet"]]
        if self.day_open:
            self._fill_day()
        self.weeks = [Week(label=w["label"],
                           cells=[Cell(**{**c, "habits": [DayHabit(**x) for x in c["habits"]]}) for c in w["cells"]])
                      for w in view["calendar"]]
        self.weekdays = view["weekdays"]
        cmp = view["compare"]
        self.compare_ok = cmp["ok"]
        self.compare_title = cmp["title"]
        self.compare_note = cmp["note"]
        self.compare_empty = cmp["empty"]
        if cmp["ok"]:
            with_key, without_key = cmp["keys"]
            self.compare_with = with_key
            self.compare_data = [{"label": d["label"], "with": d[with_key], "without": d[without_key]}
                                 for d in cmp["data"]]
        else:
            self.compare_with, self.compare_data = "", []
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
        self.stats = [Stat(**x) for x in d["stats"]]
        self.days = [Week(label=w["label"],
                          cells=[Cell(**{**c, "habits": [DayHabit(**x) for x in c["habits"]]}) for c in w["cells"]])
                     for w in d["calendar"]]
        self.weekly = d["weekly"]
        self.per_week = d["weekly"][-1]["target"] if d["weekly"] else 0.0
        self.weekday_share, self.times, self.has_times = d["weekdays"], d["times"], d["has_times"]
        self.recent = [LogLine(**x) for x in d["recent"]]
        if not self.add_date:
            import datetime as dt
            self.add_date = (dt.date.today() - dt.timedelta(days=1)).isoformat()
        return True

    @rx.event
    def select(self, key: str):
        """Click a habit: the page turns to it (click it again, or Esc, for all of them)."""
        if key == self.selected or not self._fill_detail(key):
            self.selected = ""
        else:
            self.selected = key

    @rx.event
    def unselect(self):
        self.selected = ""

    @rx.event
    def set_add_date(self, value: str):
        self.add_date = value

    @rx.event
    def set_add_note(self, value: str):
        self.add_note = value

    @rx.event
    def add_past(self):
        """'Forgot one?': log the selected habit on the chosen day."""
        import datetime as dt
        try:
            day = dt.date.fromisoformat(self.add_date)
        except ValueError:
            return rx.toast.warning("Pick a day first")
        if day > dt.date.today():
            return rx.toast.warning("That day hasn't happened yet")
        note, self.add_note = self.add_note, ""
        return HabitsState.log_day(self.habit.id, self.habit.name, day.isoformat(), note)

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

    @rx.event
    def press_in_day(self, habit_id: str, name: str, colour: str):
        """In the day window: an empty one logs at once; a ticked one asks before removing."""
        item = next((i for i in self.day_items if i.id == habit_id), None)
        if item is not None and item.done and not item.limit:
            return HabitsState.ask(habit_id, name, self.day_iso, "done", colour)
        return HabitsState.log_on_day(habit_id, name)

    @rx.event
    def ask_remove_in_day(self, habit_id: str, name: str, colour: str):
        """In the day window: a ticked habit asks before it's removed."""
        return HabitsState.ask(habit_id, name, self.day_iso, "done", colour)

    @rx.event(background=True)
    async def unlog(self, habit_id: str, name: str, day: str):
        """Remove a day's log: the server moves it to Notion's trash (restorable for 30 days)."""
        async with self:
            if self.ticking:
                return
            if not live.configured():
                yield rx.toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.ticking = habit_id
        try:
            await live.unlog_habit(habit_id or name, day)
        except live.ServerError as err:
            async with self:
                self.ticking = ""
            yield rx.toast.error(str(err), title=f"Couldn't remove {name}")
            return
        _forget_log(name, day)
        async with self:
            self.ticking = ""
        when = "today" if day == _today_iso() else _day_label(day)
        yield rx.toast.success("In Notion's trash: restore it there within 30 days if needed",
                               title=f"Removed {name}, {when}")
        yield HabitsState.load
        yield HabitPage.open
        try:
            bundles = await live.fetch_all(["habits"])
            live.save_cache("habits", bundles["habits"])
        except live.ServerError:
            return
        yield HabitsState.load
        yield HabitPage.open

    async def _log(self, habit_id: str, name: str, day: str, note: str):
        """Log a habit (today, or a past day you forgot): written at once by the server."""
        async with self:
            if self.ticking:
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
                yield rx.toast.warning("Connect the server first (Connection, ⌘9)", title="Sample data")
                return
            self.ticking = habit_id
        try:
            message = await live.log_habit(habit_id or name, day, note)
        except live.ServerError as err:
            async with self:
                self.ticking = ""
            yield rx.toast.error(str(err), title=f"Couldn't log {name}")
            return
        _remember_log(name, day, note)              # shows at once; the refetch below confirms it
        async with self:
            self.ticking = ""
        when = "today" if day == "now" else _day_label(day)
        notes = [line[6:] for line in message.splitlines() if line.startswith("Note: ")]
        yield rx.toast.success(" ".join(notes) or "Saved to your Habits Log", title=f"{name}: {when}")
        yield HabitsState.load
        yield HabitPage.open
        try:
            bundles = await live.fetch_all(["habits"])
            live.save_cache("habits", bundles["habits"])
        except live.ServerError:
            return
        yield HabitsState.load
        yield HabitPage.open

    @rx.event(background=True)
    async def get_icons(self, names: list[str]):
        """Save Notion's icons on this computer (once), then draw them in the habits' colours."""
        if await icons.fetch(names):
            yield HabitsState.load

    # ── the day window ─────────────────────────────────────────────────────

    def _fill_day(self):
        d = habits_data.day_items(_habits_bundle(), self.day_iso)
        self.day_label, self.day_future = d["label"], d["future"]
        self.day_items = [DayItem(**{k: v for k, v in _face(i).items() if k in DayItem.__dataclass_fields__})
                          for i in d["items"]]

    @rx.event
    def open_day(self, iso: str):
        if not iso:
            return
        self.day_iso, self.day_open = iso, True
        self._fill_day()

    @rx.event
    def set_day_open(self, value: bool):
        self.day_open = value

    @rx.event
    def log_on_day(self, habit_id: str, name: str):
        item = next((i for i in self.day_items if i.id == habit_id), None)
        if self.day_future or (item is not None and item.done and not item.limit):
            return                                  # nothing to do: a future day, or already logged
        return HabitsState.log_day(habit_id, name, self.day_iso, "")

    @rx.event
    def set_category(self, name: str):
        """The filter chips: one category, or "" for all."""
        self.category = "" if name == self.category else name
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
        self.selected = key if key and self._fill_detail(key) else ""
        return rx.redirect("/habits")
