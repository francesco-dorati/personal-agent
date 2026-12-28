"""Analysis on Tracking: what the parts of your life do together. Habits, films, the journal, meetings, sleep,
how the day went and where you were, day by day. Pure Python, no Reflex.

A link is shown only when it is unlikely to be chance: days are compared within the same month (so two things
you both did a lot in spring aren't "linked" for that alone), only days marked as logged count, only from when
both were being logged, and each side needs enough days.
"""
from __future__ import annotations

import datetime as dt
import math
import re
from collections import Counter, defaultdict
from statistics import mean, median, variance

from .habits_data import START, TYPE_COLOUR, _date_of, _get, _number, _parse, _short, day_types, logged_days
from .screen_data import COLOUR as PHONE, awake, hours as phone_hours
from .sleep_data import _nights, length
from .theme import C

SIDE = 8                  # days needed with it, and without it
SURE = 2.6                # how far from chance (standard deviations): about 1 in 100
GAP = 0.10                # and at least 10 points apart
STAY = 14                 # logged days in a place before it is compared
RATED = 5                 # rated days needed on each side
PLACES = ["#6f8fc9", "#b98a5a", "#7fa37a", "#b07aa1", "#5fa8a3", "#a8a05a"]


def _rows(bundle: dict | None, name: str) -> list[dict]:
    return ((bundle or {}).get("rows", {}) or {}).get(name, []) or []


def films(bundle: dict | None, today: dt.date) -> dict[dt.date, list[dict]]:
    out = defaultdict(list)
    for r in _rows(bundle, "Movies"):
        p = r.get("properties", {}) or {}
        for day in {_date_of(_get(p, "First Watched")), _date_of(_get(p, "Last Watched"))} - {None}:
            if START <= day <= today:
                out[day].append({"title": r.get("title") or "Untitled", "rating": _number(_get(p, "Rating"))})
    return out


def events(bundle: dict | None, faces: list[dict], today: dt.date) -> list[dict]:
    """What can happen on a day: every habit, and films, journal entries and meetings from their own
    databases. A film counts for the habit about films if there is one, a journal entry likewise."""
    _, logs, _ = _parse(bundle or {}, today)
    out = [{**f, "domain": f["category"], "days": {d for d, v in logs.get(f["name"], []) if v > 0}} for f in faces]

    def add(word: str, name: str, emoji: str, colour: str, days: set):
        mine = next((e for e in out if re.search(word, e["name"].lower())), None)
        if mine:
            mine["days"] |= days
        elif days:
            out.append({"id": "", "name": name, "colour": colour, "slug": "", "category": name, "icon_kind": "emoji",
                        "icon": emoji, "domain": name, "days": days})
    add(r"\b(movie|film|cinema)", "Film", "🎬", C["peach"], set(films(bundle, today)))
    dated = lambda name, ok=lambda p: True: {                              # noqa: E731
        d for r in _rows(bundle, name) if (d := _date_of(_get(r.get("properties", {}) or {}, "Date")))
        and START <= d <= today and ok(r.get("properties", {}) or {})}
    add(r"\bjournal", "Journal", "📓", C["sand"], dated("Journaling"))
    out.append({"id": "", "name": "Meetings", "colour": C["teal"], "slug": "", "category": "Work", "icon_kind": "emoji", "icon": "💼",
                "domain": "Meetings", "days": dated("Interactions", lambda p: "mail" not in str(_get(p, "Type") or "").lower())})
    return [e for e in out if e["days"]]


def _far(a: set, b: set, days: list[dt.date]) -> float:
    """How far from chance a and b are on these days, month by month (Mantel-Haenszel)."""
    months = defaultdict(list)
    for d in days:
        months[(d.year, d.month)].append(d)
    seen = expected = spread = 0.0
    for m in months.values():
        n = len(m)
        if n > 1:
            i, j = sum(d in a for d in m), sum(d in b for d in m)
            seen += sum(d in a and d in b for d in m)
            expected += i * j / n
            spread += i * j * (n - i) * (n - j) / (n * n * (n - 1))
    return (seen - expected) / math.sqrt(spread) if spread else 0.0


def _times(p: float, q: float) -> str:
    more, less = max(p, q), min(p, q)
    if not less:
        return "only then" if p > q else "never"
    r = more / less
    return f"{r:.0f}×" if r >= 3 else f"{r:.1f}×"


