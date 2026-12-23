"""Experiences: trips, concerts, dinners worth remembering, and what else happened on those days
(journal, people met, films), found by date. Pure functions, tested in tests/."""
from __future__ import annotations

import datetime as dt

from . import habits_data
from .hobbies_data import _date, _names, _props, _url

VERDICTS = {"ESSENTIAL": ("Essential", "grass"), "GOOD": ("Good", "blue"), "MEDIUM": ("Medium", "gray")}
LIVING = "Living"         # a longer stay: an Erasmus, an internship
TYPES = {"Travel": "plane", LIVING: "house", "Event": "ticket", "Concert": "music", "Food": "utensils", "Outdoors": "mountain"}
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


def months(start: dt.date | None, end: dt.date | None) -> str:
    """For a longer stay: 'Feb – Jul 2026', 'Oct 2026 – Mar 2027', 'since Oct 2026'."""
    if not start:
        return ""
    if not end:
        return f"since {start:%b %Y}"
    if (start.year, start.month) == (end.year, end.month):
        return f"{start:%b %Y}"
    return f"{start:%b} – {end:%b %Y}" if start.year == end.year else f"{start:%b %Y} – {end:%b %Y}"


def meanwhile(bundle: dict | None, stay: dict, today: dt.date | None = None) -> list[dict]:
    """What you logged inside a longer stay or trip: the experiences that started in it, the first
    one first. (Nothing for an evening out, or for what a longer one is itself inside of.)"""
    last = stay["end"] or (today or dt.date.today()).isoformat()
    return [{"kind": "trip", "title": e["name"], "meta": " · ".join(x for x in (e["when"], e["place"]) if x), "url": e["url"]}
            for e in reversed(experiences(bundle, today))
            if e["type"] != LIVING and e["id"] != stay["id"] and stay["start"] and stay["start"] <= e["start"] <= last
            and (e["end"] or e["start"]) <= last and (stay["type"] == LIVING or stay["end"])
            and (e["start"], e["end"]) != (stay["start"], stay["end"])]


def experiences(bundle: dict | None, today: dt.date | None = None) -> list[dict]:
    """Every experience, the latest first."""
    today = today or dt.date.today()
    out = []
    for r in ((bundle or {}).get("rows", {}) or {}).get("Experiences", []) or []:
        p = _props(r)
        start = _date(p.get("Date"))
        end = _date((p.get("Date") or {}).get("end")) if isinstance(p.get("Date"), dict) else None
        city, country = ", ".join(_names(p.get("City"))), ", ".join(_names(p.get("Country")))
        raw = str(p.get("Verdict") or "")
        label, scheme = VERDICTS.get(raw.upper(), ("", "gray"))
        kind = str(p.get("Type") or "")
        out.append({
            "id": r.get("page_id") or r.get("id") or "", "name": r.get("title") or "Untitled", "url": _url(r),
            "start": start.isoformat() if start else "", "end": end.isoformat() if end else "",
            "when": months(start, end) if kind == LIVING else when(start, end, today), "type": kind, "icon": kind if kind in TYPES else "",
            "city": city, "country": country, "place": ", ".join(x for x in (city, country) if x),
            "people": ", ".join([*_names(p.get("People")), *([str(p["With"])] if p.get("With") else [])]),
            "verdict": label, "verdict_raw": raw, "scheme": scheme, "highlight": str(p.get("Highlight") or "")})
    out.sort(key=lambda x: x["start"], reverse=True)
    return out


def names(bundle: dict | None, database: str) -> list[str]:
    return sorted((r.get("title") or "" for r in ((bundle or {}).get("rows", {}) or {}).get(database, []) or []
                   if r.get("title")), key=str.lower)


def during(habits_bundle: dict | None, start: str, end: str, today: dt.date | None = None) -> list[dict]:
    """What else those days hold: [{kind, title, meta, url}]: journal, people, films."""
    try:
        first = dt.date.fromisoformat(start)
        last = max(first, dt.date.fromisoformat(end)) if end else first
    except ValueError:
        return []
    found: dict[str, list[dict]] = {"journal": [], "people": [], "movies": []}
    for i in range(min((last - first).days + 1, MOST_DAYS)):
        day = first + dt.timedelta(days=i)
        view = habits_data.day_view(habits_bundle, day.isoformat(), today)
        for kind in found:
            found[kind] += [{"kind": kind, "title": x["title"], "meta": x["meta"], "url": x["url"]} for x in view[kind]]
    return found["journal"] + found["people"] + found["movies"]


def changes(form: dict, item: str, countries: list[str], cities: dict[str, str], people: list[str]) -> list[dict]:
    """The form as changes for the server's `propose`. A country or city you don't have yet is added first;
    names found in People are linked, the others go in With."""
    known = {n.lower(): n for n in people}
    typed = [n.strip() for n in form.get("people", "").split(",") if n.strip()]
    linked = [known[n.lower()] for n in typed if n.lower() in known]
    others = [n for n in typed if n.lower() not in known]
    start, end = form.get("start", ""), form.get("end", "")
    props = {"Name": form["name"].strip(), "Type": form.get("type", ""),
             "Verdict": form.get("verdict", ""), "Highlight": form.get("highlight", "").strip(),
             "With": ", ".join(others), "People": linked,
             "Date": {"start": start, "end": end if end > start else None} if start else ""}
    from .places_data import add_places
    out, props["City"], props["Country"] = add_places(form.get("city", ""), form.get("country", ""), cities, countries,
                                                      "LIVED" if form.get("type") == LIVING else "VISITED")
    if not item:
        props = {k: v for k, v in props.items() if v not in ("", [], None)}
        return [*out, {"operation": "CREATE", "database": "Experiences", "properties": props}]
    props = {k: (None if v == "" else v) for k, v in props.items()}
    return [*out, {"operation": "UPDATE", "database": "Experiences", "item": item, "properties": props}]
