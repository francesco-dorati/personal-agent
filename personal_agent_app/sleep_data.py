"""Sleep: from the Daily Check-In rows to the Sleep and Analysis views of Tracking. Pure Python, no Reflex.

A night belongs to the day you woke up. The watch fills in when you fell asleep and the stages; a night
you typed yourself has only its hours and wake-up time, so when it began is worked out from them.
"""
from __future__ import annotations

import datetime as dt
import math
from collections import defaultdict
from statistics import mean, median, pstdev

from .theme import C
from .habits_data import _date_of, _get, _names, _norm, _number, _short, _since, _time_of, is_logged

NIGHTS = 14
USUAL = 3                 # with fewer nights than this there is no "usual"
# Told apart with any colour vision on the card's background (checked), and always named beside the bar.
STAGES = [("deep", "Deep", "#2aa592"), ("core", "Core", "#5b83d8"), ("rem", "REM", "#cf6f8c"), ("awake", "Awake", "#bd9030")]
VITALS = [("Sleep quality", "quality", ""), ("Resting heart rate", "resting heart", " bpm"), ("HRV", "HRV", " ms"),
          ("Breathing rate", "breaths", "/min")]


def length(hours: float) -> str:
    """7.35 → '7h21', 0.5 → '30m'."""
    minutes = round(hours * 60)
    return f"{minutes // 60}h{minutes % 60:02d}" if minutes >= 60 else f"{minutes}m"


def clock(hour: float) -> str:
    minutes = round(hour * 60) % 1440
    return f"{minutes // 60}:{minutes % 60:02d}"


def _nights(bundle: dict | None) -> dict[dt.date, dict]:
    out = {}
    for r in ((bundle or {}).get("rows", {}) or {}).get("Daily Check-In", []) or []:
        p = r.get("properties", {}) or {}
        day, hours = _date_of(_get(p, "Date")) or _date_of(r.get("title")), _number(_get(p, "Sleep hours"))
        if day is None or not hours:
            continue
        woke, fell = _number(_get(p, "Wake-up time", "Wakeup Time")), _number(_get(p, "Fell asleep"))
        night = {"day": day, "hours": hours, "woke": woke, "fell": fell, "guess": fell is None, "stages": [],
                 "vitals": [{"value": f"{v:g}{unit}", "label": label} for name, label, unit in VITALS
                            if (v := _number(_get(p, name))) is not None]}
        if woke is not None:
            if fell is None:
                night["fell"] = fell = (woke - hours) % 24
            span = (woke - fell) % 24
            night["from"], night["to"] = (fell - 12) % 24, (fell - 12) % 24 + span      # hours after noon
            deep, rem, awake = (_number(_get(p, n)) for n in ("Deep sleep", "REM sleep", "Time awake"))
            if deep is not None and rem is not None:
                core = span * 60 - deep - rem - (awake or 0)
                parts = {"deep": deep, "core": core, "rem": rem, "awake": awake or 0}
                if core >= 0:                       # the times were changed by hand: the stages no longer fit
                    night["stages"] = [{"label": label, "colour": colour, "value": length(parts[key] / 60), "hours": round(parts[key] / 60, 2),
                                        "share": f"{100 * parts[key] / (span * 60):.1f}%"}
                                       for key, label, colour in STAGES if parts[key] >= 1]
        out[day] = night
    return out


def _middle(nights: list[dict], end: str) -> str:
    return clock(mean(n[end] for n in nights) + 12)


