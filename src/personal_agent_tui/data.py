"""Turn what the server returns into what the pages show.

`about()` gives the About me page its data: live (last fetch, from the cache)
when the app is connected, the sample data otherwise. Same shape either way,
so the page doesn't care where it came from.
"""
from __future__ import annotations

import re
import types

from rich.markup import escape

from . import live, mock

DIRECTION_ORDER = [("Personal", "rose", "heart"), ("Professional", "teal", "work"),
                   ("Academic", "azure", "study"), ("Financial", "green", "money")]


# ── markdown pages → sections ───────────────────────────────────────────────

def sections(markdown: str) -> list[tuple[str, list[tuple[str, str]]]]:
    """Split page text into (heading, items). Items are ("p", text) paragraphs,
    ("b", text) bullets and ("s", text) sub-bullets. A line ending in ':' that
    is followed by bullets counts as a heading, as people write them."""
    out: list[tuple[str, list[tuple[str, str]]]] = []
    heading, items = "", []

    def flush():
        nonlocal items
        if items:
            out.append((heading, items))
        items = []

    lines = [l.rstrip() for l in markdown.splitlines()]
    for i, raw in enumerate(lines):
        line = raw.strip()
        if not line or line.startswith("[database") or line in ("l",):
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", line)
        nxt = next((l.strip() for l in lines[i + 1:] if l.strip()), "")
        if m:
            flush(); heading = m.group(2).strip()
            continue
        if line.endswith(":") and nxt.startswith(("-", "*", "•")) and len(line) < 60:
            flush(); heading = line[:-1].strip()
            continue
        b = re.match(r"^(\s*)[-*•]\s+(.*)", raw)
        if b:
            items.append(("s" if len(b.group(1)) >= 2 else "b", b.group(2).strip()))
        else:
            items.append(("p", line))
    flush()
    return out


def first_paragraph(markdown: str) -> str:
    for heading, items in sections(markdown):
        for kind, text in items:
            if kind == "p" and not text.lower().startswith("a short general introduction"):
                return text
    return ""


# ── live rows → page shapes ─────────────────────────────────────────────────

def _title(s: str | None) -> str:
    return (s or "").replace("_", " ").title().replace("-Term", "-term")


def _active(rows: list[dict]) -> list[dict]:
    return [r for r in rows if (r["properties"].get("Status") or "ACTIVE").upper() == "ACTIVE"]


def _date(value) -> str:
    if isinstance(value, dict):
        return (value.get("start") or "")[:10]
    return ""


def _profile(page: dict | None) -> tuple[dict, dict[str, str]]:
    """PROFILE shape, plus the short direction summaries the Profile page holds."""
    secs = sections(page.get("content", "")) if page else []
    get = lambda name: next((items for h, items in secs if h.lower().startswith(name)), [])  # noqa: E731
    identity, langs, name, extra = [], [], "", ""
    for kind, text in get("identity"):
        if ":" in text and len(text.split(":", 1)[0]) <= 18:
            key, value = (t.strip() for t in text.split(":", 1))
            if key.lower().startswith("language"):
                for part in value.split(","):
                    m = re.match(r"\s*([^()]+?)\s*\(([^)]+)\)", part)
                    langs.append((m.group(1), m.group(2)) if m else (part.strip(), ""))
            else:
                identity.append((key, value))
        elif not name:
            name, _, extra = (t.strip() for t in text.partition(","))
        else:
            identity.append(("", text))
    if extra:
        identity.insert(0, ("", extra))
    now = []
    for kind, text in get("currently") or get("right now"):
        low = text.lower()
        key = ("location" if any(w in low for w in ("living", "based", "moving")) else
               "study" if any(w in low for w in ("msc", "bsc", "phd", "university", "studying", "degree")) else "lab")
        title, _, sub = text.partition(":")
        now.append((key, title.strip(), sub.strip()))
    stage = next((v for k, v in identity if k.lower() == "life stage"), "")
    summaries = {}
    for h, items in secs:
        for label, _, _ in DIRECTION_ORDER:
            if h.lower().startswith(label.lower()):
                summaries[label] = " ".join(t for k, t in items if k == "p")
    profile = {
        "name": name or "You",
        "tagline": stage or first_paragraph(page.get("content", "")) if page else "",
        "chips": [(k, (t if len(t) <= 40 else t[:38].rsplit(" ", 1)[0] + "…")) for k, t, _ in now],
        "identity": [(k, v) for k, v in identity if k.lower() != "life stage"],
        "languages": langs,
        "now": now,
    }
    return profile, summaries


