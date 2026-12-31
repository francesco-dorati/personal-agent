"""Papers of your possible supervisors, in simple words: an agent writes what they are, you say how cool they are and if you'd do
that work every day. Your scores, together, show the directions and the professors you like."""
from __future__ import annotations

from .network_data import _key, _names, _props, _url, rows
from .theme import C

DATABASE = "Papers"
DIRECTIONS = [("UNDERSTAND", "Understand", C["azure"]), ("WORLD-MODELS", "World models", C["rose"]), ("ROBOT-LEARNING", "Robot learning", C["peach"]),
              ("FEEDBACK", "Feedback", C["green"]), ("REASONING", "Reasoning", C["amber"])]
SCORES = {"cool": "Cool", "would": "Would Do It"}
YOURS = {**SCORES, "reaction": "My Reaction"}                      # only you fill these
FIELDS = {"name": "Name", "link": "Link", "idea": "In Simple Words", "work": "Daily Work", "direction": "Direction"}


def score(value) -> int:
    """1 to 5, or 0 when you haven't said."""
    try:
        return max(0, min(5, round(float(value))))
    except (TypeError, ValueError):
        return 0


def average(papers: list[dict], key: str) -> float:
    given = [p[key] for p in papers if p[key]]
    return sum(given) / len(given) if given else 0.0


def shown(value: float) -> str:
    return f"{value:.1f}".removesuffix(".0") if value else ""


def build(bundle: dict | None) -> list[dict]:
    """The ones you'd do most first, the ones without your scores last."""
    who, out = {r.get("title") or "": _key(r) for r in rows(bundle, "Supervisors")}, []
    for r in rows(bundle, DATABASE):
        p = _props(r)
        key = str(p.get("Direction") or "").upper()
        label, colour = next(((t, c) for k, t, c in DIRECTIONS if k == key), ("", C["muted"]))
        prof = next(iter(_names(p.get("Supervisor"))), "")
        out.append({"id": _key(r), "name": r.get("title") or "Untitled", "url": _url(r), "link": str(p.get("Link") or ""), "idea": str(p.get("In Simple Words") or ""),
                    "work": str(p.get("Daily Work") or ""), "direction": key if label else "", "label": label, "colour": colour, "cool": score(p.get("Cool")),
                    "would": score(p.get("Would Do It")), "reaction": str(p.get("My Reaction") or ""), "prof": prof, "prof_id": who.get(prof, "")})
    return sorted(out, key=lambda x: (-x["would"], -x["cool"], x["name"].lower()))


def of(papers: list[dict], supervisor: str) -> list[dict]:
    return [p for p in papers if supervisor and p["prof_id"] == supervisor]


def groups(papers: list[dict], by: str = "direction", to_rate: bool = False) -> list[dict]:
    """By direction or by professor, with the averages of your scores; what you like most first. The averages count all of them,
    also when only the ones to rate are shown."""
    out: dict[str, dict] = {}
    for p in papers:
        key, title = (p["direction"], p["label"] or "No direction yet") if by == "direction" else (p["prof_id"], p["prof"] or "No professor yet")
        out.setdefault(key, {"key": key, "title": title, "colour": p["colour"] if by == "direction" else C["azure"], "all": []})["all"].append(p)
    for g in out.values():
        g["_"] = average(g["all"], "would"), average(g["all"], "cool")
        g |= {"would": shown(g["_"][0]), "cool": shown(g["_"][1]), "total": len(g["all"]), "rated": sum(bool(p["would"]) for p in g["all"]),
              "papers": [p for p in g["all"] if not (to_rate and p["would"])]}
    return sorted((g for g in out.values() if g["papers"]), key=lambda g: (not g["key"], -g["_"][0], -g["_"][1], g["title"].lower()))


def change(form: dict, old: dict | None) -> tuple[list[dict], str]:
    """(the changes, what's wrong). Your scores aren't in this form: you give them on the card."""
    form = {k: v.strip() for k, v in form.items()}
    if not form["name"]:
        return [], "Write its title"
    if form["link"] and "://" not in form["link"]:
        form["link"] = "https://" + form["link"]
    props = {FIELDS[k]: form[k] or None for k in FIELDS if old is None or form[k] != old[k]}
    if old is None or form["prof_id"] != old["prof_id"]:
        props["Supervisor"] = [form["prof_id"]] if form["prof_id"] else None
    if old is None:
        return [{"operation": "CREATE", "database": DATABASE, "properties": {k: v for k, v in props.items() if v}}], ""
    return [{"operation": "UPDATE", "database": DATABASE, "item": old["id"], "properties": props}] if props else [], ""
