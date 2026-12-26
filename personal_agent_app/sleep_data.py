"""Sleep: from the Daily Check-In rows to the Sleep card on Tracking. Pure Python, no Reflex.

A night belongs to the day you woke up. The watch fills in when you fell asleep and the stages; a night
you typed yourself has only its hours and wake-up time, so when it began is worked out from them.
"""
from __future__ import annotations

import datetime as dt
import math
from statistics import mean

from .habits_data import _date_of, _get, _number, _short

NIGHTS = 14
USUAL = 3                 # with fewer other nights than this there is no "usual" to compare with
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
                    night["stages"] = [{"label": label, "colour": colour, "value": length(parts[key] / 60),
                                        "share": f"{100 * parts[key] / (span * 60):.1f}%"}
                                       for key, label, colour in STAGES if parts[key] >= 1]
        out[day] = night
    return out


def _middle(hours: list[float]) -> float:
    return mean(hours) + 12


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
    out = {"any": bool(nights), "has": chosen in nights, "columns": [], "ticks": [], "averages": [],
           "title": "Last night" if chosen == today else f"Night to {chosen:%a} {_short(chosen)}",
           "hours": "", "times": "", "versus": "", "stages": [], "vitals": []}

    if chosen in nights:
        n = nights[chosen]
        out.update(hours=length(n["hours"]), stages=n["stages"], vitals=n["vitals"],
                   times="" if n["woke"] is None else f"{clock(n['fell'])} → {clock(n['woke'])}")
        others = [x["hours"] for x in seen if x["day"] != chosen]
        if len(others) >= USUAL:
            gap = n["hours"] - mean(others)
            out["versus"] = ("about your average" if abs(gap) < 0.25
                             else f"{length(abs(gap))} {'more' if gap > 0 else 'less'} than your average")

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
               "top": "0%", "height": "0%", "chosen": d == chosen, "tip": f"{d:%a} {_short(d)}: nothing logged"}
        if n:
            col["tip"] = f"{d:%a} {_short(d)}: {length(n['hours'])}"
            if "from" in n:
                col.update(shown=True, guess=n["guess"], top=f"{100 * (n['from'] - top) / tall:.1f}%",
                           height=f"{100 * (n['to'] - n['from']) / tall:.1f}%")
                col["tip"] += f", {'about ' if n['guess'] else ''}{clock(n['fell'])} → {clock(n['woke'])}"
            else:
                col["tip"] += ", no times"
        out["columns"].append(col)
    if len(seen) >= USUAL:
        out["averages"].append({"label": f"average of {len(seen)} nights", "value": length(mean(n["hours"] for n in seen))})
    if len(placed) >= USUAL:
        out["averages"] += [{"label": "usually asleep", "value": clock(_middle([n["from"] for n in placed]))},
                            {"label": "usually up", "value": clock(_middle([n["to"] for n in placed]))}]
    return out