def _from_live(payload: dict) -> types.SimpleNamespace:
    rows, pages = payload.get("rows", {}), payload.get("pages", {})
    profile, summaries = _profile(pages.get("Profile"))

    directions = []
    for label, color, icon_key in DIRECTION_ORDER:
        page = pages.get(f"{label} Direction")
        if not page:
            continue
        content = page.get("content", "")
        secs = [(h or "Notes", items) for h, items in sections(content)]
        directions.append({"name": label, "color": color, "icon": icon_key,
                           "summary": summaries.get(label) or first_paragraph(content) or "No summary yet.",
                           "sections": secs})

    priorities = []
    for r in _active(rows.get("Priorities", [])):
        p = r["properties"]
        priorities.append((_title(p.get("Group")) or "Other", int(p.get("Rank") or 99), r["title"],
                           (p.get("Horizon") or "").split("-")[0].lower() or "long",
                           p.get("Description") or ""))

    constraints = []
    for r in _active(rows.get("Constraints", [])):
        p = r["properties"]
        period = p.get("Period") if isinstance(p.get("Period"), dict) else {}
        start = _date(period)
        end = (period.get("end") or "")[:10] or start
        constraints.append({"title": r["title"], "text": p.get("Description") or "",
                            "hardness": _title(p.get("Hardness")) or "Hard", "start": start, "end": end,
                            "unless": p.get("Break Condition") or "", "applies": p.get("Applies to") or ""})

    preferences = [(r["title"], r["properties"].get("Description") or "",
                    _title(r["properties"].get("Strength")) or "Medium",
                    r["properties"].get("Applies to") or "")
                   for r in _active(rows.get("Preferences", []))]
    rules = [(r["title"], r["properties"].get("Description") or "")
             for r in _active(rows.get("Operating Rules", []))]

    e = lambda v: escape(v) if isinstance(v, str) else v  # noqa: E731
    profile = {
        "name": e(profile["name"]), "tagline": e(profile["tagline"]),
        "chips": [(k, e(t)) for k, t in profile["chips"]],
        "identity": [(e(k), e(v)) for k, v in profile["identity"]],
        "languages": [(e(n), e(l)) for n, l in profile["languages"]],
        "now": [(k, e(t), e(sub)) for k, t, sub in profile["now"]],
    }
    for d in directions:
        d["summary"] = e(d["summary"])
        d["sections"] = [(e(h), items) for h, items in d["sections"]]
    priorities = [(e(g), r, e(t), h, e(d)) for g, r, t, h, d in priorities]
    constraints = [{k: e(v) for k, v in c.items()} for c in constraints]
    preferences = [tuple(e(x) for x in p) for p in preferences]
    rules = [(e(t), e(d)) for t, d in rules]
    return types.SimpleNamespace(PROFILE=profile, DIRECTIONS=directions, PRIORITIES=priorities,
                                 CONSTRAINTS=constraints, PREFERENCES=preferences, RULES=rules,
                                 LIVE=True, FETCHED_AT=payload.get("fetched_at", 0))


def about():
    """Data for the About me page: the last live fetch if there is one, else samples."""
    cached = live.load_cache("about")
    if cached and live.configured():
        try:
            return _from_live(cached)
        except Exception:                 # a surprising shape must not break the page
            pass
    return mock
