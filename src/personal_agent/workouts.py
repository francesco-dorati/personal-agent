"""Workouts from an Apple Watch, sent by an iPhone Shortcut (docs/apple-watch.md).

An iPhone automation runs when a workout starts and when it ends, and the Shortcut posts a line: the
habit it counts for and the time. Lines may come one at a time or many together (a file kept on the
phone), and sending one twice changes nothing.

    Hike 2026-12-27T15:04:00+01:00
    Hike 2026-12-27T16:20:00+01:00

Shortcuts can't read a finished workout back from Health, so the minutes come from these two times. A
second Shortcut asks which workout has no details yet ("details?"), and sends what Health measured
between its two times: distance, average heart rate, active calories.
What the user logged by hand wins: their log of that day gets the minutes, and no second one is made.
"""
from __future__ import annotations

import datetime as dt
import re
from contextlib import closing
from pathlib import Path
from zoneinfo import ZoneInfo

from . import proposals
from .query import QueryError, resolve_database
from .sleep import PROPOSED_BY, _clock, _lock, _moment, _offset, _open
from .values import decode, norm_id
from .workspace import Workspace

DETAILS = {"distance": ("Distance", 0.05, 300), "heart": ("Heart rate", 30, 230), "calories": ("Calories", 1, 20000)}
ASK_DAYS = 3                # how far back a workout's details are still asked for

PATH = "/health/workout"
LONGEST = 8 * 3600          # two times further apart than this are not one workout
SHORTEST = 2 * 60           # started and stopped by mistake


def parse(text: str, timezone: str) -> list[tuple[str, dt.datetime]]:
    """[(habit, when)], one per line. A line that isn't one is skipped: the phone sends the whole file
    every time, so a single bad line must not stop all the workouts after it. With no good line, it says why."""
    zone, out, wrong = ZoneInfo(timezone), [], None
    for line in text.replace("\r", "\n").split("\n"):
        if not line.strip():
            continue
        name, _, when = line.strip().rpartition(" ")
        try:
            if not name.strip():
                raise QueryError(f"'{line.strip()[:60]}' should be a habit and a time: check the Shortcut's Text action.")
            out.append((name.strip(), _moment(when, zone)))
        except QueryError as err:
            wrong = wrong or err
    if not out:
        raise wrong or QueryError("The file is empty: check the Shortcut's Text action.")
    return out


def sessions(times: list[float], now: float) -> list[tuple[float, float | None]]:
    """[(start, end)] of one habit's workouts, from its times. A time without its pair is a workout of
    unknown length, once it is too old to be still going on."""
    out, times, i = [], sorted(set(times)), 0
    while i < len(times):
        start, end = times[i], times[i + 1] if i + 1 < len(times) else None
        if end is not None and end - start <= LONGEST:
            if end - start >= SHORTEST:
                out.append((start, end))
            i += 2
            continue
        if now - start > LONGEST:
            out.append((start, None))
        i += 1
    return out


def _say(title: str, start: dt.datetime, minutes: int | None) -> str:
    return f"{title}, {start:%a} {start.day} {start:%b} {start:%H:%M}" + (f", {minutes} min" if minutes else "")


def _write(ws: Workspace, habit: str, start: dt.datetime, minutes: int | None) -> str:
    from .habits import _need, _prop
    from .rows import row_of
    reg = ws.registry()
    habits_db, logs_db = resolve_database(reg, "Habits"), resolve_database(reg, "Habits Log")
    pid, title = proposals._resolve_item(ws, habits_db, habit)
    link, date_prop, length = _need(logs_db, "Habit"), _need(logs_db, "Date"), _prop(logs_db, "Minutes")
    here = start.astimezone(ZoneInfo(ws.settings.timezone))
    said = _say(title, here, minutes)
    for row in proposals.rows_on_day(ws, logs_db, date_prop, here.date().isoformat()):
        linked = {norm_id(x["id"]) for x in row["properties"][link].get("relation") or []}
        if norm_id(pid) in linked and (length is None or length not in row["properties"]
                                        or decode(row["properties"][length]) is None):
            if length and minutes:
                proposals.write_synced(ws, [{"operation": "UPDATE", "database": logs_db.name, "item": norm_id(row["id"]),
                                             "properties": {length: minutes}}], f"From the Apple Watch: {said}", PROPOSED_BY)
            return said
    props = {link: pid, date_prop: f"{here:%Y-%m-%d %H:%M}", _need(logs_db, "Value"): 1}
    if length and minutes:
        props[length] = minutes
    of, to = _prop(habits_db, "Category"), _prop(logs_db, "Category")
    category = decode(row_of(ws, habits_db, pid)["properties"].get(of) or {"type": "relation", "relation": []}) if of and to else None
    if category:
        props[to] = category
    proposals.write_synced(ws, [{"operation": "CREATE", "database": logs_db.name, "properties": props}],
                           f"From the Apple Watch: {said}", PROPOSED_BY)
    return said


# -- distance, heart rate, calories -----------------------------------------------------------
def _span(ws: Workspace, logs_db, row: dict) -> tuple[dt.datetime, dt.datetime] | None:
    """When a log started and ended: it needs a time of day and Minutes, from the watch or typed."""
    from .habits import _need, _prop
    length, props = _prop(logs_db, "Minutes"), row["properties"]
    start = (decode(props[_need(logs_db, "Date")]) or {}).get("start") or ""
    minutes = decode(props[length]) if length in props else None
    if "T" not in start or not minutes:
        return None
    begin = dt.datetime.fromisoformat(start.replace("Z", "+00:00")).astimezone(ZoneInfo(ws.settings.timezone))
    return begin, begin + dt.timedelta(minutes=minutes)