def links(found: list[dict], logged: set[dt.date], today: dt.date, later: int = 0) -> list[dict]:
    """Pairs from different sides of your life that come together, or avoid each other, on the same day
    (later=0) or the day after (later=1). The strongest first."""
    out, step = {}, dt.timedelta(days=later)
    for a in found:
        for b in found:
            if a["domain"] == b["domain"]:
                continue
            since, then = max(min(a["days"]), min(b["days"])), {d - step for d in b["days"]}
            days = [d for d in logged if since <= d <= today and d + step in logged]
            on, off = [d for d in days if d in a["days"]], [d for d in days if d not in a["days"]]
            if min(len(on), len(off)) < SIDE:
                continue
            p, q = sum(d in then for d in on) / len(on), sum(d in then for d in off) / len(off)
            far = _far(a["days"], then, days)
            if abs(far) < SURE or abs(p - q) < GAP or (p > q) != (far > 0) or p * len(on) + q * len(off) < 5:
                continue
            key = (a["name"], b["name"]) if later else tuple(sorted((a["name"], b["name"])))
            if key in out and out[key]["_gap"] >= abs(p - q):
                continue                                    # the same pair the other way round: keep the clearer one
            out[key] = {"a": a, "b": b, "on": round(100 * p), "off": round(100 * q), "days": len(on), "more": p > q,
                        "times": _times(p, q) + (" more" if p > q else " less") * (q > 0 and p > 0), "_gap": abs(p - q), "_far": abs(far)}
    return sorted(out.values(), key=lambda x: -x["_far"])


def places(bundle: dict | None, found: list[dict], where, logged: set[dt.date], today: dt.date) -> dict:
    """The same life in different places: days a week of everything, the films' ratings, sleep, energy, life."""
    home = defaultdict(list)
    for d in sorted(logged):
        if d <= today and (city := where(d.isoformat())["city"]):
            home[city].append(d)
    cities = [c for c in home if len(home[c]) >= STAY]
    if len(cities) < 2:
        return {"cities": [], "rows": []}
    rows = []

    def add(e: dict, values: list, text, top: float):
        if sum(v is not None for v in values) < 2:
            return
        seen = [v for v in values if v is not None]
        rows.append({**e, "values": [{"text": "–" if v is None else text(v), "width": f"{100 * (v or 0) / top:.0f}%",
                                      "best": v is not None and v == max(seen) and v > min(seen)} for v in values],
                     "_gap": (max(seen) - min(seen)) / (max(seen) or 1), "_values": values})
    for e in found:
        values = []
        for c in cities:
            days = [d for d in home[c] if d >= min(e["days"])]          # not from before you began it
            values.append(7 * sum(d in e["days"] for d in days) / len(days) if len(days) >= STAY else None)
        if max((v for v in values if v is not None), default=0) >= 0.3:
            add(e, values, lambda v: f"{v:.1f}", 7)
    rows.sort(key=lambda r: -r["_gap"])
    habits, seen_in = len(rows), lambda d: where(d.isoformat())["city"]            # noqa: E731
    by_city = defaultdict(list)
    for d, some in films(bundle, today).items():
        by_city[seen_in(d)] += [f["rating"] for f in some if f["rating"]]
    icon = lambda name, emoji: {"id": "", "name": name, "colour": C["muted"], "slug": "", "category": "", "icon_kind": "emoji",   # noqa: E731
                                "icon": emoji}
    average = lambda some, least: mean(some) if len(some) >= least else None               # noqa: E731
    add(icon("Film ratings", "⭐"), [average(by_city[c], 5) for c in cities], lambda v: f"{v:.1f}★", 5)
    slept = defaultdict(list)
    for d, n in _nights(bundle).items():
        if START <= d <= today:
            slept[seen_in(d)].append(n["hours"])
    add(icon("Sleep", "🌙"), [average(slept[c], 3) for c in cities], length, 10)
    phone = defaultdict(list)
    for d, h in phone_hours(bundle).items():
        phone[seen_in(d)].append(h)
    add(icon("Screen time", "📱"), [average(phone[c], 7) for c in cities], length, 8)
    for label, emoji, name in (("Morning energy", "⚡", "Morning Energy"), ("Life", "🙂", "Satisfaction"), ("Work", "💼", "Work Satisfaction")):
        rated = defaultdict(list)
        for d, v in _rated(bundle, name).items():
            rated[seen_in(d)].append(v)
        add(icon(label, emoji), [average(rated[c], 3) for c in cities], lambda v: f"{v:.0f}", 100)
    return {"cities": [{"name": c, "days": len(home[c])} for c in cities], "rows": rows, "_habits": habits}


