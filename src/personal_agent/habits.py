"""Habit tools, built on the queue (proposals.py) and the usual lookups.

    log_habit      "I did my Mandarin lesson"   → a proposed Habits Log row (per habit)
    log_checkin    "slept 7.5h, energy 70"      → a proposed Daily Check-In row (create, or update that day's)
    habits_status  "how am I doing?"            → progress against each habit's target, read-only

The two `log_*` tools write directly when the user reported the fact themselves (source "me"):
logs are low-stakes and append-only, so they skip approval (see proposals.record). The queue
row stays as history and `revert` undoes it. Anything inferred (source "assistant") is
proposed for approval as usual. Property names are matched loosely (case, spaces, dashes).
"""
from __future__ import annotations

import datetime as dt
import time
import re
from typing import Any
from zoneinfo import ZoneInfo

from . import proposals
from .query import QueryError, parse_date, resolve_database
from .registry import Database
from .values import decode, norm_id
from .rows import row_of, rows_of
from .workspace import Workspace

HISTORY_DAYS = 180                                  # how far back logs are read (streaks, gaps, adherence)
PERIOD_DAYS = {"DAY": 1, "WEEK": 7, "MONTH": 30}
INACTIVE = {"paused", "archived", "inactive", "dropped", "closed", "abandoned"}
PER_LABEL = {"DAY": "today", "WEEK": "in the last 7 days", "MONTH": "this month"}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _prop(db: Database, *candidates: str) -> str | None:
    for candidate in candidates:
        for p in db.properties:
            if _norm(p.name) == _norm(candidate):
                return p.name
    return None


def _need(db: Database, *candidates: str) -> str:
    name = _prop(db, *candidates)
    if name is None:
        raise QueryError(f"{db.name} has no '{candidates[0]}' property (it has: {', '.join(p.name for p in db.properties)}).")
    return name


def _day(ws: Workspace, text: str) -> dt.date:
    text = "today" if (text or "").strip().lower() in ("", "now") else text
    return dt.date.fromisoformat(parse_date(text, ws.settings.timezone))


# -- log_habit ------------------------------------------------------------------------------
def log_habit(ws: Workspace, habit: str | list[str], date: str = "now", value: float | None = None,
              notes: str | None = None, reason: str = "", source: str = "me", dry_run: bool = False) -> str:
    """Log one Habits Log row per habit (a name, an ID like HAB-1, or a list); direct when source is "me"."""
    reg = ws.registry()
    habits_db, logs_db = resolve_database(reg, "Habits"), resolve_database(reg, "Habits Log")
    habit_rel, date_prop, value_prop = (_need(logs_db, "Habit"), _need(logs_db, "Date"), _need(logs_db, "Value"))
    notes_prop = _prop(logs_db, "Notes", "Note")
    category_rel = _prop(logs_db, "Category")
    if notes and not notes_prop:
        raise QueryError(f"{logs_db.name} has no Notes property, so the note cannot be stored.")
    status_prop, category_of = _prop(habits_db, "Status"), _prop(habits_db, "Category")
    names = [habit] if isinstance(habit, str) else list(habit)
    if not names:
        raise QueryError("Say which habit.")

    changes, titles, warnings = [], [], []
    for name in names:
        pid, title = proposals._resolve_item(ws, habits_db, str(name))
        page = row_of(ws, habits_db, pid)
        status = decode(page["properties"][status_prop]) if status_prop in page["properties"] else None
        if status and status.lower() in INACTIVE:
            warnings.append(f"{title} is {status}: logged anyway; set it ACTIVE again if it is back.")
        props: dict[str, Any] = {habit_rel: pid, date_prop: date, value_prop: 1 if value is None else value}
        if notes:
            props[notes_prop] = notes
        category = decode(page["properties"][category_of]) if category_rel and category_of in page["properties"] else None
        if category:                                    # the Check button copies the category onto the log; so do we
            props[category_rel] = category
        changes.append({"operation": "CREATE", "database": logs_db.name, "properties": props})
        titles.append(title)

    why = reason.strip() or f"User reported: {', '.join(titles)} ({date})."
    out = proposals.record(ws, changes, why, source=source, dry_run=dry_run) + "".join(f"\nNote: {w}" for w in warnings)
    if source == "me" and not dry_run and proposals.direct_logs_enabled() and not proposals.worker_mode():
        try:                                            # logging a habit by hand says that day is being logged
            set_logged(ws, _day(ws, date[:10] if date[:2].isdigit() else date).isoformat())
        except Exception as err:   # noqa: BLE001 - the log itself is written: never lose it for the tick
            out += f"\nNote: the day couldn't be marked as logged ({type(err).__name__})."
    return out


