"""Possible supervisors: professors and labs, one row each in Supervisors, linked to every application they're for.
They aren't your People: someone goes there only after a real exchange, and then `Person` links the two."""
from __future__ import annotations

import datetime as dt
import re
import unicodedata

from . import papers_data
from .network_data import PRIORITIES, _date, _key, _names, _props, _url, away, day, rows, short
from .theme import C

DATABASE = "Supervisors"
# the option in Notion, its name, colour; in the order they're shown
STATES = [("FOUND", "Found", C["muted"]), ("TO-CONTACT", "To contact", C["azure"]), ("CONTACTED", "Contacted", C["amber"]), ("NO-REPLY", "No reply", C["sand"]),
          ("REPLIED", "Replied", C["green"]), ("DECLINED", "Said no", C["red"])]
MATCH = [("HIGH", "High", C["green"]), ("MEDIUM", "Medium", C["amber"]), ("LOW", "Low", C["muted"])]
HARD = [("EASY", "Easy", C["green"]), ("MEDIUM", "Medium", C["amber"]), ("HARD", "Hard", C["red"])]
MPHILS = [("YES", "Yes", C["green"]), ("ASK", "Ask", C["amber"]), ("NO", "No", C["red"])]
PRIORITY = [(k, t, c) for k, t, _, c in PRIORITIES]
_STATE = {k: i for i, (k, _, _) in enumerate(STATES)}
_LAST = {"NO-REPLY": 1, "DECLINED": 2}  # shown after everyone else
QUIET = 21                              # days without an answer after which it's worth writing again
FIELDS = {"name": "Name", "works": "Works On", "why": "Why", "openings": "Openings", "notes": "Notes", "email": "E-Mail", "link": "Website", "contacted": "Last Contact",
          "department": "Department", "lab": "Lab", "match": "Match", "hard": "Difficulty", "mphils": "Takes MPhils", "priority": "Priority", "state": "Status"}
STUDENT = {"name": "Name", "role": "Role", "works": "Works On", "email": "E-Mail", "link": "Website", "contacted": "Last Contact", "state": "Status", "notes": "Notes"}
SORTS = [("", "My ranking", "Your priority, then match, then the easiest to get in"), ("would", "Would do it", "Your scores on their papers"), ("match", "Match", "The closest first"),
         ("hard", "Easiest", "The easiest to get in first"), ("mphils", "Takes MPhils", "Yes, then ask"), ("contacted", "Last contact", "The latest first"), ("name", "Name", "A to Z")]
CHOICES = {"match": MATCH, "hard": HARD, "mphils": MPHILS, "priority": PRIORITY}      # a second tap takes them off


def _rank(key: str, value: str) -> int:
    """Its place among the choices. No priority yet is better than a backup; no match or difficulty goes last."""
    if key == "priority":
        return {"FIRST": 0, "SECOND": 1, "BACKUP": 3}.get(value, 2)
    return next((i for i, (k, _, _) in enumerate(CHOICES[key]) if k == value), 9)


def plain(name: str) -> str:
    """'Prof. Zoë Hart' and 'zoe hart' are the same name."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"\b(prof|professor|dr)\b\.?", " ", re.sub(r"[^a-z. ]", " ", text)).replace(".", " ").split())


def is_student(props: dict) -> bool:
    """Students are in the same database, linked to their professor: they're only on the professor's page."""
    return bool(props.get("Student Of") or props.get("Role"))


def students(bundle: dict | None, professor: str = "", today: dt.date | None = None) -> list[dict]:
    """The ones of this professor (by name), or all. Who you're in touch with first, then who to write to, the silent ones last."""
    today, out = today or dt.date.today(), []
    for r in rows(bundle, DATABASE):
        p = _props(r)
        prof = next(iter(_names(p.get("Student Of"))), "")
        if not is_student(p) or professor and prof != professor:
            continue
        state, wrote = str(p.get("Status") or "").upper(), _date(p.get("Last Contact"))
        state = state if state in _STATE else "FOUND"
        out.append({"id": _key(r), "name": r.get("title") or "Untitled", "url": _url(r), "state": state, "prof": prof, **{k: str(p.get(f) or "") for k, f in STUDENT.items() if k not in ("name", "state", "contacted")},
                    "contacted": wrote.isoformat() if wrote else "", "wrote": f"{day(wrote, today)}, {away(wrote, today)}" if wrote else "",
                    "quiet": bool(wrote) and state == "CONTACTED" and (today - wrote).days >= QUIET})
    order = ("REPLIED", "CONTACTED", "TO-CONTACT", "FOUND", "NO-REPLY", "DECLINED")
    return sorted(out, key=lambda s: (order.index(s["state"]), s["name"].lower()))


def so_far(found: list[dict]) -> str:
    """'2 written to, 1 replied'."""
    wrote, replied = sum(s["state"] in ("CONTACTED", "NO-REPLY", "REPLIED", "DECLINED") for s in found), sum(s["state"] in ("REPLIED", "DECLINED") for s in found)
    return ", ".join(x for x in (f"{wrote} written to" if wrote else "", f"{replied} replied" if replied else "") if x)