def _rated(bundle: dict | None, name: str) -> dict[dt.date, float]:
    out = {}
    for r in _rows(bundle, "Daily Check-In"):
        p = r.get("properties", {}) or {}
        d, v = _date_of(_get(p, "Date")) or _date_of(r.get("title")), _number(_get(p, name))
        if d and v is not None:
            out[d] = v
    return out


def less_phone(bundle: dict | None) -> list[dict]:
    """The days with less screen time than your middle one, as something a day can have in it."""
    hours = phone_hours(bundle)
    if len(hours) < 2 * RATED:
        return []
    half = median(hours.values())
    return [{"id": "", "name": f"Under {length(half)} of screen", "colour": PHONE, "slug": "", "category": "", "icon_kind": "emoji", "icon": "📱",
             "domain": "Screen time", "days": {d for d, h in hours.items() if h < half}, "known": set(hours)}]


def feel(bundle: dict | None, found: list[dict], logged: set[dt.date]) -> list[dict]:
    """How the days felt with something in them against the others: the biggest differences first."""
    out = []
    for label, name in (("Life", "Satisfaction"), ("Work", "Work Satisfaction"), ("Evening energy", "Evening Energy")):
        rated = {d: v for d, v in _rated(bundle, name).items() if d in logged}
        for e in [*found, *less_phone(bundle)]:
            known = [(d in e["days"], v) for d, v in rated.items() if d in e.get("known", rated)]
            on, off = [v for with_, v in known if with_], [v for with_, v in known if not with_]
            if min(len(on), len(off)) < RATED:
                continue
            noise = math.sqrt(variance(on) / len(on) + variance(off) / len(off))
            if abs(mean(on) - mean(off)) > max(8, 2 * noise):
                out.append({"a": e, "label": label, "on": round(mean(on)), "off": round(mean(off)), "days": len(on),
                            "more": mean(on) > mean(off), "times": f"{mean(on) - mean(off):+.0f}", "_gap": abs(mean(on) - mean(off))})
    return sorted(out, key=lambda x: -x["_gap"])


# ── the year, side by side ─────────────────────────────────────────────────

def _shade(colour: str, share: float) -> str:
    """The colour on the card's background, stronger for more."""
    if share <= 0:
        return C["line"]
    k = 0.3 + 0.7 * min(1.0, share)
    mix = [round(int(colour[i:i + 2], 16) * k + int(C["box"][i:i + 2], 16) * (1 - k)) for i in (1, 3, 5)]
    return "#" + "".join(f"{x:02x}" for x in mix)


def _place(where, day: dt.date) -> str:
    w = where(day.isoformat())
    return w["city"] or w["why"].removeprefix("from ") or w["label"]        # several cities: the trip's name


def year(bundle: dict | None, found: list[dict], where, logged: set[dt.date], today: dt.date) -> dict:
    """One column a week, one line for each side of your life. A week with nothing logged stays empty."""
    first = min([min(e["days"]) for e in found] + sorted(logged)[:1], default=None)
    if first is None:
        return {"weeks": [], "places": [], "lanes": []}
    first = max(first, START, today - dt.timedelta(weeks=60))
    mondays, d = [], first - dt.timedelta(days=first.weekday())
    while d <= today:
        mondays.append(d)
        d += dt.timedelta(days=7)
    span = lambda m: [m + dt.timedelta(days=i) for i in range(7) if m + dt.timedelta(days=i) <= today]        # noqa: E731

    stays, colours = [], {}
    for m in mondays:
        name = Counter(p for x in span(m) if (p := _place(where, x))).most_common(1)
        name = name[0][0] if name else ""
        if name and name not in colours:
            colours[name] = PLACES[len(colours) % len(PLACES)]
        if stays and stays[-1]["name"] == name:
            stays[-1]["weeks"] += 1
        else:
            stays.append({"name": name, "colour": colours.get(name, "transparent"), "weeks": 1})
    known = [any(x in logged for x in span(m)) for m in mondays]

    def lane(label: str, colour: str, values: list, top: float, floor: float = 0.0):
        if any(values):
            lanes.append({"label": label, "colour": colour, "cells": [
                {"iso": m.isoformat(), "colour": _shade(colour, (v - floor) / (top - floor) if v > floor else 0.01) if v
                 else C["line"] if known[i] and v == 0 else "transparent"} for i, (m, v) in enumerate(zip(mondays, values))]})
    lanes: list[dict] = []
    by_domain = defaultdict(set)
    colour_of = {}
    film_like = re.compile(r"\b(movie|film|cinema)")
    for e in found:
        side = "Films" if film_like.search(e["name"].lower()) else e["domain"]
        by_domain[side] |= e["days"]
        colour_of.setdefault(side, C["amber"] if side == "Films" else e["colour"])
    for side, days in by_domain.items():
        counts = [sum(x in days for x in span(m)) for m in mondays]
        lane(side, colour_of[side], counts, max(2, min(5, max(counts))))
    for label, colour, values, top, floor in (("Sleep", "#5b83d8", {d: n["hours"] for d, n in _nights(bundle).items()}, 9, 4),
                                              ("Screen time", PHONE, phone_hours(bundle), 6, 0),
                                              ("Energy", "#d8d36a", _rated(bundle, "Morning Energy"), 100, 0),
                                              ("Life", C["green"], _rated(bundle, "Satisfaction"), 100, 0),
                                              ("Work days", C["teal"], _rated(bundle, "Work Satisfaction"), 100, 0)):
        lane(label, colour, [mean(got) if (got := [values[x] for x in span(m) if x in values]) else None for m in mondays], top, floor)
    weeks = [{"iso": m.isoformat(), "label": f"{m:%b}" if m.day <= 7 else ""} for m in mondays]
    return {"weeks": weeks, "places": stays, "lanes": lanes}


