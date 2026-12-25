"""Sleep from an Apple Watch, sent by an iPhone Shortcut (docs/apple-watch.md).

The Shortcut posts the last 3 days of Health samples as plain text to /health/sleep. The samples
stay on this machine (`<state dir>/health.sqlite`); each night becomes a few numbers in that
morning's Daily Check-In, written at once with the same history as any synced change.

    #sleep start           one ISO 8601 date per line, in the same order in every sleep block
    #sleep end
    #sleep stage           Core, Deep, REM, Awake, In Bed… (English or Italian)
    #hrv date / #hrv value, #breathing date / …, #resting date / …     optional

What the user typed wins: a value is written only if it is empty, or still what the watch wrote.
A night never counts as the user's check-in (Log Complete stays as it is).
"""
from __future__ import annotations

import datetime as dt
import os
import re
import sqlite3
import threading
from contextlib import closing
from pathlib import Path
from statistics import mean, median
from zoneinfo import ZoneInfo

from . import proposals
from .query import QueryError, resolve_database
from .values import decode, norm_id
from .workspace import Workspace

PATH = "/health/sleep"
MAX_BYTES = 2_000_000
PROPOSED_BY = "apple-watch"
SPLIT = 3 * 3600            # awake for longer than this: two separate sleeps (a night, then a nap)
SHORTEST = 2 * 3600         # less sleep than this is a nap, not a night
RECENT = 48 * 3600          # nights older than this may be cut by the Shortcut's 3-day window: left alone
EARLIER_NIGHTS = 13         # bedtime is compared with this many nights before it …
ENOUGH_NIGHTS = 3           # … and with fewer than this many there is no quality yet

STAGES = {"core": "core", "principale": "core", "essenziale": "core", "light": "core",
          "deep": "deep", "profondo": "deep", "rem": "rem",
          "asleep": "asleep", "unspecified": "asleep", "asleepunspecified": "asleep", "addormentato": "asleep",
          "awake": "awake", "sveglio": "awake", "veglia": "awake",
          "inbed": "bed", "aletto": "bed"}
VITALS = {"hrv": "HRV", "breathing": "Breathing rate", "resting": "Resting heart rate"}
# what the check-in can hold: (our key, property names). Any property the database lacks is skipped.
FIELDS = (("hours", ("Sleep hours",)), ("woke", ("Wake-up time", "Wakeup")), ("fell_asleep", ("Fell asleep",)),
          ("quality", ("Sleep quality",)), ("deep", ("Deep sleep",)), ("rem", ("REM sleep",)),
          ("awake", ("Time awake",)), *((key, (name,)) for key, name in VITALS.items()))
_lock = threading.Lock()