# -- set_logged -----------------------------------------------------------------------------
def _days(ws: Workspace, text: str) -> list[dt.date]:
    """'today', '2026-12-13', '2026-12-13..2026-12-16', or several with commas."""
    out: set[dt.date] = set()
    for part in filter(None, (p.strip() for p in text.split(","))):
        first, _, last = part.partition("..")
        a = _day(ws, first)
        b = _day(ws, last) if last else a
        if b < a or (b - a).days > 1000:
            raise QueryError(f"'{part}' is not a range of days: write first..last.")
        out |= {a + dt.timedelta(days=i) for i in range((b - a).days + 1)}
    if not out:
        raise QueryError("Say which day: YYYY-MM-DD, today, or first..last.")
    if max(out) > _day(ws, "today"):
        raise QueryError("A day in the future can't be logged yet.")
    return sorted(out)


def set_logged(ws: Workspace, days: str, logged: bool = True, source: str = "me", seconds: float = 25) -> str:
    """Tick or un-tick Log Complete in the Daily Check-In of one or many days ("this day is logged":
    a habit not logged on it wasn't done). Only that box changes; a day without a row gets one. The
    user's own box, so it's written at once, without a queue row. Many days take a while (Notion's
    pace): after `seconds` it stops and says so, and the same call again carries on."""
    if proposals.worker_mode():
        raise QueryError("Only the user marks a day as logged.")
    db = resolve_database(ws.registry(), "Daily Check-In")
    date_prop, box, origin = _need(db, "Date"), _need(db, "Log Complete"), _prop(db, "Source")
    title = next((p.name for p in db.properties if p.type == "title"), None)
    zone = ZoneInfo(ws.settings.timezone)
    rows = {}
    for row in rows_of(ws, db):
        stamp = (decode(row["properties"][date_prop]) or {}).get("start")
        if stamp:
            rows.setdefault(_local_day(stamp, zone), row)
    todo = [d for d in _days(ws, days)
            if (bool(decode(rows[d]["properties"][box])) != logged if d in rows else logged)]
    started, done = time.monotonic(), 0
    for day in todo:
        if done and time.monotonic() - started > seconds:
            break
        if day in rows:
            ws.api.update_page(rows[day]["id"], {box: {"checkbox": logged}})
        else:
            props: dict[str, Any] = {date_prop: {"date": {"start": day.isoformat()}}, box: {"checkbox": True}}
            if title:
                props[title] = {"title": [{"text": {"content": day.isoformat()}}]}
            if origin:
                props[origin] = {"select": {"name": "IMPORT" if source == "import" else "ME"}}
            ws.api.create_page(db.data_source_id, props)
        done += 1
    word = "logged" if logged else "not logged"
    left = len(todo) - done
    return (f"Marked as {word}: {done} day{'s' if done != 1 else ''}." if done else f"Already marked as {word}.") + (
        f" {left} still to do: make the same call again." if left else "")


