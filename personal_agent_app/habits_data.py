"""Habits: from the raw rows (Habits, Habits Log, Daily Check-In) to what the page shows.

Pure Python, no Reflex: `analyze(bundle)` takes the saved "habits" bundle (rows as the
server's `data` tool returns them) and returns plain dicts with ready-to-show text.

How a habit is judged follows the server's habits_status, so the app and the assistant
agree: a habit is compared against its own rhythm (a daily habit missed once is a blip;
one that usually happens every few days and has been dark for weeks has lapsed).
"""
from __future__ import annotations

import datetime as dt
import math
import re
from collections import defaultdict
from statistics import mean

from .theme import C

PERIOD_DAYS = {"DAY": 1, "WEEK": 7, "MONTH": 30}
INACTIVE = {"paused", "archived", "inactive", "dropped", "closed", "abandoned"}
WEEKS_SHOWN = 12
CAL_MAX_WEEKS = 60
GREENS = [C["line"], "#3f5a3a", "#5b8a4f", "#7bb469", C["green"]]
REDS = [C["line"], "#5a3330", "#8a4b45", "#b9605a", C["red"]]
START = dt.date(2025, 12, 1)            # the history begins here: what's older stays in Notion, unread
METRICS = [("Life", ("Satisfaction",)), ("Work", ("Work Satisfaction",)), ("Evening energy", ("Evening Energy",)),
           ("Morning energy", ("Morning Energy",))]
# What kind of day it was (Day type in Daily Check-In), in the order shown: name, lucide icon, colour.
DAY_TYPES = [("Work", "briefcase", C["azure"]), ("Uni", "graduation-cap", C["amber"]), ("Study", "book-open", C["green"]),
             ("Planning", "map", C["teal"]), ("Vacation", "tree-palm", C["rose"]), ("Free", "coffee", "#87827a")]
TYPE_COLOUR = {name: colour for name, _, colour in DAY_TYPES}
LEVEL = {0: ("Quiet", "red"), 1: ("Slipping", "amber"), 2: ("On track", "grass"), 3: ("On track", "grass")}      # 2: not done yet, still in time

# Category name → colour; anything else takes the next free colour.
CATEGORY_COLOURS = [
    (("health", "fitness", "body", "sport"), C["green"]),
    (("learn", "study", "academic", "research", "work", "career"), C["azure"]),
    (("social", "people", "friends", "family"), C["rose"]),
    (("hobby", "hobbies", "fun", "creative", "outdoor"), C["peach"]),
    (("mind", "self", "reflection", "wellbeing", "spirit"), C["sand"]),
    (("bad", "limit", "vice"), C["red"]),
]
SPARE = [C["teal"], C["amber"], C["orange"], C["sand"], C["azure"], C["rose"]]


# ── reading rows ───────────────────────────────────────────────────────────

def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def _get(props: dict, *names: str):
    """A property by loose name (case, spaces, dashes)."""
    wanted = {_norm(n) for n in names}
    for key, value in props.items():
        if _norm(key) in wanted:
            return value
    return None


def _date_of(value) -> dt.date | None:
    """A date property ({start: ...}) as a local calendar day."""
    stamp = value.get("start") if isinstance(value, dict) else value
    if not stamp or not isinstance(stamp, str):
        return None
    try:
        if len(stamp) <= 10:
            return dt.date.fromisoformat(stamp)
        moment = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        return (moment.astimezone() if moment.tzinfo else moment).date()
    except ValueError:
        return None


def _names(value) -> list[str]:
    if isinstance(value, list):
        return [str(v) for v in value if v and not str(v).startswith("(unknown ")]             # (linked to something deleted)
    return [str(value)] if value else []


def _number(value) -> float | None:
    try:
        return None if value is None or value == "" else float(value)
    except (TypeError, ValueError):
        return None


def _short(day: dt.date) -> str:
    return f"{day.day} {day:%b}"


def _since(day: dt.date, today: dt.date) -> str:
    """'24 Sep', or '24 Sep 2025' when it's not this year."""
    return _short(day) + (f" {day.year}" if day.year != today.year else "")


def _icon(icon: dict | None) -> tuple[str, str]:
    icon = icon or {}
    return ("emoji", icon["emoji"]) if icon.get("emoji") else \
           ("notion", icon["notion"]) if icon.get("notion") else \
           ("url", icon["url"]) if icon.get("url") and not icon.get("expires") else ("none", "")


def face(h: dict) -> dict:
    """What every place showing a habit needs: name, colour, address, icon."""
    kind, value = _icon(h.get("icon"))
    return {"id": h.get("id", ""), "name": h["name"], "colour": h.get("colour", C["muted"]), "slug": slug(h["name"]),
            "category": h.get("category", ""), "icon_kind": kind, "icon": value}


