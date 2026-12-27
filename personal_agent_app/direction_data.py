"""Direction: the ways your life could go from here, the decisions between them, and your goals.
From Open Questions, Goals and Areas, with the open applications. Pure functions, tested in tests/."""
from __future__ import annotations

import datetime as dt
import re

from .hobbies_data import _date, _names, _props, _url
from .network_data import CATEGORIES, CATEGORY_COLOURS, _key, _word, away, day, rows
from .theme import C

SOON = 14
EVERY = {"weekly": 7, "bi-weekly": 14, "monthly": 31, "six-months": 183}
PROGRESS = {"ON-TRACK": ("On track", C["green"]), "AT-RISK": ("At risk", C["amber"]), "OFF-TRACK": ("Off track", C["red"])}


# ── decisions ─────────────────────────────────────────────────────────────

def loops(needs: dict[str, list[str]]) -> list[list[str]]:
    """Questions that wait on each other, so none of them can be the first."""
    def reach(a: str) -> set[str]:
        seen, todo = set(), list(needs.get(a, []))
        while todo:
            x = todo.pop()
            if x in needs and x not in seen:
                seen.add(x)
                todo += needs[x]
        return seen
    all_, out = {a: reach(a) for a in needs}, []
    for a in needs:
        ring = [b for b in needs if b in all_[a] and a in all_[b]]
        if len(ring) > 1 and ring not in out:
            out.append(ring)
    return out


def _options(text: str) -> list[str]:
    """'finishing MSc, switching to PhD' → ['Finishing MSc', 'Switching to PhD']."""
    parts = [x.strip() for x in re.split(r"[,;\n](?![^(]*\))", text) if x.strip()]
    if len(parts) == 1:
        parts = [x.strip() for x in re.split(r"\s+or\s+", parts[0])]
    return [x[0].upper() + x[1:] for x in parts if x]


def decisions(bundle: dict | None, opps: list[dict], today: dt.date | None = None) -> dict:
    """{open, decided, loops}. Open: the nearest date first, then decisions before things you're only exploring."""
    today = today or dt.date.today()
    open_, decided = [], []
    for r in rows(bundle, "Open Questions"):
        p, status, title = _props(r), str(_props(r).get("Status") or "").upper(), r.get("title") or ""
        if not status and not any(p.get(k) for k in ("Summary", "Options", "Current Leaning", "Kind")):
            continue                                # an empty row, made by accident
        by, on = _date(p.get("Decide By")), _date(p.get("Resolved On"))
        one = {"id": _key(r), "name": title, "url": _url(r), "status": status, "exploring": p.get("Kind") == "EXPLORATION",
               "summary": str(p.get("Summary") or ""), "leaning": str(p.get("Current Leaning") or ""),
               "options": _options(str(p.get("Options") or "")),
               "by": by.isoformat() if by else "", "by_label": day(by, today), "away": away(by, today),
               "late": bool(by and by < today), "soon": bool(by and 0 <= (by - today).days <= SOON),
               "needs": _names(p.get("Depends On")), "answer": str(p.get("Resolution") or ""), "on": day(on, today),
               "on_iso": on.isoformat() if on else "", "again": str(p.get("Revisit if") or ""),
               "opps": [o["name"] for o in opps if o["stage"] and title in o["questions"]]}
        (decided if status == "RESOLVED" else open_).append(one)
    names = {q["name"] for q in open_}
    for q in open_:
        q["needs"] = [n for n in q["needs"] if n in names]          # an answered one holds nothing up
        q["parked"] = q["status"] == "PARKED"
    open_.sort(key=lambda q: (q["parked"], q["by"] or "9999", q["exploring"], q["name"].lower()))
    decided.sort(key=lambda q: q["on_iso"], reverse=True)
    return {"open": open_, "decided": decided, "loops": loops({q["name"]: q["needs"] for q in open_ if not q["parked"]})}


# ── goals ─────────────────────────────────────────────────────────────────

def goals(bundle: dict | None, today: dt.date | None = None) -> dict:
    """{attention, fine, later}: past their date, off track or due for a look; the others; not started."""
    today = today or dt.date.today()
    out: dict[str, list[dict]] = {"attention": [], "fine": [], "later": []}
    for r in rows(bundle, "Goals"):
        p = _props(r)
        status = str(p.get("Status") or "").upper()
        if status in ("ACHIEVED", "ABANDONED"):
            continue
        target, seen = _date(p.get("Target Date")), _date(p.get("Last Reviewed"))
        every = EVERY.get(str(p.get("Review Frequency") or ""), 0)
        started = status not in ("NOT-STARTED", "PAUSED")
        progress = str(p.get("Progress") or "")
        label, colour = PROGRESS.get(progress, ("", C["muted"]))
        late = bool(started and target and target < today)
        stale = bool(started and every and (seen is None or (today - seen).days > every))
        why = (f"Its date passed {away(target, today)}" if late else label if progress in ("AT-RISK", "OFF-TRACK") and started
               else f"Last looked at {away(seen, today)}" if stale and seen else "Never looked at" if stale else "")
        one = {"id": _key(r), "name": r.get("title") or "Untitled", "url": _url(r), "status": status, "kind": _word(p.get("Kind")),
               "progress": progress, "label": label, "colour": colour, "target": target.isoformat() if target else "",
               "target_label": day(target, today), "away": away(target, today), "late": late, "why": why,
               "success": str(p.get("Success Criteria") or p.get("Summary") or ""), "habits": _names(p.get("Habit")),
               "priorities": _names(p.get("Priorities"))}
        out["later" if not started else "attention" if why else "fine"].append(one)
    for v in out.values():
        v.sort(key=lambda g: g["target"] or "9999")
    return out