# -- unlog_habit ----------------------------------------------------------------------------
def unlog_habit(ws: Workspace, habit: str, date: str = "today", reason: str = "", source: str = "me") -> str:
    """Move a habit's log for one day to Notion's trash, where the user can restore it for 30 days.
    Only the user's own action (source "me"): the assistant never removes logs. If the habit was
    logged more than once that day (a limit), the latest log goes."""
    if source != "me":
        raise QueryError("Only the user can remove a habit log: ask them to do it in the app or in Notion.")
    reg = ws.registry()
    zone = ZoneInfo(ws.settings.timezone)
    habits_db, logs_db = resolve_database(reg, "Habits"), resolve_database(reg, "Habits Log")
    habit_rel, date_prop = _need(logs_db, "Habit"), _need(logs_db, "Date")
    day = _day(ws, date)
    pid, title = proposals._resolve_item(ws, habits_db, str(habit))
    found = []
    for row in rows_of(ws, logs_db):
        if pid not in (decode(row["properties"][habit_rel]) or []):
            continue
        stamp = (decode(row["properties"][date_prop]) or {}).get("start")
        if stamp and _local_day(stamp, zone) == day:
            found.append((stamp, row.get("created_time", ""), row))
    if not found:
        raise QueryError(f"There is no {title} log on {day:%a %-d %b %Y}.")
    _, _, row = max(found, key=lambda f: (f[0], f[1]))
    ws.api.trash_page(row["id"])
    label = next((str(decode(p)) for p in row["properties"].values() if p.get("type") == "unique_id"), "")
    left = len(found) - 1
    return (f"Moved to Notion's trash: {title} on {day:%a %-d %b %Y}" + (f" ({label})" if label else "") + ". "
            "It can be restored from the trash in Notion for 30 days."
            + (f"\n{left} more {title} log{'s' if left != 1 else ''} remain{'' if left != 1 else 's'} that day." if left else "")
            + (f"\nReason: {reason.strip()}" if reason.strip() else ""))


# -- log_checkin ----------------------------------------------------------------------------
def _hours(label: str, raw: Any) -> float:
    if isinstance(raw, str) and ":" in raw:                       # "07:45" → 7.75
        hh, _, mm = raw.partition(":")
        try:
            raw = int(hh) + int(mm) / 60
        except ValueError:
            raise QueryError(f"{label}: '{raw}' is not a time like 07:45.") from None
    try:
        number = float(raw)
    except (TypeError, ValueError):
        raise QueryError(f"{label} expects a number of hours (or HH:MM), got {raw!r}.") from None
    if not 0 <= number <= 24:
        raise QueryError(f"{label} must be between 0 and 24, got {number}.")
    return round(number, 2)


def _percent(label: str, raw: Any) -> float:
    try:
        number = float(raw)
    except (TypeError, ValueError):
        raise QueryError(f"{label} expects a number from 0 to 100, got {raw!r}.") from None
    if not 0 <= number <= 100:
        raise QueryError(f"{label} must be between 0 and 100, got {number}.")
    return int(number) if number.is_integer() else number


def _city_span(ws: Workspace, db: Database, day: str, is_set: bool, until: str | None, still: bool | None) -> dict:
    """How long a day's city lasts. Said today, it goes on until the next change; said about a
    past day, it's that day only, unless `until` or `still` says otherwise."""
    last = _day(ws, until).isoformat() if until and is_set else ""
    if last and last < day:
        raise QueryError(f"city_until ({last}) is before the day ({day}).")
    if still is None:
        still = is_set and not last and day == _day(ws, "today").isoformat()
    span = {"Still There": bool(is_set and still), "City Until": last if last > day and not still else None}
    return {_prop(db, name): value for name, value in span.items() if _prop(db, name)}


def log_checkin(ws: Workspace, date: str = "today", sleep_hours: float | str | None = None,
                wakeup_time: float | str | None = None, morning_energy: float | None = None,
                evening_energy: float | None = None, satisfaction: float | None = None,
                log_complete: bool | None = None, note: str | None = None, reason: str = "",
                source: str = "me", dry_run: bool = False, city: str | None = None,
                city_until: str | None = None, still_there: bool | None = None,
                work_satisfaction: float | None = None) -> str:
    """Record that day's Daily Check-In: a new row, or an update of the existing one (only the fields given)."""
    reg = ws.registry()
    db = resolve_database(reg, "Daily Check-In")
    date_prop = _need(db, "Date")
    day = _day(ws, date).isoformat()
    values: dict[str, Any] = {}
    for arg, raw, candidates, check in (
            ("sleep_hours", sleep_hours, ("Sleep hours",), lambda r: _hours("sleep_hours", r)),
            ("wakeup_time", wakeup_time, ("Wake-up time", "Wakeup"), lambda r: _hours("wakeup_time", r)),
            ("morning_energy", morning_energy, ("Morning Energy",), lambda r: _percent("morning_energy", r)),
            ("evening_energy", evening_energy, ("Evening Energy",), lambda r: _percent("evening_energy", r)),
            ("satisfaction", satisfaction, ("Satisfaction",), lambda r: _percent("satisfaction", r)),
            ("work_satisfaction", work_satisfaction, ("Work Satisfaction",), lambda r: _percent("work_satisfaction", r)),
            ("log_complete", log_complete, ("Log Complete",), bool),
            ("note", note, ("Note", "Notes", "Highlight"), str)):
        if raw is None:
            continue
        values[_need(db, *candidates)] = check(raw)
    if city is not None:                                 # "" takes it off again
        values[_need(db, "City")] = [city.strip()] if city.strip() else None
        values.update(_city_span(ws, db, day, bool(city.strip()), city_until, still_there))
    elif city_until is not None or still_there is not None:
        raise QueryError("city_until and still_there say how long a city lasts: give the city too.")
    if not values:
        raise QueryError("Nothing to record: give at least one of sleep_hours, wakeup_time, morning_energy, "
                         "evening_energy, satisfaction, work_satisfaction, log_complete, note, city.")

    existing = proposals.rows_on_day(ws, db, date_prop, day)
    if existing:
        change = {"operation": "UPDATE", "database": db.name, "item": norm_id(existing[0]["id"]), "properties": values}
    else:
        change = {"operation": "CREATE", "database": db.name, "properties": {date_prop: day, **values}}
    why = reason.strip() or f"User reported their check-in for {day}."
    return proposals.record(ws, [change], why, source=source, dry_run=dry_run)


