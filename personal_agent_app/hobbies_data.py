"""Hobbies: your Hobbies, Books and Movies, ready to show, with the habit each hobby is
linked to (from the Habits data). Pure functions, tested in tests/."""
from __future__ import annotations

import datetime as dt
import re
from collections import Counter

from . import habits_data
from .theme import C

STATUS = {"ACTIVE": ("Active", "grass"), "INTERESTED": ("Want to try", "blue"), "PAUSED": ("Paused", "gray")}
GROUPS = [("ACTIVE", "Active"), ("INTERESTED", "Want to try"), ("PAUSED", "Paused")]
CATEGORY_COLOURS = {"INTELLECTUAL": C["azure"], "PHYSICAL": C["green"], "EXPLORATION": C["peach"],
                    "CREATIVE": C["rose"], "SOCIAL": C["rose"]}
SHELVES = [("reading", "Reading now"), ("want to read", "Want to read"), ("finished", "Finished"),
           ("abandoned", "Abandoned")]
VERDICT = {"ESSENTIAL": ("Essential", "grass"), "GOOD": ("Good", "blue"), "MEDIUM": ("Medium", "gray"),
           "BAD": ("Bad", "red")}


def _url(r: dict) -> str:
    pid = (r.get("page_id") or "").replace("-", "")
    return f"https://www.notion.so/{pid}" if re.fullmatch(r"[0-9a-f]{32}", pid) else ""


def _props(r: dict) -> dict:
    return r.get("properties", {}) or {}


def _names(value) -> list[str]:
    if isinstance(value, list):
        return [str(v) for v in value if v and not str(v).startswith("(unknown ")]             # (linked to something deleted)
    return [str(value)] if value else []


def stars(rating) -> str:
    """4 → ★★★★, 3.5 → ★★★½."""
    try:
        r = float(rating)
    except (TypeError, ValueError):
        return ""
    whole = int(r)
    return "★" * whole + ("½" if r - whole >= 0.5 else "")


def _date(value) -> dt.date | None:
    start = value.get("start") if isinstance(value, dict) else value
    try:
        return dt.date.fromisoformat(str(start)[:10]) if start else None
    except ValueError:
        return None


def _week(done: set[dt.date], monday: dt.date, today: dt.date) -> dict:
    """One square: how many days it was done that week, and what hovering it says."""
    sunday = monday + dt.timedelta(days=6)
    days = sorted(d for d in done if monday <= d <= sunday)
    when = "This week" if sunday >= today else "Last week" if (today - sunday).days <= 7 else (
        f"{monday.day}–{sunday.day} {sunday:%b}" if monday.month == sunday.month
        else f"{monday.day} {monday:%b} – {sunday.day} {sunday:%b}")
    if days:
        tip = f"{when}: {len(days)} day{'s' if len(days) != 1 else ''} ({', '.join(f'{d:%a} {d.day}' for d in days)})"
    elif not done or sunday < min(done):
        tip = f"{when}: before the first time you logged it"
    else:
        tip = f"{when}: not logged"
    return {"n": len(days), "tip": tip, "from": f"{monday.day} {monday:%b}"}


def _habit_states(habits_bundle: dict | None, today: dt.date) -> dict[str, dict]:
    """Each habit by name: its slug, colour and how long since it was last done."""
    view = habits_data.analyze(habits_bundle, today) if habits_bundle else {"has_data": False}
    if not view.get("has_data"):
        return {}
    out = {}
    for h in view["_judged"]:
        since = h.get("since")
        text = ("never done" if since is None else "done today" if since == 0 else "yesterday" if since == 1
                else f"{since}d ago")
        level = h.get("level")
        # the last 12 weeks (Monday to Sunday), the current one last: how many days it was done in each
        monday = today - dt.timedelta(days=today.weekday())
        done = {d for d, v in h["logs"] if v > 0}
        weeks = [_week(done, monday - dt.timedelta(weeks=w), today) for w in range(11, -1, -1)]
        month = sum(1 for d in done if 0 <= (today - d).days < 30)
        scheme = {0: "red", 1: "amber"}.get(level, "gray") if h["kind"] != "NEGATIVE" else "gray"
        out[habits_data._norm(h["name"])] = {"name": h["name"], "slug": habits_data.slug(h["name"]),
                                             "colour": h.get("colour", C["muted"]), "text": text,
                                             "scheme": scheme, "weeks": weeks, "month": month}
    return out