def week(bundle: dict | None, found: list[dict], where, logged: set[dt.date], iso: str, today: dt.date) -> dict:
    """What one week held."""
    monday = dt.date.fromisoformat(iso)
    days = [monday + dt.timedelta(days=i) for i in range(7) if monday + dt.timedelta(days=i) <= today]
    seen = list(dict.fromkeys(p for d in days if (p := _place(where, d))))
    did = [{**e, "n": n} for e in found if (n := sum(d in e["days"] for d in days))]
    did.sort(key=lambda e: -e["n"])
    film = films(bundle, today)
    some = lambda values: [values[d] for d in days if d in values]                          # noqa: E731
    facts = [f"{f['title']}" + (f" {f['rating']:g}★" if f["rating"] else "") for d in days for f in film.get(d, [])]
    numbers = []
    if hours := some({d: n["hours"] for d, n in _nights(bundle).items()}):
        numbers.append(f"slept {length(mean(hours))}")
    if phone := some(phone_hours(bundle)):
        numbers.append(f"screen time {length(mean(phone))}")
    for label, name in (("life", "Satisfaction"), ("work", "Work Satisfaction"), ("morning energy", "Morning Energy")):
        if got := some(_rated(bundle, name)):
            numbers.append(f"{label} {mean(got):.0f}")
    known = sum(d in logged for d in days)
    end = days[-1]
    return {"title": f"{monday.day}" + (f" {monday:%b}" if monday.month != end.month else "") + f" – {_short(end)}",
            "place": ", ".join(seen), "known": f"{known} of {len(days)} days logged", "did": did, "films": facts,
            "numbers": " · ".join(numbers)}


DAYS = 28                 # the days side by side: as many as iOS keeps of the screen time


def day_by_day(bundle: dict | None, found: list[dict], where, logged: set[dt.date], today: dt.date) -> dict:
    """The last four weeks, a column a day: where you were, screen time, sleep, what kind of day, and each habit."""
    days = [today - dt.timedelta(days=DAYS - 1 - i) for i in range(DAYS)]
    phone, nights = phone_hours(bundle), _nights(bundle)
    kinds = {}
    for r in _rows(bundle, "Daily Check-In"):
        p = r.get("properties", {}) or {}
        if (d := _date_of(_get(p, "Date")) or _date_of(r.get("title"))) in days:
            kinds[d] = day_types(p)
    stays = []
    for d in days:
        name = _place(where, d)
        if stays and stays[-1]["name"] == name:
            stays[-1]["days"] += 1
        else:
            stays.append({"name": name, "days": 1})
    colours = {name: PLACES[i % len(PLACES)] for i, name in enumerate(dict.fromkeys(s["name"] for s in stays if s["name"]))}
    stays = [{**s, "colour": colours.get(s["name"], "transparent")} for s in stays]

    def bars(label: str, colour: str, values: dict) -> dict:
        top = max((values[d] for d in days if d in values), default=1)
        return {"label": label, "colour": colour, "cells": [
            {"iso": d.isoformat(), "height": f"{100 * values[d] / top:.0f}%" if d in values else "0%",
             "tip": f"{d:%a} {_short(d)}: " + (length(values[d]) if d in values else "nothing yet" if d == today else "not logged")} for d in days]}
    lanes = [x for x in (bars("Screen time", PHONE, phone), bars("Slept", "#5b83d8", {d: n["hours"] for d, n in nights.items()}))
             if any(c["height"] != "0%" for c in x["cells"])]

    def squares(label: str, colour_of, words) -> dict:
        return {"label": label, "cells": [{"iso": d.isoformat(), "colour": colour_of(d) or (C["line"] if d in logged else "transparent"),
                                           "tip": f"{d:%a} {_short(d)}: {words(d)}"} for d in days]}
    rows = []
    if any(kinds.values()):
        rows.append(squares("Day type", lambda d: TYPE_COLOUR[kinds[d][0]] if kinds.get(d) else "", lambda d: ", ".join(kinds.get(d) or ["not said"])))
    mine = sorted((e for e in found if any(d in e["days"] for d in days)), key=lambda e: -sum(d in e["days"] for d in days))
    for e in mine[:12]:
        rows.append(squares(e["name"], lambda d, e=e: e["colour"] if d in e["days"] else "",
                            lambda d, e=e: e["name"] if d in e["days"] else "no" if d in logged else "not logged"))
    return {"heads": [{"iso": d.isoformat(), "number": str(d.day), "weekend": d.weekday() >= 5} for d in days], "places": stays, "bars": lanes, "rows": rows}


