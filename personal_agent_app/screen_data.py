"""Screen time: from the Daily Check-In rows to the Screen time view of Tracking. Pure Python, no Reflex.

The server's screen.py fills "Screen time" (minutes) and "Screen time apps" (one line an app:
`48m Instagram (Social)`). A day's total comes the morning after: today has none yet.
An app has one category everywhere: the one it has on its newest day, which is what you correct.
"""
from __future__ import annotations

import datetime as dt
import math
import re
from collections import defaultdict
from statistics import mean, median, variance

from .habits_data import START, _date_of, _get, _number, _parse, _short, day_types, logged_days
from .sleep_data import ENOUGH, NIGHTS, _nights, _shift, length
from .theme import C

COLOUR = C["orange"]
# The order is the one of the stacked bars: neighbours stay apart with any colour vision (checked on the card).
CATEGORIES = [("Social", "#cf6f8c"), ("Entertainment", "#bd9030"), ("Messages", "#2aa592"), ("Games", "#d95926"), ("Web", "#5b83d8"),
              ("Work & study", "#4f9a3f"), ("Everyday", "#99938a"), ("Other", "#6d6963")]
COLOURS = dict(CATEGORIES)
WEEKS = 12
RECENT = 28               # days of "most used"
MATTERS = 15              # minutes: smaller differences aren't shown
LINE = re.compile(r"(\d+)m (.+) \(([^()]+)\)")


def _days(bundle: dict | None) -> dict[dt.date, dict]:
    """{day: {minutes, apps: [(name, category, minutes)]}}"""
    out, category = {}, {}
    for r in ((bundle or {}).get("rows", {}) or {}).get("Daily Check-In", []) or []:
        p = r.get("properties", {}) or {}
        day, total = _date_of(_get(p, "Date")) or _date_of(r.get("title")), _number(_get(p, "Screen time"))
        if day is None or not total:
            continue
        found = [LINE.fullmatch(x.strip()) for x in str(_get(p, "Screen time apps") or "").split("\n")]
        out[day] = {"minutes": total, "apps": [(m[2], m[3] if m[3] in COLOURS else "Other", int(m[1])) for m in found if m and m[2] != "the rest"]}
    for day in sorted(out):
        category.update({name: kind for name, kind, _ in out[day]["apps"]})
    for d in out.values():
        d["apps"] = [(name, category[name], n) for name, _, n in d["apps"]]
    return out


def _by_category(days: list[dict]) -> dict[str, float]:
    out = defaultdict(float)
    for d in days:
        for _, kind, minutes in d["apps"]:
            out[kind] += minutes
        short = d["minutes"] - sum(m for _, _, m in d["apps"])      # apps under a minute, or no list at all
        if short >= 1:
            out["Other"] += short
    return out


def _apps(rows: dict[str, tuple[str, float]], top: int) -> list[dict]:
    """The rows of a list of apps, the longest first."""
    some = sorted(rows.items(), key=lambda x: (-x[1][1], x[0]))[:top]
    most = max((m for _, (_, m) in some), default=1)
    return [{"name": name, "category": kind, "colour": COLOURS[kind], "value": length(m / 60), "width": f"{100 * m / most:.0f}%"}
            for name, (kind, m) in some]


