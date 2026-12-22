"""Experiences: trips, concerts, dinners worth remembering, and what else happened on those days
(journal, people met, habits, films), found by date. Pure functions, tested in tests/."""
from __future__ import annotations

import datetime as dt

from . import habits_data
from .hobbies_data import _date, _names, _props, _url

VERDICTS = {"ESSENTIAL": ("Essential", "grass"), "GOOD": ("Good", "blue"), "MEDIUM": ("Medium", "gray")}
TYPES = {"Travel": "plane", "Event": "ticket", "Concert": "music", "Food": "utensils", "Outdoors": "mountain"}
MOST_DAYS = 60


def when(start: dt.date | None, end: dt.date | None, today: dt.date) -> str:
    """'19–20 Dec', '28 Apr – 2 May', '5 Mar 2025'."""
    if not start:
        return ""
    year = f" {(end or start).year}" if (end or start).year != today.year else ""
    if not end or end <= start:
        return f"{start.day} {start:%b}{year}"
    if (start.month, start.year) == (end.month, end.year):
        return f"{start.day}–{end.day} {start:%b}{year}"
    return f"{start.day} {start:%b} – {end.day} {end:%b}{year}"


def experiences(bundle: dict | None, today: dt.date | None = None) -> list[dict]:
    """Every experience, the latest first."""
    today = today or dt.date.today()
    out = []
    for r in ((bundle or {}).get("rows", {}) or {}).get("Experiences", []) or []:
        p = _props(r)
        start = _date(p.get("Date"))
        end = _date((p.get("Date") or {}).get("end")) if isinstance(p.get("Date"), dict) else None
        city, country = str(p.get("City") or ""), ", ".join(_names(p.get("Country")))
        raw = str(p.get("Verdict") or "")
        label, scheme = VERDICTS.get(raw.upper(), ("", "gray"))
        kind = str(p.get("Type") or "")
        out.append({
            "id": r.get("page_id") or r.get("id") or "", "name": r.get("title") or "Untitled", "url": _url(r),
            "start": start.isoformat() if start else "", "end": end.isoformat() if end else "",
            "when": when(start, end, today), "type": kind, "icon": kind if kind in TYPES else "",
            "city": city, "country": country, "place": ", ".join(x for x in (city, country) if x),
            "people": ", ".join([*_names(p.get("People")), *([str(p["With"])] if p.get("With") else [])]),
            "verdict": label, "verdict_raw": raw, "scheme": scheme, "highlight": str(p.get("Highlight") or "")})
    out.sort(key=lambda x: x["start"], reverse=True)
    return out


def names(bundle: dict | None, database: str) -> list[str]:
    return sorted((r.get("title") or "" for r in ((bundle or {}).get("rows", {}) or {}).get(database, []) or []
                   if r.get("title")), key=str.lower)


def during(habits_bundle: dict | None, start: str, end: str, today: dt.date | None = None) -> list[dict]:
    """What else those days hold: [{kind, title, meta, url}]: journal, people, films, then habits
    (each once, with how many days). Habits to avoid are left out."""
    try:
        first = dt.date.fromisoformat(start)
        last = max(first, dt.date.fromisoformat(end)) if end else first
    except ValueError:
        return []
    found: dict[str, list[dict]] = {"journal": [], "people": [], "movies": []}
    habits: dict[str, int] = {}
    for i in range(min((last - first).days + 1, MOST_DAYS)):
        day = first + dt.timedelta(days=i)
        view = habits_data.day_view(habits_bundle, day.isoformat(), today)
        for kind in found:
            found[kind] += [{"kind": kind, "title": x["title"], "meta": x["meta"], "url": x["url"]} for x in view[kind]]
        for h in view["items"]:
            if h["done"] and not h["limit"]:
                habits[h["name"]] = habits.get(h["name"], 0) + 1
    return found["journal"] + found["people"] + found["movies"] + [
        {"kind": "habit", "title": name, "meta": f"{n} days" if n > 1 else "", "url": ""}
        for name, n in sorted(habits.items(), key=lambda kv: (-kv[1], kv[0].lower()))]


def changes(form: dict, item: str, places: list[str], people: list[str]) -> list[dict]:
    """The form as changes for the server's `propose`. A country not in Places yet is added first;
    names found in People are linked, the others go in With."""
    known = {n.lower(): n for n in people}
    typed = [n.strip() for n in form.get("people", "").split(",") if n.strip()]
    linked = [known[n.lower()] for n in typed if n.lower() in known]
    others = [n for n in typed if n.lower() not in known]
    start, end = form.get("start", ""), form.get("end", "")
    props = {"Name": form["name"].strip(), "City": form.get("city", "").strip(), "Type": form.get("type", ""),
             "Verdict": form.get("verdict", ""), "Highlight": form.get("highlight", "").strip(),
             "With": ", ".join(others), "People": linked,
             "Date": {"start": start, "end": end if end > start else None} if start else ""}
    out = []
    country = form.get("country", "").strip()
    match = next((p for p in places if p.lower() == country.lower()), "")
    if country and not match:
        out.append({"operation": "CREATE", "database": "Places", "properties": {"Name": country}})
    props["Country"] = [match or "$1"] if country else []
    if not item:
        props = {k: v for k, v in props.items() if v not in ("", [], None)}
        return [*out, {"operation": "CREATE", "database": "Experiences", "properties": props}]
    props = {k: (None if v == "" else v) for k, v in props.items()}
    return [*out, {"operation": "UPDATE", "database": "Experiences", "item": item, "properties": props}]