def extremes(bundle: dict | None, found: list[dict], where, logged: set[dt.date], today: dt.date, top: int = 4) -> dict:
    """The days with the least and the most screen time of the last four weeks, and what was in them."""
    hours = {d: h for d, h in phone_hours(bundle).items() if (today - d).days < DAYS}
    if len(hours) < 3 * top:
        return {"light": [], "heavy": []}
    order = sorted(hours, key=hours.get)

    def one(d: dt.date) -> dict:
        return {"iso": d.isoformat(), "date": f"{d:%a} {_short(d)}", "value": length(hours[d]), "place": _place(where, d),
                "did": [e for e in found if d in e["days"]], "logged": d in logged}
    return {"light": [one(d) for d in order[:top]], "heavy": [one(d) for d in reversed(order[-top:])]}


def highlights(same: list[dict], after: list[dict], place: dict, sleep: list[dict], phone: int | None = None) -> list[dict]:
    """The clearest finding of each kind, as one number and a line."""
    out = []

    def link(x: dict | None, when: str):
        if x:
            size, _, word = x["times"].partition(" ") if "×" in x["times"] else (f"{x['on']}%", "", "")
            out.append({"value": size, "head": f"{word} often" if word else f"instead of {x['off']}%", "colour": x["b"]["colour"],
                        "text": f"{x['b']['name']}, {when} {x['a']['name']}"})
    link(next((x for x in same if x["more"]), None), "on days with")
    link(next((x for x in same if not x["more"]), None), "on days with")
    row = next((r for r in place["rows"][:place.get("_habits", 0)] if min(v for v in r["_values"] if v is not None) > 0), None)
    if row:
        values = [(v, c["name"]) for v, c in zip(row["_values"], place["cities"]) if v is not None]
        hi, lo = max(values), min(values)
        out.append({"value": _times(hi[0], lo[0]), "head": "more often", "colour": row["colour"], "text": f"{row['name']}, in {hi[1]} than in {lo[1]}"})
    if sleep:
        e = sleep[0]
        kind = "bed" if e["bed"]["text"] not in ("", "same") else "slept"
        size, word = e[kind]["text"].rsplit(" ", 1)
        out.append({"value": size, "head": f"{word} asleep" if kind == "bed" else f"{word} sleep", "colour": "#5b83d8",
                    "text": f"after a day with {e['name']}"})
    if phone:
        out.append({"value": f"{phone}%", "head": "of your waking hours", "colour": PHONE, "text": "on the phone, last 4 weeks"})
    if len(out) < 4:
        link(after[0] if after else None, "the day after")
    return out


def analyze(bundle: dict | None, faces: list[dict], where, sleep: list[dict], today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    cache: dict[str, dict] = {}

    def at(iso: str) -> dict:
        if iso not in cache:
            cache[iso] = where(iso)
        return cache[iso]
    logged = {d for d in logged_days(bundle) if d and START <= d <= today}
    found = events(bundle, faces, today)
    same, after = links(found, logged, today), links(found, logged, today, 1)
    place = places(bundle, found, at, logged, today)
    return {"same": same, "after": after, "places": place, "feel": feel(bundle, found, logged), "rated": len(_rated(bundle, "Satisfaction")),
            "year": year(bundle, found, at, logged, today), "highlights": highlights(same, after, place, sleep, awake(bundle, today)),
            "days": day_by_day(bundle, found, at, logged, today), "extremes": extremes(bundle, found, at, logged, today),
            "week": lambda iso: week(bundle, found, at, logged, iso, today)}