def view(bundle: dict | None, iso: str, today: dt.date | None = None) -> dict:
    """The chosen day, and the two weeks around it. Every day shows its own data only."""
    today = today or dt.date.today()
    try:
        chosen = dt.date.fromisoformat(iso)
    except ValueError:
        chosen = today
    days = _days(bundle)
    out = {"any": bool(days), "has": chosen in days, "value": "", "against": "", "note": "", "parts": [], "apps": [], "columns": [],
           "missing": "Arrives tomorrow morning" if chosen == today else "Nothing received for this day",
           "title": f"{chosen:%A} {_short(chosen)}"}
    if chosen in days:
        d = days[chosen]
        out["value"] = length(d["minutes"] / 60)
        before = [x["minutes"] for k, x in days.items() if 0 < (chosen - k).days <= RECENT]
        if len(before) >= ENOUGH:
            gap = d["minutes"] - mean(before)
            out["against"] = "as usual" if abs(gap) < MATTERS else f"{length(abs(gap) / 60)} {'more' if gap > 0 else 'less'} than usual"
        kinds = _by_category([d])
        out["parts"] = [{"label": k, "colour": c, "value": length(kinds[k] / 60), "share": f"{100 * kinds[k] / d['minutes']:.1f}%"}
                        for k, c in CATEGORIES if kinds.get(k, 0) >= 1]
        if kinds:
            out["note"] = f"mostly {max(kinds, key=kinds.get).lower()}"
        out["apps"] = _apps({name: (kind, m) for name, kind, m in d["apps"]}, 8)
    last = max(chosen, min(today, chosen + dt.timedelta(days=NIGHTS // 2)))
    span = [last - dt.timedelta(days=NIGHTS - 1 - i) for i in range(NIGHTS)]
    top = max((days[x]["minutes"] for x in span if x in days), default=1)
    for x in span:
        d = days.get(x)
        out["columns"].append({"iso": x.isoformat(), "letter": f"{x:%a}"[:1], "number": str(x.day), "shown": d is not None,
                               "chosen": x == chosen, "level": f"{100 * d['minutes'] / top:.0f}%" if d else "0%",
                               "tip": f"{x:%a} {_short(x)}: {length(d['minutes'] / 60) if d else 'nothing received'}"})
    return out


def _weeks(days: dict, today: dt.date) -> list[dict]:
    """Hours a day of each category, week by week."""
    monday, out = today - dt.timedelta(days=today.weekday()), []
    for w in range(WEEKS - 1, -1, -1):
        start = monday - dt.timedelta(weeks=w)
        mine = [d for x, d in days.items() if start <= x < start + dt.timedelta(days=7)]
        if mine or out:
            kinds = _by_category(mine)
            out.append({"week": _short(start), **{k: round(kinds[k] / 60 / len(mine), 2) if mine else None
                                                  for k, _ in CATEGORIES if kinds.get(k)}})
    if out and len(out[-1]) == 1:                             # this week has no whole day yet
        out.pop()
    return out if sum(len(w) > 1 for w in out) >= 2 else []


def insights(bundle: dict | None, today: dt.date | None = None) -> dict:
    """What all the days say on their own: that's the Screen time page."""
    today = today or dt.date.today()
    days = {d: x for d, x in _days(bundle).items() if d <= today}
    out = {"numbers": [], "weeks": [], "series": [], "weekdays": [], "most": []}
    if not days:
        return out
    recent = [x for d, x in days.items() if (today - d).days <= RECENT] or list(days.values())
    kinds = _by_category(recent)
    first = max((k for k in kinds if k != "Other"), key=kinds.get, default="Other")
    out["numbers"] = [{"value": length(mean(x["minutes"] for x in recent) / 60), "label": "a day, last 4 weeks"},
                      {"value": length(kinds[first] / len(recent) / 60), "label": f"{first.lower()}, a day"}]
    low, high = min(days, key=lambda d: days[d]["minutes"]), max(days, key=lambda d: days[d]["minutes"])
    if len(days) >= ENOUGH:
        out["numbers"] += [{"value": length(days[x]["minutes"] / 60), "label": f"{word}, {x:%a} {_short(x)}"}
                           for x, word in ((low, "least"), (high, "most"))]
    out["weeks"] = _weeks(days, today)
    out["series"] = [{"name": k, "colour": c} for k, c in CATEGORIES if any(w.get(k) for w in out["weeks"])]
    by_day = [[x["minutes"] / 60 for d, x in days.items() if d.weekday() == i] for i in range(7)]
    if min(map(len, by_day)) >= 3:
        out["weekdays"] = [{"day": label, "hours": round(mean(mine), 1)} for label, mine in zip("Mon Tue Wed Thu Fri Sat Sun".split(), by_day)]
    total: dict[str, tuple[str, float]] = {}
    for x in recent:
        for name, kind, m in x["apps"]:
            total[name] = (kind, total.get(name, (kind, 0))[1] + m)
    out["most"] = _apps({name: (kind, m / len(recent)) for name, (kind, m) in total.items() if m / len(recent) >= 1}, 8)
    return out


# ── together with the rest: Analysis ─────────────────────────

SURE = 2.6                # how far from chance (standard deviations), as for the links in cross_data.py: about 1 in 100
SEEN = 3                  # days in a place, or of a kind, before its average is shown


def against(on: set[dt.date], minutes: dict[dt.date, float], place) -> tuple[float, float] | None:
    """(minutes more on these days than on the others, how far that is from chance). Days are compared only with days
    in the same place: at home there's both more phone and more exercise, and neither makes the other."""
    groups = defaultdict(list)
    for d in minutes:
        groups[place(d)].append(d)
    gap = weight = spread = 0.0
    for days in groups.values():
        a, b = [minutes[d] for d in days if d in on], [minutes[d] for d in days if d not in on]
        if a and b:
            w = len(a) * len(b) / len(days)
            gap, weight, spread = gap + w * (mean(a) - mean(b)), weight + w, spread + w * variance([*a, *b])
    return (gap / weight, gap / math.sqrt(spread)) if spread else None


def with_habits(bundle: dict | None, faces: list[dict], place=lambda d: "", today: dt.date | None = None) -> list[dict]:
    """The habits whose days have clearly more, or less, screen time than the other logged days. The biggest first."""
    today, logged = today or dt.date.today(), logged_days(bundle)
    minutes = {d: x["minutes"] for d, x in _days(bundle).items() if d in logged}
    _, logs, _ = _parse(bundle or {}, today)
    out = []
    for face in faces:
        did = {d for d, v in logs.get(face["name"], []) if v > 0} & set(minutes)
        if min(len(did), len(minutes) - len(did)) < ENOUGH:
            continue
        found = against(did, minutes, place)
        if found and abs(found[1]) >= SURE and abs(found[0]) >= MATTERS:
            out.append({**face, "days": len(did), "_gap": found[0]})
    out.sort(key=lambda x: -abs(x["_gap"]))
    top = max((abs(x["_gap"]) for x in out), default=1)
    return [{**{k: v for k, v in x.items() if k != "_gap"}, "phone": _shift(x["_gap"], "more", "less", top)} for x in out]


def averages(bundle: dict | None, place=lambda d: "") -> dict[str, list[dict]]:
    """The average day in each place, and of each kind (Work, Vacation…): only with a few days of at least two."""
    days, places, kinds = _days(bundle), defaultdict(list), defaultdict(list)
    for d, x in days.items():
        if name := place(d):
            places[name].append(x["minutes"])
    for r in ((bundle or {}).get("rows", {}) or {}).get("Daily Check-In", []) or []:
        p = r.get("properties", {}) or {}
        d = _date_of(_get(p, "Date")) or _date_of(r.get("title"))
        for kind in day_types(p) if d in days else []:
            kinds[kind].append(days[d]["minutes"])
    out = {}
    for name, groups in (("places", places), ("kinds", kinds)):
        means = {k: mean(v) for k, v in groups.items() if len(v) >= SEEN}
        out[name] = means if len(means) > 1 else {}
        out[name + "_days"] = {k: len(v) for k, v in groups.items()}
    top = max([*out["places"].values(), *out["kinds"].values()], default=1)            # one scale for both lists
    return {name: [{"name": k, "value": length(v / 60), "width": f"{100 * v / top:.0f}%", "days": out[name + "_days"][k]}
                   for k, v in sorted(out[name].items(), key=lambda x: -x[1])] for name in ("places", "kinds")}


def awake(bundle: dict | None, today: dt.date | None = None) -> int | None:
    """The share of your waking hours on the phone, last four weeks, in %."""
    today = today or dt.date.today()
    recent = [x["minutes"] / 60 for d, x in _days(bundle).items() if 0 <= (today - d).days <= RECENT]
    slept = [n["hours"] for d, n in _nights(bundle).items() if 0 <= (today - d).days <= RECENT]
    return round(100 * mean(recent) / (24 - mean(slept))) if len(recent) >= ENOUGH and len(slept) >= ENOUGH else None


def nights_after(bundle: dict | None) -> dict:
    """The nights after your heavier phone days against those after the lighter ones."""
    nights = _nights(bundle)
    pairs = [(x["minutes"], nights[d]) for before, x in _days(bundle).items() if (d := before + dt.timedelta(days=1)) in nights]
    out = {"split": "", "nights": len(pairs), "bed": _shift(None, "", "", 1), "slept": _shift(None, "", "", 1)}
    if len(pairs) < 2 * ENOUGH:
        return out
    split = median(m for m, _ in pairs)
    more, less = [n for m, n in pairs if m > split], [n for m, n in pairs if m <= split]
    if min(len(more), len(less)) < ENOUGH:
        return out
    a, b = ([n["from"] for n in side if "from" in n] for side in (more, less))
    later = 60 * (mean(a) - mean(b)) if min(len(a), len(b)) >= ENOUGH else None
    longer = 60 * (mean(n["hours"] for n in more) - mean(n["hours"] for n in less))
    top = max(abs(later or 0), abs(longer), 30)
    return {"split": length(split / 60), "nights": len(more), "bed": _shift(later, "later", "earlier", top),
            "slept": _shift(longer, "longer", "shorter", top)}


def day_before(bundle: dict | None, iso: str) -> str:
    """The phone on the day before a night, for the Sleep page."""
    try:
        d = _days(bundle).get(dt.date.fromisoformat(iso) - dt.timedelta(days=1))
    except ValueError:
        return ""
    return length(d["minutes"] / 60) if d else ""


def for_habit(rows: list[dict], name: str) -> list[dict]:
    """For a habit's own numbers on Tracking."""
    row = next((x for x in rows if x["name"] == name), None)
    return [{"value": row["phone"]["text"], "label": "screen time, on those days"}] if row and row["phone"]["text"] else []


def hours(bundle: dict | None) -> dict[dt.date, float]:
    """{day: hours}, for the year and the places in Analysis."""
    return {d: x["minutes"] / 60 for d, x in _days(bundle).items() if d >= START}


def recategorise(bundle: dict, app: str, category: str) -> str:
    """Give the app another category on its newest day, like the server does. Returns the one it had ("" if it isn't there)."""
    rows = [(d, r) for r in (bundle.get("rows", {}) or {}).get("Daily Check-In", []) or []
            if (d := _date_of(_get(r.get("properties", {}) or {}, "Date")))]
    for _, r in sorted(rows, key=lambda x: x[0], reverse=True):
        lines = str(_get(r["properties"], "Screen time apps") or "").split("\n")
        for i, line in enumerate(lines):
            if (m := LINE.fullmatch(line.strip())) and m[2] == app:
                lines[i] = f"{m[1]}m {app} ({category})"
                r["properties"]["Screen time apps"] = "\n".join(lines)
                return m[3]
    return ""
