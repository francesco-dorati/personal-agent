"""About me: from the saved "about" bundle (rows and pages as the server returns them)
to what the pages show. Pure Python; `analyze(bundle)` returns plain dicts with
ready-to-show text and colours. Ported from the terminal app's data.py."""
from __future__ import annotations

import datetime as dt
import re

from .theme import C

DIRECTIONS = [("Personal", "personal", C["rose"], "heart"),
              ("Professional", "professional", C["teal"], "briefcase"),
              ("Academic", "academic", C["azure"], "graduation-cap"),
              ("Financial", "financial", C["green"], "wallet")]
HORIZONS = [("short", "Short-term", C["amber"]), ("medium", "Medium-term", C["teal"]),
            ("long", "Long-term", C["azure"])]
GROUP_COLOURS = {"Personal": C["rose"], "Health": C["green"], "Professional": C["teal"],
                 "Academic": C["azure"], "Finance": C["sand"], "Financial": C["sand"], "Family": C["peach"]}
SPARE = [C["orange"], C["amber"], C["peach"], C["sand"]]
LEVEL = {"native": 5, "c2": 5, "c1": 4, "b2": 3, "b1": 2, "a2": 1, "a1": 1}
STRENGTH = {"strong": 3, "medium": 2, "light": 1}
TIMELINE_MONTHS = 12


# ── markdown pages → sections ──────────────────────────────────────────────

def sections(markdown: str) -> list[tuple[str, list[tuple[str, str]]]]:
    """Split page text into (heading, items): ("p", text) paragraphs, ("b", text) bullets,
    ("s", text) sub-bullets. A short line ending in ':' followed by bullets is a heading."""
    out: list[tuple[str, list[tuple[str, str]]]] = []
    heading, items = "", []

    def flush():
        nonlocal items
        if items:
            out.append((heading, items))
        items = []

    lines = [l.rstrip() for l in (markdown or "").splitlines()]
    for i, raw in enumerate(lines):
        line = raw.strip()
        if not line or line.startswith("[database") or line in ("l",):
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", line)
        nxt = next((l.strip() for l in lines[i + 1:] if l.strip()), "")
        if m:
            flush()
            heading = m.group(2).strip()
            continue
        if line.endswith(":") and nxt.startswith(("-", "*", "•")) and len(line) < 60:
            flush()
            heading = line[:-1].strip()
            continue
        b = re.match(r"^(\s*)[-*•]\s+(.*)", raw)
        if b:
            items.append(("s" if len(b.group(1)) >= 2 else "b", b.group(2).strip()))
        else:
            items.append(("p", line))
    flush()
    return out


def first_paragraph(markdown: str) -> str:
    for _, items in sections(markdown):
        for kind, text in items:
            if kind == "p" and not text.lower().startswith("a short general introduction"):
                return text
    return ""


# ── helpers ────────────────────────────────────────────────────────────────

def _title(s) -> str:
    return str(s or "").replace("_", " ").title().replace("-Term", "-term")


def _active(rows: list[dict]) -> list[dict]:
    return [r for r in rows if str((r.get("properties") or {}).get("Status") or "ACTIVE").upper() == "ACTIVE"]


def _day(value) -> dt.date | None:
    stamp = value.get("start") if isinstance(value, dict) else None
    try:
        return dt.date.fromisoformat(stamp[:10]) if stamp else None
    except ValueError:
        return None