def change_student(form: dict, old: dict | None, professor: str) -> tuple[list[dict], str]:
    """(the changes, what's wrong). `professor`: the id of theirs, for a new one."""
    form = {k: v.strip() for k, v in form.items()}
    if not form["name"]:
        return [], "Write a name"
    if form["contacted"] and not "2000" <= form["contacted"] < "2100":
        return [], "The date isn't complete"
    if form["link"] and "://" not in form["link"]:
        form["link"] = "https://" + form["link"]
    props = {STUDENT[k]: form[k] or None for k in STUDENT if old is None or form[k] != old[k]}
    if old is None:
        return [{"operation": "CREATE", "database": DATABASE, "properties": {**{k: v for k, v in props.items() if v}, "Student Of": [professor]}}], ""
    return [{"operation": "UPDATE", "database": DATABASE, "item": old["id"], "properties": props}] if props else [], ""


def wrote_today(s: dict, today: dt.date | None = None) -> dict:
    """You've just sent an email: whoever had answered stays Replied."""
    props: dict = {"Last Contact": (today or dt.date.today()).isoformat()}
    if s["state"] != "REPLIED":
        props["Status"] = "CONTACTED"
    return {"operation": "UPDATE", "database": DATABASE, "item": s["id"], "properties": props}


def build(bundle: dict | None, opps: list[dict], today: dt.date | None = None) -> list[dict]:
    """All of them, ranked: your priority, then the closest match, then the easiest to get in. No answer and a no last."""
    today = today or dt.date.today()
    known, people = {o["name"]: o for o in opps}, {r.get("title") or "": _key(r) for r in rows(bundle, "People")}
    out, papers = [], papers_data.build(bundle)
    for r in rows(bundle, DATABASE):
        p = _props(r)
        if is_student(p):
            continue
        state = str(p.get("Status") or "").upper()
        picked = {k: str(p.get(FIELDS[k]) or "").upper() for k in CHOICES}
        said = {k: next(((t, c) for o, t, c in CHOICES[k] if o == v), ("", "")) for k, v in picked.items()}
        wrote, person = _date(p.get("Last Contact")), next(iter(_names(p.get("Person"))), "")
        state = state if state in _STATE else "FOUND"
        wait = (today - wrote).days if wrote and state == "CONTACTED" else 0
        mine = [known[n] for n in _names(p.get("Opportunities")) if n in known]
        orgs = _names(p.get("Organization"))
        out.append({
            "id": _key(r), "name": r.get("title") or "Untitled", "url": _url(r), "state": state, "lab": str(p.get("Lab") or ""), "department": str(p.get("Department") or ""),
            "place": " · ".join(x for x in (short(orgs[0]) if orgs else "", str(p.get("Department") or "")) if x),
            **{k: v if said[k][0] else "" for k, v in picked.items()}, "effort": _rank("hard", picked["hard"]) + 1 if said["hard"][0] else 0,
            "match_label": said["match"][0], "match_colour": said["match"][1], "hard_label": said["hard"][0], "rank": said["priority"][0], "rank_colour": said["priority"][1],
            "works": str(p.get("Works On") or ""), "why": str(p.get("Why") or ""), "openings": str(p.get("Openings") or ""), "notes": str(p.get("Notes") or ""), "email": str(p.get("E-Mail") or ""),
            "link": str(p.get("Website") or ""), "org": orgs[0] if orgs else "", "org_short": short(orgs[0]) if orgs else "",
            "papers": len(written := papers_data.of(papers, _key(r))), "score": (score := papers_data.average(written, "would")), "would": papers_data.shown(score),
            "contacted": wrote.isoformat() if wrote else "", "wrote": f"{day(wrote, today)}, {away(wrote, today)}" if wrote else "", "quiet": wait >= QUIET,
            "opps": mine, "person": people.get(person, ""), "person_name": person,
            "could_know": state == "REPLIED" and not person})
    return sorted(out, key=lambda s: (_LAST.get(s["state"], 0), _rank("priority", s["priority"]), _rank("match", s["match"]), _rank("hard", s["hard"]), s["name"].lower()))


def ordered(found: list[dict], by: str = "") -> list[dict]:
    """In another order; whoever is equal stays in your ranking."""
    last = lambda s: _LAST.get(s["state"], 0)
    keys = {"would": lambda s: (last(s), -s["score"]), "contacted": lambda s: -int(s["contacted"].replace("-", "") or 0), "name": lambda s: plain(s["name"]),
            **{k: lambda s, k=k: (last(s), _rank(k, s[k])) for k in ("match", "hard", "mphils")}}
    return sorted(found, key=keys[by]) if by in keys else found


