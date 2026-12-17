"""App-wide state: where the data comes from, refreshing it, checking the server."""
from __future__ import annotations

import dataclasses
import getpass
import os
import subprocess
import sys
import time
from typing import Any

import reflex as rx

from . import habits_data, live, sample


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

@dataclasses.dataclass
class Bar:
    height: str = ""
    colour: str = ""
    tip: str = ""


@dataclasses.dataclass
class HabitRow:
    name: str = ""
    colour: str = ""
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
class Cell:
    colour: str = ""
    tip: str = ""


@dataclasses.dataclass
class Week:
    label: str = ""
    cells: list[Cell] = dataclasses.field(default_factory=list)


class HabitsState(AppState):
    sample: bool = True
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

    @rx.event
    def load(self):
        saved = live.load_cache("habits") if live.configured() else None
        view = habits_data.analyze(saved) if saved else {"has_data": False}
        self.sample = not view.get("has_data")
        if self.sample:
            view = habits_data.analyze(sample.bundle())
        self.since = view["since"]
        self.subtitle = view["subtitle"]
        self.hints = [Hint(**h) for h in view["hints"]]
        self.rows = [HabitRow(**{**r, "bars": [Bar(**b) for b in r["bars"]]}) for r in view["habits"]]
        self.weeks = [Week(label=w["label"], cells=[Cell(**c) for c in w["cells"]]) for w in view["calendar"]]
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
