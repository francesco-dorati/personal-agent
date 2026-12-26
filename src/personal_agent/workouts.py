"""Workouts from an Apple Watch, sent by an iPhone Shortcut (docs/apple-watch.md).

An iPhone automation runs when a workout starts and when it ends, and adds a line to a file on the
phone: the habit it counts for and the time. The Shortcut then posts the whole file, so a workout
done without signal arrives with the next one, and sending a line twice changes nothing.

    Hike 2026-12-27T15:04:00+01:00
    Hike 2026-12-27T16:20:00+01:00

Shortcuts can't read a finished workout back from Health, so the minutes come from these two times.
What the user logged by hand wins: their log of that day gets the minutes, and no second one is made.
"""
from __future__ import annotations

import datetime as dt
from contextlib import closing
from pathlib import Path
from zoneinfo import ZoneInfo

from . import proposals
from .query import QueryError, resolve_database
from .sleep import PROPOSED_BY, _clock, _lock, _moment, _offset, _open
from .values import decode, norm_id
from .workspace import Workspace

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


def receive(ws: Workspace, text: str, now: dt.datetime | None = None) -> str:
    """Keep the times the Shortcut sent and log each finished workout once. Returns a line for the phone."""
    found = parse(text, ws.settings.timezone)
    stamp = (now or dt.datetime.now(dt.timezone.utc)).timestamp()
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