def groups(found: list[dict], state: str = "", kind: str = "", names: set[str] | None = None, by_org: bool = True) -> list[dict]:
    """By university, the ones with the nearest date first; or all together, in their rank. `kind` MPHIL or PHD; `names`: only for these applications."""
    out: dict[str, dict] = {}
    for s in found:
        mine = [o for o in s["opps"] if (not kind or o["category"] == kind) and (names is None or o["name"] in names)]
        if state and s["state"] != state or (kind or names is not None) and not mine:
            continue
        g = out.setdefault(s["org"] if by_org else "", {"title": (s["org_short"] or "Somewhere else") if by_org else "", "date": "9999", "found": []})
        g["date"] = min([g["date"], *[o["date"] for o in mine if o["date"] and o["stage"]]])
        g["found"].append(s)
    return sorted(out.values(), key=lambda g: (g["date"], g["title"].lower()))


NOWHERE = "-"                            # those without a university, in the filter


def at(found: list[dict], org: str = "") -> list[dict]:
    """Only the ones of this university."""
    return [s for s in found if not org or (s["org"] or NOWHERE) == org]


def universities(found: list[dict], papers: list[dict] | None = None) -> list[dict]:
    """The choices of the filter, with how many supervisors (or papers, if given) each has; the most first."""
    where = {s["id"]: (s["org"] or NOWHERE, s["org_short"] or "No university") for s in found}
    out: dict[str, dict] = {}
    for key in ([s["id"] for s in found] if papers is None else [p["prof_id"] for p in papers]):
        org, title = where.get(key, (NOWHERE, "No university"))
        out.setdefault(org, {"key": org, "title": title, "count": 0})["count"] += 1
    return sorted(out.values(), key=lambda x: (x["key"] == NOWHERE, -x["count"], x["title"].lower()))


def counts(found: list[dict]) -> dict[str, int]:
    return {k: sum(s["state"] == k for s in found) for k, _, _ in STATES} | {"": len(found)}


def of(found: list[dict], opp: str) -> list[dict]:
    """The ones for an application."""
    return [s for s in found if any(o["id"] == opp for o in s["opps"])]


def named_in(line: str, found: list[dict]) -> bool:
    """Is this line of "People to contact" one of them? Then the page doesn't say it twice."""
    who = plain(re.split(r"\s*(?:,|:|\(|\s[-–—·]\s)", line)[0])
    return bool(who) and any(who == plain(s["name"]) for s in found)


def set_state(s: dict, state: str, today: dt.date | None = None) -> dict:
    """Writing to them for the first time also says when."""
    props: dict = {"Status": state}
    if state in ("CONTACTED", "REPLIED") and not s["contacted"]:
        props["Last Contact"] = (today or dt.date.today()).isoformat()
    return {"operation": "UPDATE", "database": DATABASE, "item": s["id"], "properties": props}


def change(form: dict, old: dict | None, orgs: dict[str, str]) -> tuple[list[dict], str]:
    """(the changes, what's wrong): a new one, or only what's different in one you have. `orgs`: {name: id}."""
    form = {k: v.strip() if isinstance(v, str) else v for k, v in form.items()}
    if not form["name"]:
        return [], "Write a name"
    if form["contacted"] and not "2000" <= form["contacted"] < "2100":
        return [], "The date isn't complete"
    if form["link"] and "://" not in form["link"]:
        form["link"] = "https://" + form["link"]
    out: list[dict] = []
    props = {FIELDS[k]: form[k] or None for k in FIELDS if old is None or form[k] != old[k]}
    if old is None or form["org"] != old["org"]:
        org = next((n for n in orgs if n.lower() == form["org"].lower()), "")
        if form["org"] and not org:
            out.append({"operation": "CREATE", "database": "Organizations", "properties": {"Name": form["org"], "Relationship": "TARGET"}})
        props["Organization"] = [orgs[org]] if org else ["$1"] if form["org"] else None
    if old is None or set(form["opps"]) != {o["id"] for o in old["opps"]}:
        props["Opportunities"] = form["opps"] or None
    if old is None:
        props = {k: v for k, v in props.items() if v}
        return [*out, {"operation": "CREATE", "database": DATABASE, "properties": props}], ""
    return [*out, {"operation": "UPDATE", "database": DATABASE, "item": old["id"], "properties": props}] if props else [], ""


def into_people(s: dict, people: list[dict]) -> list[dict]:
    """They're a contact now: their row in People (the one you have, or a new one), linked to this one."""
    have = next((_key(r) for r in people if plain(r.get("title") or "") == plain(s["name"])), "")
    link = {"operation": "UPDATE", "database": DATABASE, "item": s["id"], "properties": {"Person": [have or "$1"]}}
    if have:
        return [link]
    props = {"Name": s["name"], "Relationship": "Academic", "E-Mail": s["email"], "Summary": s["works"], "Organization": [s["org"]] if s["org"] else []}
    fields = {"Name", *(k for r in people for k in _props(r))}               # (not every workspace has all of them)
    return [{"operation": "CREATE", "database": "People", "properties": {k: v for k, v in props.items() if v and k in fields}}, link]