# -- reading what the Shortcut sent -----------------------------------------------------------
def _blocks(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in text.replace("\r", "\n").split("\n"):
        line = line.strip()
        if line.startswith("#"):
            current = out.setdefault(" ".join(line[1:].lower().split()), [])
        elif line and current is not None:
            current.append(line)
    return out


def _moment(text: str, zone: ZoneInfo) -> dt.datetime:
    try:
        when = dt.datetime.fromisoformat(text)
    except ValueError:
        when = None
    if when is None or len(text) < 16:
        raise QueryError(f"'{text[:40]}' is not a full date. In the Shortcut, tap each date and set "
                         "Date Format: ISO 8601, with Include ISO 8601 Time on.")
    return when if when.tzinfo else when.replace(tzinfo=zone)


def _columns(blocks: dict, *names: str) -> list[tuple[str, ...]]:
    columns = [blocks.get(n, []) for n in names]
    if len({len(c) for c in columns}) > 1:
        raise QueryError("These blocks should have the same number of lines: "
                         + ", ".join(f"#{n} has {len(c)}" for n, c in zip(names, columns)) + ".")
    return list(zip(*columns))


def parse(text: str, timezone: str) -> tuple[list[tuple], dict[str, list[tuple]]]:
    """([(start, end, stage)], {vital: [(when, number)]}). Anything unclear is refused, not guessed."""
    zone, blocks = ZoneInfo(timezone), _blocks(text)
    if "sleep start" not in blocks:
        raise QueryError("There is no '#sleep start' block: check the Shortcut's Text action.")
    sleep, unknown = [], set()
    for start, end, stage in _columns(blocks, "sleep start", "sleep end", "sleep stage"):
        known = STAGES.get(re.sub(r"[^a-z]", "", stage.lower()))
        if known is None:
            unknown.add(stage)
            continue
        a, b = _moment(start, zone), _moment(end, zone)
        if b > a:
            sleep.append((a, b, known))
    if unknown:
        raise QueryError(f"Unknown sleep stage: {', '.join(sorted(unknown))[:200]}. Nothing was saved; "
                         "add it to STAGES in sleep.py.")
    vitals = {}
    for key in VITALS:
        vitals[key] = []
        for when, value in _columns(blocks, f"{key} date", f"{key} value"):
            number = re.search(r"\d+(?:[.,]\d+)?", value)
            if number:
                vitals[key].append((_moment(when, zone), float(number.group().replace(",", "."))))
    return sleep, vitals


# -- the samples, kept on this machine --------------------------------------------------------
def _open(folder: Path) -> sqlite3.Connection:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "health.sqlite"
    db = sqlite3.connect(path)
    os.chmod(path, 0o600)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS samples (kind TEXT, start REAL, end REAL, value TEXT, utc_offset INTEGER,
                                            PRIMARY KEY (kind, start, end, value));
        CREATE TABLE IF NOT EXISTS written (day TEXT, field TEXT, value REAL, PRIMARY KEY (day, field));""")
    return db


def _offset(when: dt.datetime) -> int:
    return int(when.utcoffset().total_seconds())


def _store(db: sqlite3.Connection, sleep: list[tuple], vitals: dict) -> None:
    if sleep:
        # The watch may redraw a night after the first sync, so what was sent replaces what was kept
        # from there on. Each sample keeps the time zone it was first seen in: after a flight the
        # phone writes old nights in the new zone, and they must not move.
        first = min(a.timestamp() for a, _, _ in sleep)
        zones = dict(((s, e), o) for s, e, o in db.execute(
            "SELECT start, end, utc_offset FROM samples WHERE kind = 'sleep' AND start >= ?", (first,)))
        db.execute("DELETE FROM samples WHERE kind = 'sleep' AND start >= ?", (first,))
        db.executemany("INSERT OR IGNORE INTO samples VALUES ('sleep', ?, ?, ?, ?)", [
            (a.timestamp(), b.timestamp(), stage, zones.get((a.timestamp(), b.timestamp()), _offset(b)))
            for a, b, stage in sleep])
    for key, found in vitals.items():
        db.executemany("INSERT OR IGNORE INTO samples VALUES (?, ?, ?, ?, ?)", [
            (key, when.timestamp(), when.timestamp(), str(number), _offset(when)) for when, number in found])


# -- from samples to nights -------------------------------------------------------------------
def _merge(spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for start, end in sorted(spans):
        if out and start <= out[-1][1]:
            out[-1][1] = max(out[-1][1], end)
        else:
            out.append([start, end])
    return [(a, b) for a, b in out]


def _total(spans: list[tuple[float, float]]) -> float:
    return sum(b - a for a, b in _merge(spans))


def _clock(stamp: float, offset: int) -> dt.datetime:
    return dt.datetime.fromtimestamp(stamp, dt.timezone(dt.timedelta(seconds=offset)))


def _hour(when: dt.datetime) -> float:
    return round(when.hour + when.minute / 60, 2)


def nights(db: sqlite3.Connection) -> list[dict]:
    """Every night kept, oldest first; filed under the day the user woke up."""
    rows = [r for r in db.execute("SELECT start, end, value, utc_offset FROM samples WHERE kind = 'sleep' ORDER BY start")
            if r[2] not in ("awake", "bed")]
    groups: list[list[tuple]] = []
    reach = 0.0
    for row in rows:
        if not groups or row[0] - reach > SPLIT:
            groups.append([])
            reach = 0.0
        groups[-1].append(row)
        reach = max(reach, row[1])
    best: dict[str, dict] = {}
    for group in groups:
        asleep = _merge([(s, e) for s, e, _, _ in group])
        slept = _total(asleep)
        if slept < SHORTEST:
            continue
        start, end = asleep[0][0], asleep[-1][1]
        offset = max(group, key=lambda r: r[1])[3]
        woke, fell = _clock(end, offset), _clock(start, offset)
        stage = lambda name: [(s, e) for s, e, v, _ in group if v == name]                  # noqa: E731
        staged = any(v in ("core", "deep", "rem") for _, _, v, _ in group)
        night = {"day": woke.date().isoformat(), "start": start, "end": end, "slept": slept,
                 "hours": round(slept / 3600, 2), "woke": _hour(woke), "fell_asleep": _hour(fell),
                 "deep": round(_total(stage("deep")) / 60) if staged else None,
                 "rem": round(_total(stage("rem")) / 60) if staged else None,
                 "awake": round((end - start - slept) / 60)}
        if night["day"] not in best or slept > best[night["day"]]["slept"]:
            best[night["day"]] = night
    out = [best[day] for day in sorted(best)]
    for i, night in enumerate(out):
        for key in ("hrv", "breathing"):
            found = [float(v) for (v,) in db.execute(
                "SELECT value FROM samples WHERE kind = ? AND start BETWEEN ? AND ?", (key, night["start"], night["end"]))]
            night[key] = round(mean(found), 1) if found else None
        resting = [float(v) for s, v, o in db.execute(
            "SELECT start, value, utc_offset FROM samples WHERE kind = 'resting' ORDER BY start")
            if _clock(s, o).date().isoformat() == night["day"]]
        night["resting"] = round(resting[-1]) if resting else None        # the watch refines it through the day
        night["quality"] = quality(night, out[max(0, i - EARLIER_NIGHTS):i])
    return out


def quality(night: dict, before: list[dict], goal: float = 8.0) -> int | None:
    """0-100, split like Apple's Sleep Score (which apps can't read), with rules of our own:
    duration 50 (all at `goal` hours, none at 3), bedtime 30 (all within 30 minutes of the usual one,
    then 1 less every 5 minutes), interruptions 20 (all up to 10 minutes awake, then 1 less every 3)."""
    if len(before) < ENOUGH_NIGHTS:
        return None
    evening = lambda n: (n["fell_asleep"] - 12) % 24                    # noqa: E731  hours after noon: 23:00 → 11, 1:00 → 13
    off = abs(evening(night) - median(evening(n) for n in before)) * 60
    duration = 50 * min(1.0, max(0.0, (night["hours"] - 3) / (goal - 3)))
    return round(duration + max(0.0, 30 - max(0.0, off - 30) / 5) + max(0.0, 20 - max(0.0, night["awake"] - 10) / 3))


# -- into the check-in ------------------------------------------------------------------------
def _hm(hours: float) -> str:
    minutes = round(hours * 60)
    return f"{minutes // 60}:{minutes % 60:02d}"


def _say(night: dict) -> str:
    text = (f"{dt.date.fromisoformat(night['day']):%a %-d %b}: slept {_hm(night['hours'])}, "
            f"{_hm(night['fell_asleep'])} → {_hm(night['woke'])}")
    return text + (f", quality {night['quality']}" if night["quality"] is not None else "")


def _same(a, b) -> bool:
    return a is not None and b is not None and abs(float(a) - float(b)) < 0.005


def _write(ws: Workspace, db: sqlite3.Connection, night: dict) -> None:
    from .habits import _need, _prop
    checkins = resolve_database(ws.registry(), "Daily Check-In")
    date_prop, day = _need(checkins, "Date"), night["day"]
    rows = proposals.rows_on_day(ws, checkins, date_prop, day)
    now = rows[0]["properties"] if rows else {}
    ours = dict(db.execute("SELECT field, value FROM written WHERE day = ?", (day,)))
    props = {}
    for key, names in FIELDS:
        name, value = _prop(checkins, *names), night.get(key)
        if name is None or value is None:
            continue
        current = decode(now[name]) if name in now else None
        if current is not None and not _same(current, ours.get(key)):
            continue                                    # the user typed it: theirs wins
        if not _same(current, value):
            props[name] = value
            ours[key] = value
    if not props:
        return
    change = ({"operation": "UPDATE", "database": checkins.name, "item": norm_id(rows[0]["id"]), "properties": props}
              if rows else {"operation": "CREATE", "database": checkins.name, "properties": {date_prop: day, **props}})
    proposals.write_synced(ws, [change], f"Sleep from the Apple Watch, {_say(night)}", PROPOSED_BY)
    db.executemany("INSERT OR REPLACE INTO written VALUES (?, ?, ?)", [(day, k, v) for k, v in ours.items()])
    db.commit()


def receive(ws: Workspace, text: str, now: dt.datetime | None = None) -> str:
    """Keep what the Shortcut sent and bring the last nights into their check-ins. Safe to repeat.
    Returns one line for the phone: the latest night."""
    sleep, vitals = parse(text, ws.settings.timezone)
    stamp = (now or dt.datetime.now(dt.timezone.utc)).timestamp()
    with _lock, closing(_open(Path(ws.settings.state_dir))) as db:
        _store(db, sleep, vitals)
        db.commit()
        recent = [n for n in nights(db) if n["end"] >= stamp - RECENT]
        for night in recent:
            _write(ws, db, night)
    if not recent:
        return "No night from the watch in the last two days."
    return _say(recent[-1])