# -- habits_status --------------------------------------------------------------------------
def _local_day(stamp: str, tz: ZoneInfo) -> dt.date:
    if len(stamp) <= 10:
        return dt.date.fromisoformat(stamp)
    moment = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return (moment.astimezone(tz) if moment.tzinfo else moment).date()


def _period(per: str, today: dt.date) -> tuple[dt.date, dt.date] | None:
    if per == "DAY":
        return today, today
    if per == "WEEK":                                   # a rolling week: today and the 6 days before
        return today - dt.timedelta(days=6), today
    if per == "MONTH":
        first = today.replace(day=1)
        return first, (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    return None


def _count(logs: list[tuple[dt.date, float]], start: dt.date, end: dt.date, measure: str) -> float:
    inside = [(d, v) for d, v in logs if start <= d <= end]
    return sum(v for _, v in inside) if measure == "COUNT" else float(len({d for d, _ in inside}))


def _num(value: float | None) -> str:
    if value is None:
        return "?"
    return str(int(value)) if float(value).is_integer() else f"{value:.1f}"


def _sure(logs: list[tuple[dt.date, float]], start: dt.date, end: dt.date, known: set | None) -> int:
    """How many of these days say something about the habit: those marked as logged, and those with a log
    of it. The others are unknown, not missed. known=None (no day is ever marked): all of them."""
    days = [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]
    done = {d for d, _ in logs}
    return len(days) if known is None else sum(d in known or d in done for d in days)


def _streak(logs: list[tuple[dt.date, float]], per: str, target: float, today: dt.date, measure: str,
            floor: dt.date, known: set | None = None) -> str:
    """A day not logged doesn't break it (and doesn't count), nor does a week that such days could have saved;
    more than 3 days in a row, or a whole week, without logging does: nobody knows what happened then."""
    done = {d for d, _ in logs}
    first = max(floor, min(done, default=today))
    if per == "DAY":
        day = today if today in done else today - dt.timedelta(days=1)
        n = blind = 0
        while day >= first and blind <= 3 and (day in done or (known is not None and day not in known)):
            blind = 0 if day in done else blind + 1
            n, day = n + (day in done), day - dt.timedelta(days=1)
        return f"streak {n}d{'+' if day < floor else ''}" if n else ""
    if per == "WEEK":
        start = today - dt.timedelta(days=6)
        n = 1 if _count(logs, start, today, measure) >= target else 0
        week = start - dt.timedelta(days=7)               # back in blocks of 7 days
        while (end := week + dt.timedelta(days=6)) >= first:
            count, sure = _count(logs, week, end, measure), _sure(logs, week, end, known)
            if not sure or count + 7 - sure < target:
                break
            n, week = n + (count >= target), week - dt.timedelta(days=7)
        return f"streak {n} week{'s' if n != 1 else ''}" if n else ""
    return ""


def _adherence(logs, per: str, target: float, measure: str, today: dt.date, days: int, age: int | None,
               known: set | None = None) -> float | None:
    """Share of the expected amount actually done in the last `days` days (0..1), counting only the days that say
    something; a young habit is judged on its age."""
    days = min(days, age) if age is not None else days
    if days < 1:
        return None
    start = today - dt.timedelta(days=days - 1)
    expected = target / PERIOD_DAYS[per] * _sure(logs, start, today, known)
    return min(1.0, _count(logs, start, today, measure) / expected) if expected > 0 else None


def _assess(logs, per: str, target: float, measure: str, today: dt.date, met: bool, started: dt.date | None,
            known: set | None = None):
    """(level, gap, since, a28, a84): level 0 lapsed, 1 slipping, 2 due, 3 fine.

    A lapse is judged against the habit's own rhythm: a daily habit missed once is a blip, a
    habit that normally happens every few days and has been dark for weeks is a problem."""
    age = (today - started).days + 1 if started and started <= today else None
    gap = max(PERIOD_DAYS[per] / target, 1.0)
    last = max((d for d, v in logs if v > 0), default=None)
    since = (today - last).days if last else None
    a28 = _adherence(logs, per, target, measure, today, 28, age, known)
    a84 = _adherence(logs, per, target, measure, today, 84, age, known)
    begin = last + dt.timedelta(days=1) if last else started if age else None
    dark = _sure(logs, begin, today, known) if begin else HISTORY_DAYS + 1          # days known to be without it
    if met:
        return 3, gap, since, a28, a84
    if dark > max(14, 3 * gap):
        return 0, gap, since, a28, a84
    if (a28 is not None and a28 < 0.5 and dark >= 3) or dark >= 2 * gap + 2:
        return 1, gap, since, a28, a84
    return 2, gap, since, a28, a84


def _marked(ws: Workspace, reg) -> set[dt.date] | None:
    """The days marked as logged in the Daily Check-In; None if none ever is."""
    db = reg.find_database("Daily Check-In")
    date_prop, box = (_prop(db, "Date"), _prop(db, "Log Complete")) if db else (None, None)
    if not (date_prop and box):
        return None
    out = set()
    for row in rows_of(ws, db):
        start = (decode(row["properties"][date_prop]) or {}).get("start") if decode(row["properties"][box]) else None
        if start:
            out.add(dt.date.fromisoformat(start[:10]))
    return out or None


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{round(value * 100)}%"


def habits_status(ws: Workspace, date: str = "today", include_inactive: bool = False) -> str:
    """Progress of every active habit against its target, streaks, and whether today's check-in exists."""
    reg, tz = ws.registry(), ws.settings.timezone
    zone = ZoneInfo(tz)
    habits_db, logs_db = resolve_database(reg, "Habits"), resolve_database(reg, "Habits Log")
    h_status, h_measure, h_target = _prop(habits_db, "Status"), _prop(habits_db, "Measure"), _prop(habits_db, "Target")
    h_per, h_type = _prop(habits_db, "Target per"), _prop(habits_db, "Type")
    h_started = _prop(habits_db, "Started")
    l_habit, l_date, l_value = _need(logs_db, "Habit"), _need(logs_db, "Date"), _prop(logs_db, "Value")
    today = _day(ws, date)
    floor = today - dt.timedelta(days=HISTORY_DAYS)

    by_habit: dict[str, list[tuple[dt.date, float]]] = {}
    for row in rows_of(ws, logs_db):
        stamp = (decode(row["properties"][l_date]) or {}).get("start")
        if not stamp:
            continue
        day = _local_day(stamp, zone)
        if not floor <= day <= today:
            continue
        value = decode(row["properties"][l_value]) if l_value else None
        for pid in decode(row["properties"][l_habit]) or []:
            by_habit.setdefault(pid, []).append((day, 1.0 if value is None else float(value)))

    known = _marked(ws, reg)
    # Before a habit has a Started date, tracking is assumed to begin with the first log anywhere.
    first_log = min((d for entries in by_habit.values() for d, _ in entries), default=None)
    ranked, fine, limits, loose, skipped = [], [], [], [], 0
    for row in rows_of(ws, habits_db):
        props = row["properties"]
        title = next((decode(p) for p in props.values() if p["type"] == "title"), None) or "Untitled"
        label = next((decode(p) for p in props.values() if p["type"] == "unique_id"), "") or ""
        status = (decode(props[h_status]) if h_status else None) or ""
        if status.lower() in INACTIVE and not include_inactive:
            skipped += 1
            continue
        measure = ((decode(props[h_measure]) if h_measure else None) or "CHECK").upper()
        target = decode(props[h_target]) if h_target else None
        per = ((decode(props[h_per]) if h_per else None) or "").upper()
        kind = ((decode(props[h_type]) if h_type else None) or "POSITIVE").upper()
        logs = by_habit.get(norm_id(row["id"]), [])
        last = max((d for d, v in logs if v > 0), default=None)
        since = f"last {last} ({(today - last).days}d ago)" if last else f"no log in the last {HISTORY_DAYS} days"
        head = f"{label + ' · ' if label else ''}{title}" + (f" [{status}]" if status.lower() in INACTIVE else "")
        window = _period(per, today)

        started_raw = (decode(props[h_started]) or {}).get("start") if h_started and props.get(h_started) else None
        started = dt.date.fromisoformat(started_raw[:10]) if started_raw else first_log
        if kind == "NEGATIVE":
            if window and target is not None:
                count = _count(logs, *window, measure)
                verdict = "OVER the limit" if count > target else "within the limit"
                avg = _count(logs, today - dt.timedelta(days=27), today, measure) / max(
                    7, _sure(logs, today - dt.timedelta(days=27), today, known)) * PERIOD_DAYS[per]
                limits.append(f"- {head}: {_num(count)}/{_num(target)} {PER_LABEL[per]} (limit) · {verdict} · "
                              f"28d average {avg:.1f} per {PERIOD_DAYS[per]}d · {since}")
            else:
                limits.append(f"- {head}: no limit set · {since}")
        elif window is None or target is None:
            loose.append(f"- {head}: no target set · {since}")
        else:
            count = _count(logs, *window, measure)
            met = count >= target
            level, gap, days_since, a28, a84 = _assess(logs, per, target, measure, today, met, started, known)
            streak = _streak(logs, per, target, today, measure, floor, known)
            rhythm = f"usually every {_num(round(gap, 1))}d" if gap > 1 else "daily"
            quiet = ("" if days_since is None else f"quiet for {days_since}d") if level < 3 else ""
            trend = f"28d {_pct(a28)} · 84d {_pct(a84)}"
            parts = [f"{_num(count)}/{_num(target)} {PER_LABEL[per]}" + (" ✓" if met else ""), quiet or None,
                     rhythm if level < 3 else None, trend, streak or None, None if level < 3 else since]
            line = f"- {head}: " + " · ".join(x for x in parts if x)
            if level == 3:
                fine.append(line)
            else:
                ranked.append((level, -(days_since if days_since is not None else HISTORY_DAYS) / gap, line))

    ranked.sort()
    names = {0: "Lapsed: dark far longer than usual", 1: "Slipping", 2: "Due: a short miss, otherwise on rhythm"}
    sections = [(names[lv], [ln for l, _, ln in ranked if l == lv]) for lv in (0, 1, 2)]
    out = [f"Habits on {today} ({today:%a}); weekly targets count the 7 days {today - dt.timedelta(days=6)} → {today}"
           + ("; days not marked as logged are unknown, not missed" if known else "")]
    for title, lines in (*sections, ("Done / on track", fine), ("Limits", limits), ("No target", loose)):
        if lines:
            out += ["", title, *lines]
    if len(out) == 1:
        out.append("\nNo active habits.")
    if skipped:
        out.append(f"\n({skipped} paused or archived habit(s) left out.)")

    checkin_db = reg.find_database("Daily Check-In")
    if checkin_db:
        date_prop = _prop(checkin_db, "Date")
        rows = proposals.rows_on_day(ws, checkin_db, date_prop, today.isoformat()) if date_prop else []
        if rows:
            complete = _prop(checkin_db, "Log Complete")
            done = bool(complete and decode(rows[0]["properties"][complete]))
        else:
            done = False
        out.append(f"\n{today} is " + ("marked as logged." if done else "not marked as logged yet: a habit missing here "
                                                                "may only be unlogged."))
    return "\n".join(out)