def _clip(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def _icon_for(text: str) -> str:
    low = text.lower()
    if any(w in low for w in ("living", "based", "moving", "home")):
        return "map-pin"
    if any(w in low for w in ("msc", "bsc", "phd", "university", "studying", "degree", "school")):
        return "graduation-cap"
    return "flask-conical"


# ── the profile page ───────────────────────────────────────────────────────

def _profile(page: dict | None) -> tuple[dict, dict[str, str]]:
    content = (page or {}).get("content", "")
    secs = sections(content)

    def get(name):
        return next((items for h, items in secs if h.lower().startswith(name)), [])

    identity, langs, name, extra = [], [], "", ""
    for _, text in get("identity"):
        if ":" in text and len(text.split(":", 1)[0]) <= 18:
            key, value = (t.strip() for t in text.split(":", 1))
            if key.lower().startswith("language"):
                for part in value.split(","):
                    m = re.match(r"\s*([^()]+?)\s*\(([^)]+)\)", part)
                    lang, level = (m.group(1), m.group(2)) if m else (part.strip(), "")
                    if lang:
                        langs.append({"name": lang, "level": level, "dots": LEVEL.get(level.lower(), 3)})
            else:
                identity.append({"key": key, "value": value})
        elif not name:
            name, _, extra = (t.strip() for t in text.partition(","))
        else:
            identity.append({"key": "", "value": text})
    if extra:
        identity.insert(0, {"key": "", "value": extra})
    now = []
    for _, text in get("currently") or get("right now"):
        title, _, sub = text.partition(":")
        now.append({"icon": _icon_for(text), "title": title.strip(), "sub": sub.strip()})
    stage = next((i["value"] for i in identity if i["key"].lower() == "life stage"), "")
    summaries = {}
    for h, items in secs:
        for label, *_ in DIRECTIONS:
            if h.lower().startswith(label.lower()):
                summaries[label] = " ".join(t for k, t in items if k == "p")
    profile = {
        "name": name or "You",
        "tagline": stage or first_paragraph(content),
        "chips": [{"icon": n["icon"], "text": _clip(n["title"], 42)} for n in now],
        "identity": [i for i in identity if i["key"].lower() != "life stage"],
        "languages": langs,
        "now": now,
    }
    return profile, summaries


# ── everything ─────────────────────────────────────────────────────────────

def analyze(bundle: dict | None, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    if not bundle or not (bundle.get("rows") or bundle.get("pages")):
        return {"has_data": False}
    rows, pages = bundle.get("rows", {}) or {}, bundle.get("pages", {}) or {}
    profile, summaries = _profile(pages.get("Profile"))

    directions = []
    for label, key, colour, icon in DIRECTIONS:
        page = pages.get(f"{label} Direction")
        if not page:
            directions.append({"key": key, "name": label, "colour": colour, "icon": icon, "found": False,
                               "summary": "No page yet.", "sections": [], "count": ""})
            continue
        content = page.get("content", "")
        secs = [{"heading": h or "Notes", "bullets": [{"kind": k, "text": t} for k, t in items]}
                for h, items in sections(content)]
        n = sum(len(s["bullets"]) for s in secs)
        directions.append({"key": key, "name": label, "colour": colour, "icon": icon, "found": True,
                           "summary": _clip(summaries.get(label) or first_paragraph(content) or "No summary yet.", 170),
                           "sections": secs, "count": f"{len(secs)} section{'s' if len(secs) != 1 else ''} · {n} notes"})

    # priorities
    prios = []
    for r in _active(rows.get("Priorities", [])):
        p = r.get("properties", {})
        horizon = (str(p.get("Horizon") or "").split("-")[0].lower() or "long")
        prios.append({"group": _title(p.get("Group")) or "Other", "rank": int(p.get("Rank") or 99),
                      "title": r.get("title") or "Untitled", "horizon": horizon if horizon in ("short", "medium", "long") else "long",
                      "desc": p.get("Description") or ""})
    group_names = []
    for g in [*GROUP_COLOURS, *sorted({p["group"] for p in prios})]:
        if g in {p["group"] for p in prios} and g not in group_names:
            group_names.append(g)
    spare = list(SPARE)
    colours = {g: GROUP_COLOURS.get(g) or (spare.pop(0) if spare else C["muted"]) for g in group_names}
    total = len(prios) or 1
    horizons = [{"name": name, "colour": col, "count": sum(1 for p in prios if p["horizon"] == h),
                 "width": f"{100 * sum(1 for p in prios if p['horizon'] == h) / total:.1f}%"}
                for h, name, col in HORIZONS]
    groups = []
    for g in group_names:
        items = sorted((p for p in prios if p["group"] == g), key=lambda p: p["rank"])
        groups.append({
            "group": g, "colour": colours[g], "count": len(items), "top": items[0]["title"] if items else "",
            "bullets": [{"rank": str(p["rank"]), "title": p["title"], "desc": p["desc"],
                       "horizon": next(n for h, n, _ in HORIZONS if h == p["horizon"])} for p in items],
            "cells": [[{"rank": str(p["rank"]), "title": p["title"]} for p in items if p["horizon"] == h]
                      for h, _, _ in HORIZONS],
        })

    # limits on a 12-month timeline
    months = []
    y, m = today.year, today.month
    for _ in range(TIMELINE_MONTHS):
        months.append(dt.date(y, m, 1))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    limits = []
    for r in _active(rows.get("Constraints", [])):
        p = r.get("properties", {})
        period = p.get("Period") if isinstance(p.get("Period"), dict) else {}
        start = _day(period)
        end = _day({"start": period.get("end")}) if period.get("end") else start
        cells = []
        for mo in months:
            if start is None:
                cells.append("ongoing")
            else:
                inside = dt.date(start.year, start.month, 1) <= mo <= (end or start)
                cells.append("on" if inside else "off")
        when = ("ongoing" if start is None else
                f"{start:%b %Y} → {end:%b %Y}" if end and end != start else f"{start:%-d %b %Y}")
        limits.append({"title": r.get("title") or "Untitled", "text": p.get("Description") or "",
                       "hardness": _title(p.get("Hardness")) or "Hard", "when": when,
                       "applies": p.get("Applies to") or "", "unless": p.get("Break Condition") or "",
                       "cells": [{"state": c, "colour": C["red"] if c == "on" else C["line"] if c == "off" else "#8a4b45"}
                                 for c in cells]})

    prefs = [{"title": r.get("title") or "Untitled", "desc": r["properties"].get("Description") or "",
              "strength": _title(r["properties"].get("Strength")) or "Medium",
              "dots": STRENGTH.get(str(r["properties"].get("Strength") or "medium").lower(), 2),
              "applies": r["properties"].get("Applies to") or ""}
             for r in _active(rows.get("Preferences", []))]
    rules = [{"title": r.get("title") or "Untitled", "desc": r["properties"].get("Description") or ""}
             for r in _active(rows.get("Operating Rules", []))]

    return {
        "has_data": True,
        "profile": profile,
        "directions": directions,
        "priorities_total": len(prios),
        "horizons": horizons,
        "groups": groups,
        "months": [mo.strftime("%b") for mo in months],
        "limits": limits,
        "preferences": prefs,
        "rules": rules,
        "missing": bundle.get("missing", []),
    }