# ── the paths ahead ───────────────────────────────────────────────────────

def paths(bundle: dict | None, opps: list[dict], today: dt.date | None = None) -> dict:
    """One line of time. `now`: the areas with an end; `next`: each kind of open application, with its dates and
    from when it could start; `goals`: their target dates. Positions are percentages of the line."""
    today = today or dt.date.today()
    first = today.replace(day=1)
    now, dates = [], []
    for r in rows(bundle, "Areas"):
        p = _props(r)
        period = p.get("Period") if isinstance(p.get("Period"), dict) else {}
        end = _date((period or {}).get("end"))
        if str(p.get("Status") or "ACTIVE").upper() == "ACTIVE" and end and end >= today:
            now.append((max(_date(period) or first, first), end, r.get("title") or "Untitled", _url(r)))
            dates.append(end)
    kinds: dict[str, list[dict]] = {}
    for o in opps:
        if o["stage"] and not o["missed"]:
            kinds.setdefault(o["category"], []).append(o)
            dates += [d for d in (_date(o["starts"]), _date(o["date"])) if d]
    open_goals = [g for v in goals(bundle, today).values() for g in v if g["target"] >= today.isoformat()]
    dates += [_date(g["target"]) for g in open_goals]
    n = min(24, max(9, max(((d.year - first.year) * 12 + d.month - first.month + 2 for d in dates), default=9)))
    starts = [dt.date(*(lambda q, m: (q, m + 1, 1))(*divmod(first.year * 12 + first.month - 1 + i, 12))) for i in range(n + 1)]
    span = (starts[-1] - first).days

    def at(d: dt.date) -> float:
        return round(100 * min(1, max(0, (d - first).days / span)), 2)
    lanes = [{"title": title, "note": f"until {day(end, today)}", "colour": C["teal"], "left": f"{at(a)}%",
              "width": f"{max(1.5, at(end) - at(a)):.2f}%", "open": False, "marks": [], "url": url, "count": 0}
             for a, end, title, url in sorted(now, key=lambda x: x[1])]
    later = []
    for kind, found in kinds.items():
        begin = sorted(d for o in found if (d := _date(o["starts"])))
        marks = [{"at": f"{at(d)}%", "title": f"{o['name']}: {o['date_label']}", "id": o["id"]} for o in found if (d := _date(o["date"])) and d >= first]
        note = f"could start {begin[0]:%b %Y}" if begin else "no start date yet"
        later.append({"title": CATEGORIES.get(kind, _word(kind) or "Other"), "note": note, "colour": CATEGORY_COLOURS.get(kind, C["muted"]),
                      "left": f"{at(begin[0])}%" if begin else "0%", "width": f"{100 - at(begin[0]):.2f}%" if begin else "0%",
                      "open": True, "marks": marks, "url": "", "count": len(found), "_": begin[0] if begin else dt.date.max})
    later.sort(key=lambda x: x.pop("_"))
    step = 1 if n <= 12 else 2 if n <= 18 else 3
    return {"months": [{"label": f"{d:%b}" + (f" {d.year}" if i == 0 or d.month <= step and i else ""), "at": f"{at(d)}%"}
                       for i, d in enumerate(starts[:-1]) if i % step == 0],
            "today": f"{at(today)}%", "now": lanes, "next": later,
            "goals": [{"at": f"{at(_date(g['target']))}%", "title": f"{g['name']}: {g['target_label']}", "id": g["id"]} for g in open_goals]}


# ── changes ───────────────────────────────────────────────────────────────

def decide(item: str, answer: str, today: dt.date) -> dict:
    return {"operation": "UPDATE", "database": "Open Questions", "item": item,
            "properties": {"Status": "RESOLVED", "Resolution": answer.strip(), "Resolved On": today.isoformat()}}


def review_goal(item: str, today: dt.date, **values) -> dict:
    """Any change to a goal also counts as having looked at it."""
    return {"operation": "UPDATE", "database": "Goals", "item": item, "properties": {**values, "Last Reviewed": today.isoformat()}}