def _workout_rows(ws: Workspace, now: dt.datetime) -> list[tuple[dt.datetime, dt.datetime, dict]]:
    """The last days' logs of the Health habits that have a start and a length, newest first."""
    from .habits import _prop
    from .rows import rows_of
    logs_db = resolve_database(ws.registry(), "Habits Log")
    category, out = next((p for p in logs_db.properties if p.name == _prop(logs_db, "Category")), None), []
    kinds = ws.registry().database_by_id(category.relation_to) if category and category.relation_to else None
    for row in rows_of(ws, logs_db):
        span = _span(ws, logs_db, row)
        if span and span[1] <= now and (now - span[0]).days < ASK_DAYS:
            linked = row["properties"].get(category.name, {}).get("relation") or [] if category else []
            if kinds is None or any(ws.names.name_of(kinds, norm_id(x["id"])).lower() == "health" for x in linked):
                out.append((*span, row))
    return sorted(out, key=lambda x: x[0], reverse=True)


def _empty(ws: Workspace, row: dict) -> bool:
    return all(decode(row["properties"][name]) is None for name, _, _ in DETAILS.values() if name in row["properties"])


def ask(ws: Workspace, now: dt.datetime) -> str:
    """The start and the end, on two lines, of the newest workout without details; or "none"."""
    for start, end, row in _workout_rows(ws, now):
        if _empty(ws, row):
            return f"{start.isoformat(timespec='seconds')}\n{end.isoformat(timespec='seconds')}"
    return "none"


def details(ws: Workspace, text: str, now: dt.datetime) -> str:
    """What Health has for that time: "details", the two times as `ask` gave them, then "distance 5.2"
    (km), "heart 104", "calories 310". Only empty fields are filled: what the user typed wins."""
    zone, times, found = ZoneInfo(ws.settings.timezone), [], {}
    for line in text.replace("\r", "\n").split("\n")[1:]:
        word, _, value = line.strip().partition(" ")
        if word.lower() in DETAILS:
            number = re.search(r"\d+(?:[.,]\d+)?", value.replace("\u202f", "").replace("\u00a0", ""))
            name, low, high = DETAILS[word.lower()]
            if number and low <= (n := float(number.group().replace(",", "."))) <= high:
                found[name] = round(n, 2) if name == "Distance" else round(n)
        elif line.strip():
            times.append(_moment(line, zone))
    if not times:
        raise QueryError("The workout's times are missing: check the Shortcut's last Text action.")
    row = next((r for s, _, r in _workout_rows(ws, now) if abs((s - times[0]).total_seconds()) < 60), None)
    if row is None:
        raise QueryError("No workout starts at that time in Habits Log.")
    props = {k: v for k, v in found.items() if k in row["properties"] and decode(row["properties"][k]) is None}
    said = ", ".join(f"{k} {v:g}" for k, v in props.items())
    if not props:
        raise QueryError("Health has nothing for that time yet: try again when the watch has synced.")
    proposals.write_synced(ws, [{"operation": "UPDATE", "database": "Habits Log", "item": norm_id(row["id"]), "properties": props}],
                           f"From the Apple Watch: {said}", PROPOSED_BY)
    return f"Saved: {said}."


def receive(ws: Workspace, text: str, now: dt.datetime | None = None) -> str:
    """Keep the times the Shortcut sent and log each finished workout once. Returns a line for the phone.
    "details?" and "details …" are the second Shortcut's: see `ask` and `details`."""
    now = now or dt.datetime.now(dt.timezone.utc)
    if text.strip().lower() == "details?":
        return ask(ws, now)
    if text.strip().lower().startswith("details"):
        return details(ws, text.strip(), now)
    found = parse(text, ws.settings.timezone)
    stamp = now.timestamp()
    done, failed = [], []
    with _lock, closing(_open(Path(ws.settings.state_dir))) as db:
        db.execute("CREATE TABLE IF NOT EXISTS workouts (habit TEXT, start REAL, PRIMARY KEY (habit, start))")
        db.executemany("INSERT OR IGNORE INTO samples VALUES ('workout', ?, ?, ?, ?)",
                       [(when.timestamp(), when.timestamp(), name, _offset(when)) for name, when in found])
        db.commit()
        for name in dict.fromkeys(n for n, _ in found):
            zones = dict(db.execute("SELECT start, utc_offset FROM samples WHERE kind = 'workout' AND value = ?", (name,)))
            for start, end in sessions(list(zones), stamp):
                if db.execute("SELECT 1 FROM workouts WHERE habit = ? AND start = ?", (name, start)).fetchone():
                    continue                            # logged before: if the user removed it, it stays removed
                minutes = round((end - start) / 60) if end else None
                try:
                    done.append(_write(ws, name, _clock(start, zones[start]), minutes))
                except QueryError as err:               # one wrong name must not stop the others
                    failed.append(f"{name}: {err}")
                    break
                db.execute("INSERT INTO workouts VALUES (?, ?)", (name, start))
                db.commit()
    if failed:
        raise QueryError(" ".join(failed) + (f" Logged: {'; '.join(done)}." if done else ""))
    return f"Logged: {'; '.join(done)}." if done else "Nothing new: a workout is logged when it ends."
