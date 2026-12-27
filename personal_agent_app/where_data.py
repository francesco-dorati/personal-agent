"""Where you were on a day, without logging it every day. What you say yourself comes first: a
check-in's City, for that day only, up to City Until, or, with Still There, until the next
change. Then trips and longer stays (Experiences). Pure functions, tested in tests/."""
from __future__ import annotations

import datetime as dt

from .experiences_data import LIVING, experiences
from .habits_data import _date_of, _get
from .hobbies_data import _names

NOTHING = {"city": "", "label": "", "why": "", "own": False, "until": "", "still": False}


def set_by_you(habits_bundle: dict | None) -> list[dict]:
    """The check-ins that say a city, the first one first: [{day, city, until, still}]. until is
    the last day it covers by itself (the same day if it's just that one)."""
    found = {}
    for r in ((habits_bundle or {}).get("rows", {}) or {}).get("Daily Check-In", []) or []:
        p = r.get("properties", {}) or {}
        day, city = _date_of(_get(p, "Date")) or _date_of(r.get("title")), _names(_get(p, "City"))
        if day and city:
            until = _date_of(_get(p, "City Until"))
            found[day] = {"day": day.isoformat(), "city": city[0], "still": bool(_get(p, "Still There")),
                          "until": max(day, until or day).isoformat()}
    return [found[d] for d in sorted(found)]


def _stays(hobbies_bundle: dict | None) -> tuple[list[dict], list[dict]]:
    trips, living = [], []
    for e in experiences(hobbies_bundle):
        if not e["start"]:
            continue
        cities = [c.strip() for c in e["city"].split(",") if c.strip()]
        is_stay = e["type"] == LIVING
        one = {"name": e["name"], "start": e["start"], "end": e["end"] or ("9999" if is_stay else e["start"]),
               "cities": cities, "label": e["city"] or e["country"] or e["name"]}
        # an evening out without a place says nothing about where you were
        if is_stay or cities or e["country"] or e["end"]:
            (living if is_stay else trips).append(one)
    return trips, living


def where(habits_bundle: dict | None, hobbies_bundle: dict | None, day: str) -> dict:
    """{city, label, why, own, until, still}: city is one of your cities ("" if it isn't just
    one), own when this day's check-in says it (then until and still are that check-in's)."""
    return finder(habits_bundle, hobbies_bundle)(day)


def finder(habits_bundle: dict | None, hobbies_bundle: dict | None):
    """`where` for many days: the rows are read once."""
    said, (trips, living) = set_by_you(habits_bundle), _stays(hobbies_bundle)
    return lambda day: _where(said, trips, living, day)


def _where(said: list[dict], trips: list[dict], living: list[dict], day: str) -> dict:
    mine = [m for m in said if m["day"] <= day]
    if mine and mine[-1]["day"] == day:
        m = mine[-1]
        return {**NOTHING, "city": m["city"], "label": m["city"], "own": True, "still": m["still"],
                "until": m["until"] if m["until"] > day else ""}
    stretch = next((m for m in reversed(mine) if m["until"] >= day), None)
    if stretch:
        return {**NOTHING, "city": stretch["city"], "label": stretch["city"],
                "why": f"{_short(stretch['day'])} to {_short(stretch['until'])}"}
    going = [m for m in mine if m["still"]]
    trip = max((t for t in trips if t["start"] <= day <= t["end"]), key=lambda t: t["start"], default=None)
    if trip:
        inside = [m for m in going if m["day"] >= trip["start"]]
        return _since(inside[-1]) if inside else _from(trip)

    def ended_with_a_trip(m: dict) -> bool:
        """Said during a trip, so it was about the trip, unless it's its last day somewhere else."""
        return any(t["start"] <= m["day"] <= t["end"] and not (m["day"] == t["end"] and m["city"] not in t["cities"])
                   for t in trips)
    last = next((m for m in reversed(going) if not ended_with_a_trip(m)), None)
    stay = max((s for s in living if s["start"] <= day), key=lambda s: s["start"], default=None)
    if last and (stay is None or last["day"] >= stay["start"]):
        over = stay and day > stay["end"] >= last["day"] and last["city"] in stay["cities"]
        return dict(NOTHING) if over else _since(last)
    return _from(stay) if stay and day <= stay["end"] else dict(NOTHING)


def _short(day: str) -> str:
    d = dt.date.fromisoformat(day)
    return f"{d.day} {d:%b}"


def _since(m: dict) -> dict:
    return {**NOTHING, "city": m["city"], "label": m["city"], "why": f"since {_short(m['day'])}"}


def _from(e: dict) -> dict:
    return {**NOTHING, "city": e["cities"][0] if len(e["cities"]) == 1 else "", "label": e["label"],
            "why": f"from {e['name']}"}


def recent(habits_bundle: dict | None, hobbies_bundle: dict | None, most: int = 6) -> list[str]:
    """Cities to pick from: the ones you were in lately first, then your others."""
    trips, living = _stays(hobbies_bundle)
    seen = [*((m["day"], m["city"]) for m in set_by_you(habits_bundle)), *((e["start"], c) for e in trips + living for c in e["cities"])]
    names = [c for _, c in sorted(seen, reverse=True)]
    names += [r["title"] for r in ((hobbies_bundle or {}).get("rows", {}) or {}).get("Cities", []) or [] if r.get("title")]
    return list(dict.fromkeys(names))[:most]