def view(bundle: dict | None, iso: str, today: dt.date | None = None) -> dict:
    """The night that ended on `iso`, and the two weeks up to it."""
    today = today or dt.date.today()
    try:
        chosen = dt.date.fromisoformat(iso)
    except ValueError:
        chosen = today
    nights = _nights(bundle)
    last = max(chosen, min(today, chosen + dt.timedelta(days=NIGHTS // 2)))      # a past day has nights on both sides
    days = [last - dt.timedelta(days=NIGHTS - 1 - i) for i in range(NIGHTS)]
    seen = [nights[d] for d in days if d in nights]
    placed = [n for n in seen if "from" in n]
    out = {"any": bool(nights), "has": chosen in nights, "columns": [], "ticks": [],
           "title": "Last night" if chosen == today else f"Night to {chosen:%a} {_short(chosen)}",
           "hours": "", "times": "", "stages": [], "vitals": []}

    if chosen in nights:
        n = nights[chosen]
        out.update(hours=length(n["hours"]), stages=n["stages"], vitals=n["vitals"],
                   times="" if n["woke"] is None else f"{clock(n['fell'])} → {clock(n['woke'])}")

    if placed:
        top = math.floor(min(n["from"] for n in placed) / 2) * 2
        bottom = math.ceil(max(n["to"] for n in placed) / 2) * 2
        tall = bottom - top
        step = 2 if tall <= 10 else 4
        out["ticks"] = [{"label": f"{(h + 12) % 24:02d}", "top": f"{100 * (h - top) / tall:.1f}%"}
                        for h in range(top, bottom + 1, step)]
    for d in days:
        n = nights.get(d)
        col = {"iso": d.isoformat(), "letter": f"{d:%a}"[:1], "number": str(d.day), "shown": False, "guess": False,
               "top": "0%", "height": "0%", "level": "0%", "chosen": d == chosen, "tip": f"{d:%a} {_short(d)}: nothing logged"}
        if n:
            col.update(tip=f"{d:%a} {_short(d)}: {length(n['hours'])}", level=f"{min(100, 10 * n['hours']):.0f}%")
            if "from" in n:
                col.update(shown=True, guess=n["guess"], top=f"{100 * (n['from'] - top) / tall:.1f}%",
                           height=f"{100 * (n['to'] - n['from']) / tall:.1f}%")
                col["tip"] += f", {'about ' if n['guess'] else ''}{clock(n['fell'])} → {clock(n['woke'])}"
            else:
                col["tip"] += ", no times"
        out["columns"].append(col)
    return out


BLUES = ["#31446b", "#3d5991", "#4a6fb6", "#5f89e0", "#9bb9f5"]       # under 5 hours, 5, 6, 7, 8 or more


def calendar(bundle: dict | None, today: dt.date | None = None) -> list[dict]:
    """Every night as a square, week by week like the habits' calendar, darker for shorter."""
    today, nights = today or dt.date.today(), _nights(bundle)
    first = min((d for d in nights if d <= today), default=None)
    if first is None:
        return []
    first = max(first, today - dt.timedelta(weeks=52))
    weeks, d = [], first - dt.timedelta(days=first.weekday())
    while d <= today:
        cells = []
        for day in (d + dt.timedelta(days=i) for i in range(7)):
            n = nights.get(day)
            times = f", {clock(n['fell'])} → {clock(n['woke'])}" if n and n["woke"] is not None else ""
            cells.append({"blank": not first <= day <= today, "iso": day.isoformat(), "date": f"{day:%a} {_short(day)}",
                          "colour": BLUES[max(0, min(4, int(n["hours"]) - 4))] if n else C["line"],
                          "count": length(n["hours"]) + times if n else "nothing logged"})
        weeks.append({"label": f"{d:%b}" if d.day <= 7 or not weeks else "", "cells": cells})
        d += dt.timedelta(days=7)
    if len(weeks) > 1 and weeks[0]["label"] and weeks[1]["label"]:
        weeks[0]["label"] = ""
    return weeks


# ── what sleep goes with (Analysis) ──────────────────────────────────

ENOUGH = 5                # nights needed on each side before two groups are compared
MATTERS = 20              # minutes: smaller differences aren't shown
SMALL_HOURS = 6           # a habit logged before 6:00 belongs to the evening that was ending
WEEKS = 12


def evenings(bundle: dict | None) -> dict[dt.date, set[str]]:
    """{the day you woke up: the habits logged the day before}, by habit name (normalised)."""
    out: dict[dt.date, set[str]] = defaultdict(set)
    for r in ((bundle or {}).get("rows", {}) or {}).get("Habits Log", []) or []:
        p = r.get("properties", {}) or {}
        raw = _get(p, "Date")
        day, value = _date_of(raw), _number(_get(p, "Value"))
        if day is None or value == 0:
            continue
        time = _time_of(raw.get("start") if isinstance(raw, dict) else str(raw))
        early = bool(time) and int(time[:2]) < SMALL_HOURS
        for name in _names(_get(p, "Habit")) or [r.get("title") or ""]:
            out[day if early else day + dt.timedelta(days=1)].add(_norm(name))
    return out


def _logged(bundle: dict | None) -> set[dt.date]:
    return {_date_of(_get(r.get("properties", {}) or {}, "Date")) for r in
            ((bundle or {}).get("rows", {}) or {}).get("Daily Check-In", []) or [] if is_logged(r.get("properties", {}) or {})}


def _shift(minutes: float | None, more: str, less: str, top: float) -> dict:
    """One bar of 'what goes with it': to the right for more, to the left for less."""
    if minutes is None or abs(minutes) < 5:
        return {"text": "" if minutes is None else "same", "left": "0%", "right": "0%"}
    width = f"{min(100, 100 * abs(minutes) / top):.0f}%"
    return {"text": f"{length(abs(minutes) / 60)} {more if minutes > 0 else less}",
            "left": width if minutes < 0 else "0%", "right": width if minutes > 0 else "0%"}


def effects(bundle: dict | None, faces: list[dict]) -> list[dict]:
    """For each habit: the nights after a day with it against the other nights. The biggest first."""
    nights, before, logged = _nights(bundle), evenings(bundle), _logged(bundle)
    found = []
    for face in faces:
        with_ = [n for d, n in nights.items() if _norm(face["name"]) in before.get(d, ())]
        without = [n for d, n in nights.items() if _norm(face["name"]) not in before.get(d, ())
                   and d - dt.timedelta(days=1) in logged]          # a day not logged is unknown, not "without"
        if min(len(with_), len(without)) < ENOUGH:
            continue
        longer = 60 * (mean(n["hours"] for n in with_) - mean(n["hours"] for n in without))
        a, b = ([n["from"] for n in side if "from" in n] for side in (with_, without))
        later = 60 * (mean(a) - mean(b)) if min(len(a), len(b)) >= ENOUGH else None
        size = max(abs(longer), abs(later or 0))
        if size >= MATTERS:
            found.append({**face, "nights": len(with_), "_later": later, "_longer": longer, "_size": size})
    found.sort(key=lambda x: -x["_size"])
    top = max((x["_size"] for x in found), default=1)
    return [{**{k: v for k, v in x.items() if not k.startswith("_")},
             "bed": _shift(x["_later"], "later", "earlier", top), "slept": _shift(x["_longer"], "longer", "shorter", top)}
            for x in found]


def _day_after(bundle: dict, nights: dict) -> dict:
    """The days after your longer nights against the days after the shorter ones."""
    out = {"title": "", "longer": "", "shorter": "", "data": []}
    if len(nights) < 2 * ENOUGH:
        return out
    split = median(n["hours"] for n in nights.values())
    values: dict[str, tuple[list, list]] = {k: ([], []) for k in ("Morning energy", "Evening energy", "Work", "Life")}
    for r in bundle["rows"].get("Daily Check-In", []) or []:
        p = r.get("properties", {}) or {}
        n = nights.get(_date_of(_get(p, "Date")) or _date_of(r.get("title")))
        for label, sides in values.items():
            v = _number(_get(p, {"Work": "Work Satisfaction", "Life": "Satisfaction"}.get(label, label)))
            if n and v is not None:
                sides[0 if n["hours"] >= split else 1].append(v)
    out.update(longer=f"{length(split)} or more", shorter="Shorter nights",
               data=[{"label": k, "long": round(mean(a)), "short": round(mean(b))}
                     for k, (a, b) in values.items() if min(len(a), len(b)) >= ENOUGH])
    return out


def insights(bundle: dict | None, faces: list[dict], city_of=None, today: dt.date | None = None) -> dict:
    """Everything about sleep that isn't one night: the Analysis view's numbers and charts. faces: your habits (habits_data.face);
    city_of: a day → the city you were in ("" if unknown)."""
    today = today or dt.date.today()
    nights = {d: n for d, n in _nights(bundle).items() if d <= today}
    out = {"subtitle": "", "numbers": [], "effects": [], "after": {"longer": "", "shorter": "", "data": []},
           "weekdays": [], "weeks": [], "stages": [], "places": []}
    if not nights:
        return out
    hours = [n["hours"] for n in nights.values()]
    placed = [n for n in nights.values() if "from" in n]
    out["subtitle"] = f"{len(nights)} night{'s' if len(nights) != 1 else ''} since {_since(min(nights), today)}"
    out["numbers"] = [{"value": length(mean(hours)), "label": "average, all nights"}]
    if len(placed) >= USUAL:
        out["numbers"] += [{"value": _middle(placed, "from"), "label": "usually asleep"},
                           {"value": _middle(placed, "to"), "label": "usually up"},
                           {"value": f"± {length(pstdev(n['from'] for n in placed))}", "label": "bedtime moves by"}]
    out["numbers"].append({"value": f"{sum(h < 7 for h in hours)} of {len(hours)}", "label": "under 7 hours"})
    out["effects"] = effects(bundle, faces)
    out["after"] = _day_after(bundle, nights)

    by_day = [[n["hours"] for d, n in nights.items() if d.weekday() == i] for i in range(7)]
    if min(map(len, by_day)) >= USUAL:                  # with one or two nights each, a weekday says nothing
        out["weekdays"] = [{"day": label, "hours": round(mean(mine), 1)}
                           for label, mine in zip("Mon Tue Wed Thu Fri Sat Sun".split(), by_day)]
    monday = today - dt.timedelta(days=today.weekday())
    for w in range(WEEKS - 1, -1, -1):
        start = monday - dt.timedelta(weeks=w)
        mine = [n["hours"] for d, n in nights.items() if start <= d < start + dt.timedelta(days=7)]
        if mine or out["weeks"]:
            out["weeks"].append({"week": _short(start), "hours": round(mean(mine), 1) if mine else None})
    if sum(1 for w in out["weeks"] if w["hours"]) < 3:
        out["weeks"] = []

    staged = [(d, n) for d, n in sorted(nights.items()) if n["stages"]][-NIGHTS:]
    if len(staged) >= USUAL:
        out["stages"] = [{"day": _short(d), **{x["label"]: x["hours"] for x in n["stages"]}} for d, n in staged]

    if city_of:
        by_city: dict[str, list[float]] = defaultdict(list)
        for d, n in nights.items():
            if city := city_of(d.isoformat()):
                by_city[city].append(n["hours"])
        rows = sorted(((c, v) for c, v in by_city.items() if len(v) >= USUAL), key=lambda x: -mean(x[1]))
        if len(rows) >= 2:
            out["places"] = [{"value": length(mean(v)), "label": f"{c} · {len(v)} nights"} for c, v in rows[:6]]
    return out


def after_habit(rows: list[dict], name: str) -> list[dict]:
    """For a habit's own numbers on Tracking: what its nights are like, if there's enough to say."""
    row = next((x for x in rows if x["name"] == name), None)
    if not row:
        return []
    kind = "bed" if row["bed"]["text"] not in ("", "same") else "slept"
    return [{"value": row[kind]["text"], "label": "asleep, the night after" if kind == "bed" else "sleep, the night after"}]