def analyze(bundle: dict | None, habits_bundle: dict | None = None, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    rows = (bundle or {}).get("rows", {}) or {}
    if not rows.get("Hobbies") and not rows.get("Books") and not rows.get("Movies"):
        return {"has_data": False}
    habits = _habit_states(habits_bundle, today)

    books = rows.get("Books", []) or []
    movies = rows.get("Movies", []) or []
    reading_now = sum(1 for b in books if str(_props(b).get("Status") or "").lower() == "reading")
    ratings = [float(_props(m)["Rating"]) for m in movies if isinstance(_props(m).get("Rating"), (int, float))]
    avg = sum(ratings) / len(ratings) if ratings else 0.0

    hobbies = []
    for r in rows.get("Hobbies", []) or []:
        p = _props(r)
        status = str(p.get("Status") or "").upper()
        label, scheme = STATUS.get(status, (status.title() or "—", "gray"))
        category = str(p.get("Category") or "").upper()
        colour = CATEGORY_COLOURS.get(category, C["sand"])
        icon = r.get("icon") or {}
        kind, value = (("emoji", icon["emoji"]) if icon.get("emoji") else
                       ("notion", icon["notion"]) if icon.get("notion") else ("none", ""))
        linked = [habits[habits_data._norm(n)] for n in _names(p.get("Habits")) if habits_data._norm(n) in habits]
        h = linked[0] if linked else {}
        name = r.get("title") or "Untitled"
        key = name.lower()
        extra = (f"{reading_now} book{'s' if reading_now != 1 else ''} on the go" if "read" in key and books else
                 f"{len(movies)} films · {avg:.1f}★ on average" if ("movie" in key or "film" in key) and movies
                 else "")
        hobbies.append({"name": name, "url": _url(r), "status": status, "status_label": label, "scheme": scheme,
                        "category": category.title(), "colour": colour, "icon_kind": kind, "icon": value,
                        "goal": ", ".join(_names(p.get("Goals"))), "extra": extra,
                        "habit_name": h.get("name", ""), "habit_slug": h.get("slug", ""),
                        "weeks": [{"tip": w["tip"], "colour": colour + ("14", "66", "aa", "ff")[min(w["n"], 3)]}
                                  for w in h.get("weeks", [])],
                        "weeks_from": h["weeks"][0]["from"] if h else "",
                        "lately": f"{h['month']}× in 30 days" if h else "",
                        "habit_text": h.get("text", ""), "habit_scheme": h.get("scheme", "gray")})
    order = {s: i for i, (s, _) in enumerate(GROUPS)}
    hobbies.sort(key=lambda x: (order.get(x["status"], 9), x["name"].lower()))
    groups = [{"title": title, "hobbies": [x for x in hobbies if x["status"] == s]} for s, title in GROUPS]
    others = [x for x in hobbies if x["status"] not in order]
    if others:
        groups.append({"title": "Other", "hobbies": others})
    groups = [g for g in groups if g["hobbies"]]

    shelves = []
    for key, title in SHELVES:
        items = []
        for b in books:
            p = _props(b)
            if str(p.get("Status") or "").lower() != key:
                continue
            verdict, vscheme = VERDICT.get(str(p.get("Verdict") or "").upper(), ("", "gray"))
            items.append({"title": b.get("title") or "Untitled", "author": str(p.get("Author") or ""),
                          "verdict": verdict, "scheme": vscheme,
                          "category": str(p.get("Category") or "").replace("-", " ").title(), "url": _url(b)})
        items.sort(key=lambda x: x["title"].lower())
        shelves.append({"title": title, "count": len(items), "books": items})

    films = []
    for m in movies:
        p = _props(m)
        day = _date(p.get("Last Watched"))
        poster = next((u for u in _names(p.get("Poster")) if u.startswith("https://")), "")
        year = p.get("Year")
        runtime = p.get("Runtime")
        meta = " · ".join(x for x in [str(int(year)) if isinstance(year, (int, float)) else "",
                                       ", ".join(_names(p.get("Director"))),
                                       f"{int(runtime)} min" if isinstance(runtime, (int, float)) else ""] if x)
        films.append({"title": m.get("title") or "Untitled", "url": _url(m), "stars": stars(p.get("Rating")),
                      "poster": poster, "meta": meta,
                      "date": f"{day.day} {day:%b}" + (f" {day.year}" if day.year != today.year else "") if day
                      else "", "iso": day.isoformat() if day else "", "comment": str(p.get("Comment") or "")})
    films.sort(key=lambda f: (f["iso"] == "", f["iso"]), reverse=False)
    films = [f for f in films if f["iso"]][::-1] + [f for f in films if not f["iso"]]
    month_start = today.replace(day=1)
    per_month = Counter(f["iso"][:7] for f in films if f["iso"])
    months = []
    d = month_start
    for _ in range(6):
        months.append({"month": f"{d:%b}", "films": per_month.get(f"{d:%Y-%m}", 0)})
        d = (d - dt.timedelta(days=1)).replace(day=1)
    by_stars = Counter(int(r) for r in ratings)
    active = sum(1 for x in hobbies if x["status"] == "ACTIVE")
    return {
        "has_data": True,
        "subtitle": f"{active} active {'hobby' if active == 1 else 'hobbies'}" if hobbies else f"{len(books)} books",
        "groups": groups,
        "shelves": shelves, "books": len(books),
        "films": films, "film_count": len(films), "avg": f"{avg:.1f}" if ratings else "–",
        "this_month": per_month.get(f"{today:%Y-%m}", 0),
        "per_month": months[::-1],
        "ratings": [{"stars": "★" * s, "films": by_stars.get(s, 0)} for s in range(5, 0, -1)],
    }
