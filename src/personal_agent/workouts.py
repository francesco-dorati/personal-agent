"""Workouts from an Apple Watch, sent by an iPhone Shortcut (docs/apple-watch.md).

An iPhone automation runs when a workout starts and when it ends, and the Shortcut posts a line: the
habit it counts for and the time. Lines may come one at a time or many together (a file kept on the
phone), and sending one twice changes nothing.

    Hike 2026-12-27T15:04:00+01:00
    Hike 2026-12-27T16:20:00+01:00

Shortcuts can't read a finished workout back from Health, so the minutes come from these two times. A
second Shortcut sends the last days' distance, heart rate and active calories, and each workout gets
what falls between its two times.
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
from .sleep import PROPOSED_BY, _blocks, _clock, _columns, _lock, _moment, _offset, _open
from .values import decode, norm_id
from .workspace import Workspace

DETAILS = {"distance": ("Distance", 0.05, 300), "heart": ("Heart rate", 30, 230), "calories": ("Calories", 1, 20000)}
UNITS = {"Distance": "km", "Heart rate": "bpm", "Calories": "kcal"}
LATE = dt.timedelta(minutes=3)
ASK_DAYS = 3                # how far back a workout's details are still looked for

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


def name_of(row: dict) -> str:
    return next((decode(p) for p in row["properties"].values() if p.get("type") == "title"), "") or "Workout"


def _empty(ws: Workspace, row: dict) -> bool:
    return all(decode(row["properties"][name]) is None for name, _, _ in DETAILS.values() if name in row["properties"])


def _samples(text: str, zone: ZoneInfo) -> dict[str, list[tuple[dt.datetime, float]]]:
    """{"distance" | "heart" | "calories": [(when, number)]}, from the Shortcut's blocks."""
    blocks, out = _blocks(text), {}
    for key in DETAILS:
        out[key] = []
        for when, value in _columns(blocks, f"{key} date", f"{key} value"):
            number = re.search(r"\d+(?:[.,]\d+)?", value)
            if number:
                n = float(number.group().replace(",", "."))
                metres = key == "distance" and re.search(r"\d\s*m$", value.strip().lower())
                out[key].append((_moment(when, zone), n / 1000 if metres else n))
    return out


def _received(found: dict, waiting: list, zone: ZoneInfo) -> str:
    """What the phone sent, against the newest workout still waiting: which search falls short, and how."""
    start, end, row = waiting[0]
    said = []
    for key, pairs in found.items():
        times = sorted(when.astimezone(zone) for when, _ in pairs)
        said.append(f"{key} {len(times)} samples" + (
            f" from {times[0]:%d/%m %H:%M} to {times[-1]:%d/%m %H:%M}, "
            f"{sum(start <= when < end for when in times)} in the workout" if times else ""))
    return f"{name_of(row)} {start:%d/%m %H:%M}-{end:%H:%M}. Received: {'; '.join(said)}."


def details(ws: Workspace, text: str, now: dt.datetime) -> str:
    """The last days' distance, heart rate and calories, as Health has them: each recent workout without
    details gets those between its start and its end. What the user typed stays. A workout the samples
    don't cover whole (older than they go, or not synced by the watch yet) waits for the next time."""
    found = _samples(text, ZoneInfo(ws.settings.timezone))
    every = [when for pairs in found.values() for when, _ in pairs]
    if not every:
        raise QueryError("Health sent no samples: check the three searches of the Shortcut.")
    first, last, done, waiting = min(every), max(every), [], []
    for start, end, row in _workout_rows(ws, now):
        if not _empty(ws, row):
            continue
        if start < first - dt.timedelta(minutes=10) or last < end - dt.timedelta(minutes=5):
            waiting.append((start, end, row))
            continue
        props, cut = {}, False
        for key, (name, low, high) in DETAILS.items():
            inside = [n for when, n in found[key] if start <= when < end]
            if name not in row["properties"] or not inside:
                continue
            total = sum(inside) / len(inside) if key == "heart" else sum(inside)
            # the Shortcut sends only the newest ones: a measure that begins after the workout did is
            # missing its first part (a few metres at home, without a real distance, don't matter)
            if min(when for when, _ in found[key]) > start + LATE and (key != "distance" or total >= 0.1):
                cut = True
            if low <= total <= high:
                props[name] = round(total, 2) if key == "distance" else round(total)
        if cut or not props:
            waiting.append((start, end, row))
            continue
        said = f"{name_of(row)}, {start:%a} {start.day} {start:%b} {start:%H:%M}: " + ", ".join(
            f"{v:g} {UNITS[k]}" for k, v in props.items())
        proposals.write_synced(ws, [{"operation": "UPDATE", "database": "Habits Log", "item": norm_id(row["id"]),
                                     "properties": props}], f"From the Apple Watch: {said}", PROPOSED_BY)
        done.append(said)
    if done:
        return f"Saved: {'; '.join(done)}."
    return ("Nothing saved yet: the samples don't cover the whole workout. If it just ended, try again in a few "
            "minutes; if it was a while ago, raise the Limit of the three searches. "
            + _received(found, waiting, ZoneInfo(ws.settings.timezone))) if waiting \
        else "Nothing to fill: no recent workout is missing its details."


def receive(ws: Workspace, text: str, now: dt.datetime | None = None) -> str:
    """Keep the times the Shortcut sent and log each finished workout once. Returns a line for the phone.
    Text that begins with a "#" block is the second Shortcut's: see `details`."""
    now = now or dt.datetime.now(dt.timezone.utc)
    if text.lstrip().startswith("#"):
        return details(ws, text, now)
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