def slug(name: str) -> str:
    """A habit's address: /habits/<slug>."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "habit"


def _num(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:.1f}"


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


# ── the server's assessment, ported ────────────────────────────────────────

def _count(logs, start, end, measure) -> float:
    inside = [(d, v) for d, v in logs if start <= d <= end]
    return sum(v for _, v in inside) if measure == "COUNT" else float(len({d for d, _ in inside}))


def _window(per: str, today: dt.date):
    if per == "DAY":
        return today, today
    if per == "WEEK":
        return today - dt.timedelta(days=6), today
    if per == "MONTH":
        first = today.replace(day=1)
        return first, (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    return None


def _sure(logs, start: dt.date, end: dt.date, known: set | None) -> int:
    """How many of these days say something about the habit: those marked as logged, and those with a log
    of it. The others are unknown, not missed. known=None (no day is ever marked): all of them."""
    days = [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]
    done = {d for d, _ in logs}
    return len(days) if known is None else sum(d in known or d in done for d in days)


def _adherence(logs, per, target, measure, today, days, age, known=None):
    days = min(days, age) if age is not None else days
    if days < 1:
        return None
    start = today - dt.timedelta(days=days - 1)
    expected = target / PERIOD_DAYS[per] * _sure(logs, start, today, known)
    return min(1.0, _count(logs, start, today, measure) / expected) if expected > 0 else None


def _assess(logs, per, target, measure, today, met, started, known=None):
    age = (today - started).days + 1 if started and started <= today else None
    gap = max(PERIOD_DAYS[per] / target, 1.0)
    last = max((d for d, v in logs if v > 0), default=None)
    since = (today - last).days if last else None
    a28 = _adherence(logs, per, target, measure, today, 28, age, known)
    a84 = _adherence(logs, per, target, measure, today, 84, age, known)
    begin = last + dt.timedelta(days=1) if last else started if age else None
    dark = _sure(logs, begin, today, known) if begin else 999           # days known to be without it
    if met:
        level = 3
    elif dark > max(14, 3 * gap):
        level = 0
    elif (a28 is not None and a28 < 0.5 and dark >= 3) or dark > 1.5 * gap + 1:
        level = 1
    else:
        level = 2
    return level, gap, since, a28, a84


def _streak(logs, per, target, today, measure, known=None) -> tuple[int, str]:
    """A day not logged doesn't break it (and doesn't count), nor does a week that such days could have saved;
    more than 3 days in a row, or a whole week, without logging does: nobody knows what happened then."""
    done = {d for d, _ in logs}
    first = min(done, default=today)
    if per == "DAY":
        day = today if today in done else today - dt.timedelta(days=1)
        n = blind = 0
        while day >= first and blind <= 3 and (day in done or (known is not None and day not in known)):
            blind = 0 if day in done else blind + 1
            n, day = n + (day in done), day - dt.timedelta(days=1)
        return n, "day"
    if per == "WEEK":
        start = today - dt.timedelta(days=6)
        n = 1 if _count(logs, start, today, measure) >= target else 0
        week = start - dt.timedelta(days=7)
        while (end := week + dt.timedelta(days=6)) >= first:
            count, sure = _count(logs, week, end, measure), _sure(logs, week, end, known)
            if not sure or count + 7 - sure < target:
                break
            n, week = n + (count >= target), week - dt.timedelta(days=7)
        return n, "week"
    return 0, ""


# ── analysis ───────────────────────────────────────────────────────────────

def _colours(habits: list[dict]) -> dict[str, str]:
    out, spare = {}, list(SPARE)
    for h in habits:
        cat = h["category"]
        if cat in out:
            continue
        key = _norm(cat)
        colour = next((c for words, c in CATEGORY_COLOURS if any(w in key for w in words)), None)
        if colour is None:
            colour = spare.pop(0) if spare else C["muted"]
        out[cat] = colour
    return out


def _parse(bundle: dict, today: dt.date):
    rows = bundle.get("rows", {})
    habit_rows = rows.get("Habits", []) or []
    log_rows = rows.get("Habits Log", []) or []
    check_rows = rows.get("Daily Check-In", []) or []

    habits = []
    for r in habit_rows:
        p = r.get("properties", {}) or {}
        status = str(_get(p, "Status") or "")
        habits.append({
            "name": r.get("title") or "Untitled",
            "id": r.get("id", ""),
            "status": status,
            "active": status.lower() not in INACTIVE,
            "measure": str(_get(p, "Measure") or "CHECK").upper(),
            "target": _number(_get(p, "Target")),
            "per": str(_get(p, "Target per") or "").upper(),
            "kind": str(_get(p, "Type") or "POSITIVE").upper(),
            "category": (_names(_get(p, "Category")) or ["Other"])[0],
            "started": _date_of(_get(p, "Started")),
            "icon": r.get("icon") or None,
        })
    # A habit without its own icon takes its category's (the Habit Categories page icon).
    cat_icons = {_norm(r.get("title") or ""): r.get("icon") for r in rows.get("Habit Categories", []) or []}
    for h in habits:
        h["cat_icon"] = cat_icons.get(_norm(h["category"]))
        h["icon"] = h["icon"] or h["cat_icon"]
    by_name = {_norm(h["name"]): h for h in habits}

    # One log per (habit, moment): a log without its habit link counts by its title,
    # unless it duplicates one that has the link.
    logs: dict[str, list[tuple[dt.date, float]]] = defaultdict(list)
    seen: set[tuple[str, str]] = set()
    unlinked = []
    for r in log_rows:
        p = r.get("properties", {}) or {}
        raw = _get(p, "Date")
        day = _date_of(raw)
        if day is None or not START <= day <= today:
            continue
        stamp = raw.get("start") if isinstance(raw, dict) else str(raw)
        value = _number(_get(p, "Value"))
        value = 1.0 if value is None else value
        linked = [n for n in _names(_get(p, "Habit")) if _norm(n) in by_name]
        if not linked:
            unlinked.append((r.get("title") or "", stamp, day, value))
            continue
        for n in linked:
            key = by_name[_norm(n)]["name"]
            if (key, stamp) not in seen:
                seen.add((key, stamp))
                logs[key].append((day, value))
    for title, stamp, day, value in unlinked:
        h = by_name.get(_norm(title))
        if h and (h["name"], stamp) not in seen:
            seen.add((h["name"], stamp))
            logs[h["name"]].append((day, value))

    checkins = {}
    for r in check_rows:
        p = r.get("properties", {}) or {}
        day = _date_of(_get(p, "Date")) or _date_of(r.get("title"))
        if day is None or day < START or only_city(p):
            continue
        checkins[day] = {label: _number(_get(p, *names)) for label, names in METRICS}
        checkins[day]["_logged"] = is_logged(p)
        checkins[day]["_types"] = day_types(p)
    return habits, logs, checkins


def analyze(bundle: dict | None, today: dt.date | None = None, category: str | None = None) -> dict:
    """Everything the page shows. With a category, the calendar, the table and the
    weekday chart show only that category's habits (the hints stay about all of them)."""
    today = today or dt.date.today()
    if not bundle or not (bundle.get("rows", {}) or {}).get("Habits"):
        return {"has_data": False}
    habits, logs, checkins = _parse(bundle, today)
    active = [h for h in habits if h["active"]]
    colour = _colours(active)
    all_days = [d for entries in logs.values() for d, _ in entries]
    first = min(all_days, default=today)
    known = {d for d, c in checkins.items() if c["_logged"]} or None      # None: you don't mark days

    # judge every active habit
    for h in active:
        L = logs.get(h["name"], [])
        h["logs"] = L
        h["colour"] = colour[h["category"]]
        h["last"] = max((d for d, v in L if v > 0), default=None)
        per, target, measure = h["per"], h["target"], h["measure"]
        h["ok"] = per in PERIOD_DAYS and target is not None and target > 0
        started = max(h["started"] or first, START)
        if not h["ok"]:
            h.update(level=None, gap=None, since=None, a28=None, a84=None, streak=(0, ""), count=0)
            continue
        count = _count(L, *_window(per, today), measure)
        h["count"] = count
        if h["kind"] == "NEGATIVE":
            avg = _count(L, today - dt.timedelta(days=27), today, measure) / max(
                7, _sure(L, max(started, today - dt.timedelta(days=27)), today, known)) * PERIOD_DAYS[per]
            h.update(level=None, over=count > target, avg=avg, since=(today - h["last"]).days if h["last"] else None,
                     gap=None, a28=None, a84=None, streak=(0, ""))
            continue
        level, gap, since, a28, a84 = _assess(L, per, target, measure, today, count >= target, started, known)
        h.update(level=level, gap=gap, since=since, a28=a28, a84=a84,
                 streak=_streak(L, per, target, today, measure, known))

    positives = [h for h in active if h["kind"] != "NEGATIVE"]
    good_names = {h["name"] for h in habits if h["kind"] != "NEGATIVE"}
    done_on: dict[dt.date, set[str]] = defaultdict(set)
    for name, entries in logs.items():
        if name in good_names:
            for d, v in entries:
                if v > 0:
                    done_on[d].add(name)

    # what was logged on each day, for the calendar's hover
    logged_on: dict[dt.date, list[dict]] = defaultdict(list)
    for h in active:
        for d in sorted({d for d, v in h["logs"] if v > 0}):
            logged_on[d].append({"name": h["name"], "colour": h["colour"], "limit": h["kind"] == "NEGATIVE"})

    cats = _categories(active)
    if category and category not in {c["name"] for c in cats}:
        category = None
    chosen = [h for h in active if category is None or h["category"] == category]
    limits_only = bool(chosen) and all(h["kind"] == "NEGATIVE" for h in chosen)
    counted = {h["name"] for h in chosen if (h["kind"] == "NEGATIVE") == limits_only}
    count_on: dict[dt.date, set[str]] = defaultdict(set)
    for h in chosen:
        if h["name"] in counted:
            for d, v in h["logs"]:
                if v > 0:
                    count_on[d].add(h["name"])
    shown = {h["name"] for h in chosen}

    view = {
        "has_data": True,
        "since": _since(first, today) if all_days else "",
        "category": category or "",
        "categories": cats,
        "habits": _rows(chosen, today),
        "calendar": _calendar(count_on, logged_on, shown, first, today, limits_only,
                              {d for d, c in checkins.items() if c["_logged"]}),
        "calendar_limits": limits_only,
        "day_types": {d.isoformat(): c["_types"] for d, c in checkins.items() if c["_types"]},
        "done_on": {d.isoformat(): len(names) for d, names in done_on.items() if d <= today},
        "fortnight_heads": [(today - dt.timedelta(days=13 - i)).strftime("%a")[:2] for i in range(7)],
        "weekdays": _weekdays(count_on, first, today, known),
    }
    anchor = _anchor(positives, done_on, first, today)
    view["compare"] = _compare(anchor, checkins, today)
    view["hints"] = _hints(active, positives, anchor, view["compare"], done_on, first, today)
    tracked = [h for h in positives if h["ok"]]
    on_track = sum(1 for h in tracked if h["level"] >= 2)
    quiet = sum(1 for h in tracked if h["level"] == 0)
    view["subtitle"] = (f"{quiet} gone quiet" if quiet >= max(1, len(tracked) // 3)
                        else f"{on_track} of {len(tracked)} on track")
    view["counts"] = {"habits": len(habits), "logs": sum(len(v) for v in logs.values()), "checkins": len(checkins)}
    view["today"], view["status"] = _blocks(active, today)
    view["trends"] = _trends(chosen, bundle, today, known)
    view["_judged"] = active                    # for detail(); not shown
    view["_logs"], view["_known"] = logs, known
    return view


def _rows(active: list[dict], today: dt.date) -> list[dict]:
    cats = {c["name"]: i for i, c in enumerate(_categories(active))}
    order = sorted(active, key=lambda h: (cats.get(h["category"], 99), h["name"].lower()))
    out = []
    for h in order:
        per, target, measure, L = h["per"], h["target"], h["measure"], h["logs"]
        bars = []
        for w in range(WEEKS_SHOWN - 1, -1, -1):
            end = today - dt.timedelta(days=7 * w)
            n = _count(L, end - dt.timedelta(days=6), end, measure)
            if not h["ok"]:
                share = min(1.0, n / 7)
            else:
                share = min(1.0, n / (target * 7 / PERIOD_DAYS[per]))
            bars.append({"height": f"{max(3, round(share * 22))}px",
                         "colour": h["colour"] if n else "var(--gray-5)",
                         "tip": f"week to {_short(end)}: {_num(n)}"})
        target_text = ("" if not h["ok"] else "daily" if per == "DAY" and target == 1
                       else f"{_num(target)}× {per.lower()}")
        if h["kind"] == "NEGATIVE":
            target_text = f"at most {target_text}" if target_text else "limit"
        days_done = {d for d, v in L if v > 0}
        fortnight = []                       # the last 14 days, ending today
        for i in range(14):
            day = today - dt.timedelta(days=13 - i)
            state = ("future" if day > today else "done" if day in days_done
                     else "today" if day == today else "miss")
            fortnight.append({"iso": day.isoformat(), "state": state,
                              "colour": h["colour"] if state == "done" else C["line"] if state == "miss" else "transparent",
                              "tip": f"{day:%a} {_short(day)}" + (" · done, click to remove" if state == "done"
                                                                   else "" if state == "future" else " · click to log")})
        row = {**face(h), "fortnight": fortnight,
               "limit": h["kind"] == "NEGATIVE",
               "done_today": today in days_done, "big": "—", "big_label": "",
               "meta": " · ".join(x for x in [h["category"], target_text] if x), "bars": bars,
               "month": 0, "month_text": "—", "quarter": 0, "quarter_text": "—",
               "trend_icon": "minus", "trend_colour": "var(--gray-9)", "state": "", "scheme": "gray", "note": ""}
        if not h["ok"]:
            row.update(state="No target", note="add a target to track it")
        elif h["kind"] == "NEGATIVE":
            limit_week = target * 7 / PERIOD_DAYS[per]
            avg_week = h["avg"] * 7 / PERIOD_DAYS[per]
            row.update(month=min(100, round(avg_week / limit_week * 100)) if limit_week else 0,
                       month_text=f"{_num(round(avg_week, 1))}/wk",
                       big=f"{_num(round(avg_week, 1))}", big_label=f"a week · limit {_num(limit_week)}",
                       state="Over limit" if h["over"] else "Within limit",
                       scheme="red" if h["over"] else "gray",
                       note=f"{_num(h['count'])} in the current {'week' if per == 'WEEK' else per.lower()}")
            q = _count(L, today - dt.timedelta(days=83), today, measure) / 12
            row.update(quarter=min(100, round(q / limit_week * 100)) if limit_week else 0,
                       quarter_text=f"{_num(round(q, 1))}/wk")
        else:
            a28, a84 = h["a28"] or 0.0, h["a84"] or 0.0
            label, scheme = LEVEL[h["level"]]
            if h["level"] == 0 and h["since"] is not None:
                label = f"Quiet {h['since']}d"
            if a28 > a84 + 0.1:
                icon, col = "arrow-up-right", "var(--grass-11)"
            elif a28 < a84 - 0.1:
                icon, col = "arrow-down-right", "var(--red-11)"
            else:
                icon, col = "arrow-right", "var(--gray-10)"
            n, unit = h["streak"]
            note = (f"{n} {unit}{'s' if n != 1 else ''} in a row" if n >= 2
                    else f"usually every {_num(round(h['gap'], 1))}d" if h["gap"] and h["gap"] > 1 else "daily")
            row.update(big=f"{round(a28 * 100)}%", big_label="last 4 weeks",
                       month=round(a28 * 100), month_text=f"{round(a28 * 100)}%",
                       quarter=round(a84 * 100), quarter_text=f"{round(a84 * 100)}%",
                       trend_icon=icon, trend_colour=col, state=label, scheme=scheme, note=note)
        out.append(row)
    return out


def _rhythm(gap: float) -> str:
    return "daily" if gap <= 1 else "weekly" if round(gap) == 7 else f"every {round(gap)}d"


def _blocks(active: list[dict], today: dt.date):
    """Today: what's logged today (a line under the calendar). Status: the good habits split into on track, slipping and gone quiet, each
    list the longest since its last log first."""
    done = [{**face(h), "done": True} for h in sorted(active, key=lambda h: h["name"].lower())
            if any(d == today and v > 0 for d, v in h["logs"])]
    today_block = {"done": len(done), "items": done}

    status = {"track": [], "slipping": [], "quiet": []}
    good = [h for h in active if h["kind"] != "NEGATIVE" and h["ok"] and h["level"] is not None]
    good.sort(key=lambda h: (h["since"] is None, -(h["since"] or 0), h["name"].lower()))
    for h in good:
        key = "track" if h["level"] >= 2 else "slipping" if h["level"] == 1 else "quiet"
        since = h["since"]
        big = "never" if since is None else "today" if since == 0 else f"{since}d"
        status[key].append({**face(h), "done": since == 0, "big": big, "text": _rhythm(h["gap"])})
    return today_block, status


def _categories(active: list[dict]) -> list[dict]:
    """The filter chips: good-habit categories by how much they're logged, then limits."""
    out = {}
    for h in active:
        kind, value = _icon(h.get("cat_icon"))
        c = out.setdefault(h["category"], {"name": h["category"], "colour": h["colour"], "logs": 0, "limits": True,
                                           "category": h["category"], "icon_kind": kind, "icon": value})
        c["logs"] += len(h["logs"])
        c["limits"] = c["limits"] and h["kind"] == "NEGATIVE"
    return [{k: c[k] for k in ("name", "colour", "category", "icon_kind", "icon")}
            for c in sorted(out.values(), key=lambda c: (c["limits"], -c["logs"], c["name"]))]


def _calendar(count_on, logged_on, shown, first: dt.date, today: dt.date, limits: bool,
              checked: set | None = None) -> list[dict]:
    start = max(first, today - dt.timedelta(weeks=CAL_MAX_WEEKS - 1))
    monday = start - dt.timedelta(days=start.weekday())
    scale = REDS if limits else GREENS
    counts = sorted(len(v) for d, v in count_on.items() if start <= d <= today and v)
    top = max(1, counts[int(0.9 * (len(counts) - 1))]) if counts else 1     # the busy days get the brightest
    weeks = []
    d = monday
    while d <= today:
        cells = []
        for i in range(7):
            day = d + dt.timedelta(days=i)
            if day < start or day > today:
                cells.append({"blank": True, "colour": "transparent", "date": "", "count": "", "habits": [], "iso": "",
                              "checked": False})
                continue
            n = len(count_on.get(day, ()))
            level = 0 if n == 0 else min(4, max(1, math.ceil(4 * n / top)))
            unit = ("limit" if limits else "good habit") + ("" if n == 1 else "s")
            done = [x for x in logged_on.get(day, []) if x["name"] in shown]
            known = day in (checked or ())
            cells.append({"blank": False, "colour": scale[level],
                          "date": f"{day:%a} {_short(day)}", "iso": day.isoformat(),
                          "checked": known,
                          "count": f"{n} {unit}" if n else ("Nothing logged" if not done else f"No {unit}"),
                          "habits": [{"name": x["name"], "colour": C["red"] if x["limit"] else x["colour"]}
                                     for x in sorted(done, key=lambda x: (x["limit"], x["name"].lower()))]})
        weeks.append({"label": d.strftime("%b") if d.day <= 7 or not weeks else "", "cells": cells})
        d += dt.timedelta(days=7)
    if weeks and len(weeks) > 1 and weeks[0]["label"] and weeks[1]["label"]:
        weeks[0]["label"] = ""                 # two month names side by side: keep the second
    return weeks


def type_calendar(weeks: list[dict], types: dict[str, list[str]]) -> tuple[list[dict], list[dict]]:
    """The same calendar coloured by the kind of day (two kinds share the square), and how many days of each."""
    out, totals = [], defaultdict(int)
    for w in weeks:
        cells = []
        for c in w["cells"]:
            kinds = types.get(c["iso"], [])
            for k in kinds:
                totals[k] += 1
            cells.append(c if c["blank"] else {**c, "typed": True, "colour": _split([TYPE_COLOUR[k] for k in kinds]),
                                               "count": "" if kinds else "No day type",
                                               "habits": [{"name": k, "colour": TYPE_COLOUR[k]} for k in kinds]})
        out.append({**w, "cells": cells})
    return out, [{"name": n, "colour": c, "days": totals[n]} for n, _, c in DAY_TYPES]


def _split(colours: list[str]) -> str:
    """One background holding all of these colours, side by side on the diagonal."""
    if len(colours) < 2:
        return colours[0] if colours else C["line"]
    step = 100 / len(colours)
    return "linear-gradient(135deg, " + ", ".join(
        f"{c} {i * step:.0f}% {(i + 1) * step:.0f}%" for i, c in enumerate(colours)) + ")"


TREND_WEEKS = 16


def _trends(chosen: list[dict], bundle: dict, today: dt.date, known: set | None = None) -> dict:
    """The charts under the cards (for the habits shown): days logged each week by category,
    the share of weekly targets met, each habit's last 4 weeks against the 4 before, and the
    hours of the day you log at."""
    good = [h for h in chosen if h["kind"] != "NEGATIVE"]
    cats = list(dict.fromkeys(h["category"] for h in good))
    colours = {h["category"]: h["colour"] for h in good}
    ends = [today - dt.timedelta(days=7 * w) for w in range(TREND_WEEKS - 1, -1, -1)]

    stacked, met = [], []
    for end in ends:
        start = end - dt.timedelta(days=6)
        row = {"week": _short(start)}
        for c in cats:
            row[c] = sum(int(_count(h["logs"], start, end, "CHECK")) for h in good if h["category"] == c)
        stacked.append(row)
        shares = []
        for h in good:
            begun = h["started"] or min((d for d, _ in h["logs"]), default=None)
            begun = max(begun, START) if begun else None
            if not h["ok"] or begun is None or begun > end:
                continue
            sure = _sure(h["logs"], start, end, known)
            if sure < 3:                        # hardly anything logged that week: it can't be judged
                continue
            expected = h["target"] * sure / PERIOD_DAYS[h["per"]]
            shares.append(min(1.0, _count(h["logs"], start, end, h["measure"]) / expected))
        met.append({"week": _short(start), "met": round(100 * mean(shares)) if shares else None})

    # start at the first week with anything logged
    lead = next((i for i, row in enumerate(stacked) if any(row[c] for c in cats)), len(stacked))
    stacked, met = stacked[lead:], met[lead:]

    momentum = []
    for h in good:
        now = int(_count(h["logs"], today - dt.timedelta(days=27), today, "CHECK"))
        before = int(_count(h["logs"], today - dt.timedelta(days=55), today - dt.timedelta(days=28), "CHECK"))
        if now or before:
            momentum.append({"name": h["name"], "now": now, "before": before, "change": now - before,
                             "fill": C["green"] if now >= before else C["red"]})
    momentum.sort(key=lambda x: -x["change"])

    names = {_norm(h["name"]) for h in good}
    hours = [0] * 24
    for r in (bundle.get("rows", {}) or {}).get("Habits Log", []) or []:
        p = r.get("properties", {}) or {}
        linked = [_norm(n) for n in _names(_get(p, "Habit"))] or [_norm(r.get("title") or "")]
        if not names.intersection(linked):
            continue
        raw = _get(p, "Date")
        t = _time_of(raw.get("start") if isinstance(raw, dict) else "")
        if t and (_date_of(raw) or START) >= START:
            hours[int(t[:2])] += 1
    by_hour = [{"hour": f"{i:02d}", "logs": n} for i, n in enumerate(hours)]

    return {"series": [{"name": c, "colour": colours[c]} for c in cats], "stacked": stacked, "met": met,
            "momentum": momentum, "hours": by_hour, "has_hours": sum(hours) > 0}


def _weekdays(done_on, first: dt.date, today: dt.date, known: set | None = None) -> list[dict]:
    out = []
    span = (today - first).days + 1
    for wd, label in enumerate("Mon Tue Wed Thu Fri Sat Sun".split()):
        days = [first + dt.timedelta(days=i) for i in range(span) if (first + dt.timedelta(days=i)).weekday() == wd]
        days = [d for d in days if known is None or d in known or d in done_on]
        avg = mean(len(done_on.get(d, ())) for d in days) if days else 0.0
        out.append({"day": label, "habits": round(avg, 1)})
    return out


def _anchor(positives, done_on, first, today):
    """The habit that comes with the most other good habits on the same day."""
    span = [first + dt.timedelta(days=i) for i in range((today - first).days + 1)]
    best = None
    for h in positives:
        days = {d for d, v in h.get("logs", []) if v > 0}
        if len(days) < 10 or len(days) > len(span) - 10:
            continue
        with_ = mean(len(done_on.get(d, set()) - {h["name"]}) for d in days)
        without = mean(len(done_on.get(d, set())) for d in span if d not in days)
        lift = with_ - without
        if best is None or lift > best["lift"]:
            best = {"habit": h, "days": days, "with": with_, "without": without, "lift": lift}
    return best if best and best["lift"] >= 0.5 else None


def _compare(anchor, checkins, today) -> dict:
    checkins = {d: c for d, c in checkins.items() if any(c.get(label) is not None for label, _ in METRICS)}
    n = len(checkins)
    last = max(checkins, default=None)
    base = {"ok": False, "title": "Rated days", "data": [], "note": "",
            "empty": "No days rated yet."}
    if anchor is None:
        if n:
            base["empty"] = f"Not enough rated days yet: {n}, the last on {_short(last)}."
        return base
    name = anchor["habit"]["name"]
    with_ = [c for d, c in checkins.items() if d in anchor["days"]]
    without = [c for d, c in checkins.items() if d not in anchor["days"] and c.get("_logged")]     # else unknown
    base["title"] = f"{name} days vs others"
    if len(with_) < 3 or len(without) < 3:
        base["empty"] = (f"Not enough rated days yet: {n}" + (f", the last on {_short(last)}." if last else ".")
                         + f" Needs a few on days with and without {name}.")
        return base
    data = []
    for label, _ in METRICS:
        a = [c[label] for c in with_ if c.get(label) is not None]
        b = [c[label] for c in without if c.get(label) is not None]
        if len(a) >= 3 and len(b) >= 3:
            data.append({"label": label, f"{name} days": round(mean(a)), "Other days": round(mean(b))})
    if not data:
        return base
    stale = (today - last).days if last else 0
    base.update(ok=True, data=data, keys=[f"{name} days", "Other days"],
                note=f"From {len(with_) + len(without)} rated days: {len(with_)} on {name} days, {len(without)} without"
                     + (f". The last was {stale} days ago." if stale > 7 else "."))
    return base


def _hints(active, positives, anchor, compare, done_on, first, today) -> list[dict]:
    hints: list[dict] = []
    tracked = [h for h in positives if h["ok"]]

    # 1. habits that went quiet, together if several stopped close to each other
    lapsed = sorted([h for h in tracked if h["level"] == 0 and h["last"]], key=lambda h: h["last"])
    group: list[dict] = []
    for i in range(len(lapsed)):
        window = [h for h in lapsed[i:] if (h["last"] - lapsed[i]["last"]).days <= 14]
        if len(window) > len(group):
            group = window
    if len(group) >= 2:
        names = [h["name"] for h in sorted(group, key=lambda h: -(h["a84"] or 0))]
        a, b = min(h["last"] for h in group), max(h["last"] for h in group)
        body = (f"all stopped between {_short(a)} and {_short(b)}." if a != b
                else f"all stopped on {_short(a)}.")
        before = _stalled_before(group, first, a)
        if before:
            body += " " + before
        word = {2: "Two", 3: "Three", 4: "Four", 5: "Five"}.get(len(group), str(len(group)))
        hints.append({"title": f"{word} went quiet together", "lead": _join(names), "body": body, "colour": C["red"]})
    elif lapsed:
        h = max(lapsed, key=lambda h: (h["since"] or 0) / (h["gap"] or 1))
        rhythm = f"usually every {_num(round(h['gap'], 1))} days" if h["gap"] > 1 else "a daily habit"
        hints.append({"title": f"{h['name']} went quiet", "lead": f"{h['since']} days without a log",
                      "body": f"It's {rhythm}; the last one was on {_short(h['last'])}.", "colour": C["red"]})

    # 2. the anchor habit
    if anchor:
        h = anchor["habit"]
        body = f"against {anchor['without']:.1f} on days without."
        if compare.get("ok"):
            sat = next((r for r in compare["data"] if r["label"] == "Life"), None)
            if sat:
                diff = sat[f"{h['name']} days"] - sat["Other days"]
                if abs(diff) >= 5:
                    body += f" Life is rated {abs(diff)} points {'higher' if diff > 0 else 'lower'} on those days."
        if h["level"] is not None and h["level"] <= 1:
            body += " It's slipping right now."
        hints.append({"title": f"{h['name']} is your anchor",
                      "lead": f"{anchor['with']:.1f} other habits on {h['name']} days",
                      "body": body, "colour": C["green"]})

    # 3. a limit that's over, otherwise the steadiest habit
    over = [h for h in active if h["kind"] == "NEGATIVE" and h.get("over")]
    if over:
        h = over[0]
        per = "week" if h["per"] == "WEEK" else h["per"].lower()
        hints.append({"title": "Over a limit", "lead": f"{h['name']}: {_num(h['count'])} this {per}",
                      "body": f"The limit is {_num(h['target'])}; the 4-week average is {h['avg']:.1f}.",
                      "colour": C["amber"]})
    else:
        steady = [h for h in tracked if h["streak"][0] >= 2]
        if steady:
            h = max(steady, key=lambda h: h["streak"][0] * (7 if h["streak"][1] == "week" else 1))
            n, unit = h["streak"]
            others = [x["name"] for x in tracked if x["level"] >= 2 and x is not h]
            body = (f"Also on track: {_join(others[:3])}." if others
                    else "Nothing else is on track right now.")
            hints.append({"title": "Your steadiest habit", "lead": f"{h['name']}: {n} {unit}s in a row",
                          "body": body, "colour": C["rose"]})

    if not hints:
        hints.append({"title": "Not much to say yet", "lead": "Keep logging",
                      "body": "Hints appear once there are a few weeks of logs.", "colour": C["muted"]})
    return hints[:3]


def _stalled_before(group, first, current_start) -> str:
    """Did the same habits all go dark together before? Then how they came back."""
    names = [h["name"] for h in group]
    days = {h["name"]: sorted({d for d, v in h["logs"] if v > 0}) for h in group}

    def dark(name, day):
        return not any(day - dt.timedelta(days=13) <= d <= day for d in days[name])

    begin = max(ds[0] for ds in days.values() if ds) + dt.timedelta(days=14)   # all of them under way
    day = current_start - dt.timedelta(days=1)
    while day > max(begin, first + dt.timedelta(days=14)):
        if all(dark(n, day) for n in names):
            # the end of that stretch: when each came back
            back = {}
            for n in names:
                later = [d for d in days[n] if d > day]
                if later:
                    back[n] = later[0]
            if len(back) == len(names) and max(back.values()) < current_start:
                lead = min(back, key=back.get)
                spread = (max(back.values()) - min(back.values())).days
                when = min(back.values())
                return (f"They stalled together in {when:%B} too; {lead} came back first"
                        + (f" and the rest followed within {spread} days." if spread > 1
                           else " and the rest followed the next day." if spread == 1 else ", the rest the same day."))
            return ""
        day -= dt.timedelta(days=1)
    return ""


# ── one habit's page ───────────────────────────────────────────────────────

def _time_of(stamp: str) -> str:
    if not stamp or len(stamp) <= 10:
        return ""
    try:
        moment = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        return (moment.astimezone() if moment.tzinfo else moment).strftime("%H:%M")
    except ValueError:
        return ""


def detail(bundle: dict | None, key: str, today: dt.date | None = None) -> dict:
    """Everything a habit's own page shows. key: its slug, ID or name."""
    today = today or dt.date.today()
    view = analyze(bundle, today)
    if not view.get("has_data"):
        return {"found": False}
    row = next((r for r in view["habits"] if key in (r["slug"], r["id"], r["name"])), None)
    if row is None:
        return {"found": False}
    logs = view["_logs"]
    h = next(x for x in view["_judged"] if x["name"] == row["name"])
    entries = []                                    # (day, time, note) of every log, newest first
    for r in (bundle.get("rows", {}) or {}).get("Habits Log", []) or []:
        p = r.get("properties", {}) or {}
        linked = [_norm(n) for n in _names(_get(p, "Habit"))]
        if _norm(h["name"]) not in linked and not (not linked and _norm(r.get("title")) == _norm(h["name"])):
            continue
        raw = _get(p, "Date")
        day = _date_of(raw)
        if day is None or not START <= day <= today:
            continue
        entries.append((day, _time_of(raw.get("start") if isinstance(raw, dict) else ""), " · ".join(
            x for x in [lasted(_number(_get(p, "Minutes"))), str(_get(p, "Notes") or "")] if x)))
    entries.sort(key=lambda e: (e[0], e[1]), reverse=True)
    days = sorted({d for d, v in logs.get(h["name"], []) if v > 0})
    first = days[0] if days else today
    limit = h["kind"] == "NEGATIVE"
    colour = row["colour"]

    # its own calendar: a year, the habit's colour on the days it was done
    start = max(first, today - dt.timedelta(weeks=CAL_MAX_WEEKS - 1))
    monday = start - dt.timedelta(days=start.weekday())
    by_day: dict[dt.date, list[tuple[str, str]]] = defaultdict(list)
    for d, t, n in entries:
        by_day[d].append((t, n))
    weeks, d, marked = [], monday, logged_days(bundle)
    while d <= today:
        cells = []
        for i in range(7):
            day = d + dt.timedelta(days=i)
            if day < start or day > today:
                cells.append({"blank": True, "colour": "transparent", "date": "", "count": "", "habits": [], "iso": ""})
                continue
            got = by_day.get(day, [])
            lines = [{"name": (t or "logged") + (f" · {n}" if n else ""), "colour": colour} for t, n in sorted(got)]
            cells.append({"blank": False, "colour": colour if got else C["line"], "date": f"{day:%a} {_short(day)}",
                          "iso": day.isoformat(), "checked": day in marked,
                          "count": f"{len(got)}×" if len(got) > 1 else ("done" if got else "—"), "habits": lines})
        weeks.append({"label": d.strftime("%b") if d.day <= 7 or not weeks else "", "cells": cells})
        d += dt.timedelta(days=7)

    # the last 26 weeks against the target
    per_week = (h["target"] or 0) * 7 / PERIOD_DAYS.get(h["per"], 7) if h["ok"] else 0
    weekly = []
    for w in range(25, -1, -1):
        end = today - dt.timedelta(days=7 * w)
        n = _count(logs.get(h["name"], []), end - dt.timedelta(days=6), end, h["measure"])
        weekly.append({"week": _short(end - dt.timedelta(days=6)), "count": n, "target": round(per_week, 1)})

    span, known = (today - first).days + 1, view["_known"]
    weekdays = []
    for wd, label in enumerate("Mon Tue Wed Thu Fri Sat Sun".split()):
        n_days = sum(_sure(logs.get(h["name"], []), d, d, known) for i in range(span)
                     if (d := first + dt.timedelta(days=i)).weekday() == wd) or 1
        done = sum(1 for x in days if x.weekday() == wd)
        weekdays.append({"day": label, "share": round(100 * done / n_days)})
    parts = [("Morning", 5, 12), ("Afternoon", 12, 17), ("Evening", 17, 22), ("Night", 22, 29)]
    hours = [int(t[:2]) for _, t, _ in entries if t]
    times = [{"part": name, "count": sum(1 for x in hours if a <= x < b or a <= x + 24 < b)} for name, a, b in parts]

    stats = [{"label": "last 4 weeks", "value": row["month_text"]},
             {"label": "last 3 months", "value": row["quarter_text"]}]
    if not limit:
        n, unit = h["streak"]
        stats.insert(0, {"label": f"{unit}s in a row" if unit else "in a row", "value": str(n)})
        if h["gap"] and h["gap"] > 1:
            stats.append({"label": "usually every", "value": f"{_num(round(h['gap'], 1))}d"})
    stats.append({"label": "logged in total", "value": str(len(entries))})
    return {
        "found": True, "row": row, "limit": limit, "colour": colour,
        "meta": " · ".join(x for x in [row["meta"], f"since {_since(first, today)}" if days else ""] if x),
        "stats": stats, "calendar": weeks, "weekly": weekly, "weekdays": weekdays,
        "times": times, "has_times": bool(hours),
        "recent": [{"date": f"{d:%a} {_short(d)}", "time": t, "note": n} for d, t, n in entries[:12]],
    }


# ── one day ────────────────────────────────────────────────────────────────

LOG_NUMBERS = {"minutes": "Minutes", "distance": "Distance", "heart": "Heart rate", "calories": "Calories"}


def lasted(minutes: float | None) -> str:
    """76 → "1h16", 45 → "45 min", nothing → ""."""
    m = round(minutes or 0)
    return "" if m <= 0 else f"{m} min" if m < 60 else f"{m // 60}h{m % 60:02d}"


def _infos(bundle: dict | None, day: dt.date) -> dict[str, str]:
    """{habit: how long it lasted and your note}, for the logs of one day that have them."""
    minutes, km, notes = defaultdict(float), defaultdict(float), defaultdict(list)
    for r in ((bundle or {}).get("rows", {}) or {}).get("Habits Log", []) or []:
        p = r.get("properties", {}) or {}
        if _date_of(_get(p, "Date")) != day:
            continue
        for n in _names(_get(p, "Habit")) or [r.get("title") or ""]:
            minutes[_norm(n)] += _number(_get(p, "Minutes")) or 0
            km[_norm(n)] += _number(_get(p, "Distance")) or 0
            if note := str(_get(p, "Notes") or "").strip():
                notes[_norm(n)].append(note)
    return {n: " · ".join(x for x in [lasted(m), f"{km[n]:.3g} km" if km[n] else "", *notes[n]] if x) for n, m in minutes.items()}


def day_logs(bundle: dict | None, name: str, iso: str) -> list[dict]:
    """One habit's logs on one day, the first one first: what the log's window edits."""
    out = []
    for r in ((bundle or {}).get("rows", {}) or {}).get("Habits Log", []) or []:
        p = r.get("properties", {}) or {}
        raw = _get(p, "Date")
        day = _date_of(raw)
        if day is None or day.isoformat() != iso or _norm(name) not in [
                _norm(n) for n in _names(_get(p, "Habit")) or [r.get("title") or ""]]:
            continue
        numbers = {key: _number(_get(p, column)) for key, column in LOG_NUMBERS.items()}
        out.append({"page_id": r.get("page_id") or "", "time": _time_of(raw.get("start") if isinstance(raw, dict) else ""),
                    "note": str(_get(p, "Notes") or ""), **{k: "" if v is None else f"{v:g}" for k, v in numbers.items()}})
    return sorted(out, key=lambda x: x["time"])


def day_items(bundle: dict | None, iso: str, today: dt.date | None = None) -> dict:
    """Every active habit on one day, and whether it was logged: for the day window."""
    today = today or dt.date.today()
    try:
        day = dt.date.fromisoformat(iso)
    except ValueError:
        return {"label": "", "future": True, "items": []}
    view = analyze(bundle, today)
    if not view.get("has_data"):
        return {"label": "", "future": True, "items": []}
    order = {c["name"]: i for i, c in enumerate(view["categories"])}
    items, infos = [], _infos(bundle, day)
    for h in sorted(view["_judged"], key=lambda h: (order.get(h["category"], 99), h["name"].lower())):
        n = sum(1 for d, v in h["logs"] if d == day and v > 0)
        items.append({**face(h), "done": n > 0, "limit": h["kind"] == "NEGATIVE", "count": n,
                      "info": infos.get(_norm(h["name"]), "")})
    when = "Today" if day == today else "Yesterday" if day == today - dt.timedelta(days=1) else f"{day:%A}"
    return {"label": f"{when}, {day.day} {day:%B}" + (f" {day.year}" if day.year != today.year else ""),
            "future": day > today, "items": items}

def _url(r: dict) -> str:
    pid = (r.get("page_id") or r.get("id") or "").replace("-", "")
    return f"https://www.notion.so/{pid}" if re.fullmatch(r"[0-9a-f]{32}", pid) else ""


def _hours_text(value) -> str:
    """8 → '8:00', 7.75 → '7:45'; text ('7:30') stays as it is."""
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        return value
    h = int(value)
    return f"{h}:{round((value - h) * 60):02d}"


def only_city(p: dict) -> bool:
    """A Daily Check-In row that says just where you were (where_data.py): not a check-in yet."""
    return bool(_get(p, "City")) and not any(_get(p, *names) not in (None, "", False, []) for names in (
        ("Sleep hours",), ("Wake-up time", "Wakeup Time"), ("Morning Energy",), ("Evening Energy",),
        ("Satisfaction",), ("Work Satisfaction",), ("Note",), ("Log Complete",), ("Day type",)))


def day_types(p: dict) -> list[str]:
    """What kind of day it was, in the order of DAY_TYPES; a kind this app doesn't know is left out."""
    kinds = _names(_get(p, "Day type"))
    return [name for name, _, _ in DAY_TYPES if name in kinds]


def is_logged(p: dict) -> bool:
    """"This day is logged": ticked by you, or by itself when you log a habit. What isn't there wasn't done."""
    return bool(_get(p, "Log Complete"))


def logged_days(bundle: dict | None) -> set[dt.date]:
    out = set()
    for r in ((bundle or {}).get("rows", {}) or {}).get("Daily Check-In", []) or []:
        p = r.get("properties", {}) or {}
        if is_logged(p):
            out.add(_date_of(_get(p, "Date")) or _date_of(r.get("title")))
    return out


def day_view(bundle: dict | None, iso: str, today: dt.date | None = None) -> dict:
    """Everything known about one day, for the day panel: the habits logged, the check-in,
    and what Notion holds for that date (journal entries, interactions, films watched)."""
    today = today or dt.date.today()
    base = day_items(bundle, iso, today)
    empty = {**base, "iso": iso, "is_today": False, "checkin": None, "journal": [], "people": [], "movies": []}
    try:
        day = dt.date.fromisoformat(iso)
    except ValueError:
        return empty
    rows = (bundle or {}).get("rows", {}) or {}

    checkin = None
    for r in rows.get("Daily Check-In", []) or []:
        p = r.get("properties", {}) or {}
        if (_date_of(_get(p, "Date")) or _date_of(r.get("title"))) != day or only_city(p):
            continue
        wake = _get(p, "Wake-up time", "Wakeup Time")
        checkin = {"sleep": _number(_get(p, "Sleep hours")), "wake": _hours_text(wake),
                   "morning": _number(_get(p, "Morning Energy")), "evening": _number(_get(p, "Evening Energy")),
                   "satisfaction": _number(_get(p, "Satisfaction")),
                   "work": _number(_get(p, "Work Satisfaction")), "note": str(_get(p, "Note") or ""),
                   "logged": is_logged(p), "types": day_types(p), "url": _url(r)}
        break

    def dated(name: str, prop: str):
        for r in rows.get(name, []) or []:
            p = r.get("properties", {}) or {}
            if _date_of(_get(p, prop)) == day:
                yield r, p

    journal = [{"title": r.get("title") or "Untitled", "url": _url(r),
                "meta": str(_get(p, "Category") or "").title()} for r, p in dated("Journaling", "Date")]
    people = [{"title": r.get("title") or "Untitled", "url": _url(r),
               "meta": ", ".join(_names(_get(p, "People"))) or str(_get(p, "Type") or "").title()}
              for r, p in dated("Interactions", "Date")]
    movies = [{"title": r.get("title") or "Untitled", "url": _url(r),
               "meta": "★" * int(_number(_get(p, "Rating")) or 0)} for r, p in dated("Movies", "Last Watched")]
    return {**empty, "is_today": day == today, "checkin": checkin, "journal": journal, "people": people,
            "movies": movies}
