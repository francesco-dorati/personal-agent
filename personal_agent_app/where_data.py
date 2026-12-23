"""Where you were on a day, without logging it every day: a check-in says it only when it
changes, trips and longer stays (Experiences) say it by themselves, and every other day keeps
the last answer. Pure functions, tested in tests/."""
from __future__ import annotations

import datetime as dt

from .experiences_data import LIVING, experiences
from .habits_data import _date_of, _get
from .hobbies_data import _names

NOTHING = {"city": "", "label": "", "why": "", "own": False}


def set_by_you(habits_bundle: dict | None) -> list[tuple[str, str]]:
    """[(day, city)] from the check-ins that say a city, the first one first."""
    found = {}
    for r in ((habits_bundle or {}).get("rows", {}) or {}).get("Daily Check-In", []) or []:
        p = r.get("properties", {}) or {}
        day, city = _date_of(_get(p, "Date")) or _date_of(r.get("title")), _names(_get(p, "City"))
        if day and city:
            found[day.isoformat()] = city[0]
    return sorted(found.items())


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
    """{city, label, why, own}: city is one of your cities ("" if it isn't just one), own when
    this day's check-in says it."""
    mine = [m for m in set_by_you(habits_bundle) if m[0] <= day]
    if mine and mine[-1][0] == day:
        return {"city": mine[-1][1], "label": mine[-1][1], "why": "", "own": True}
    trips, living = _stays(hobbies_bundle)
    trip = max((t for t in trips if t["start"] <= day <= t["end"]), key=lambda t: t["start"], default=None)
    if trip:
        inside = [m for m in mine if m[0] >= trip["start"]]
        return _since(inside[-1]) if inside else _from(trip)

    def ended_with_a_trip(m: tuple[str, str]) -> bool:
        """Said during a trip, so it was about the trip, unless it's its last day somewhere else."""
        return any(t["start"] <= m[0] <= t["end"] and not (m[0] == t["end"] and m[1] not in t["cities"]) for t in trips)
    last = next((m for m in reversed(mine) if not ended_with_a_trip(m)), None)
    stay = max((s for s in living if s["start"] <= day), key=lambda s: s["start"], default=None)
    if last and (stay is None or last[0] >= stay["start"]):
        over = stay and day > stay["end"] >= last[0] and last[1] in stay["cities"]
        return dict(NOTHING) if over else _since(last)
    return _from(stay) if stay and day <= stay["end"] else dict(NOTHING)


def _since(m: tuple[str, str]) -> dict:
    d = dt.date.fromisoformat(m[0])
    return {"city": m[1], "label": m[1], "why": f"since {d.day} {d:%b}", "own": False}


def _from(e: dict) -> dict:
    return {"city": e["cities"][0] if len(e["cities"]) == 1 else "", "label": e["label"], "why": f"from {e['name']}",
            "own": False}


def recent(habits_bundle: dict | None, hobbies_bundle: dict | None, most: int = 6) -> list[str]:
    """Cities to pick from: the ones you were in lately first, then your others."""
    trips, living = _stays(hobbies_bundle)
    seen = [*set_by_you(habits_bundle), *((e["start"], c) for e in trips + living for c in e["cities"])]
    names = [c for _, c in sorted(seen, reverse=True)]
    names += [r["title"] for r in ((hobbies_bundle or {}).get("rows", {}) or {}).get("Cities", []) or [] if r.get("title")]
    return list(dict.fromkeys(names))[:most]
