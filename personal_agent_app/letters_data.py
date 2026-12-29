"""Reference letters: who can write one (People › Referee), how many each application asks for (read from
its page in Notion, or its note), who you chose for it and whether each letter was sent (Reference Letters)."""
from __future__ import annotations

import re

from .network_data import _key, _names, _props, rows
from .theme import C

DATABASE = "Reference Letters"
# where you are with a person: the option in Notion, its name, colour; in the order they're shown
ASKED = [("TO-ASK", "To ask", C["muted"]), ("ASKED", "Asked", C["amber"]), ("AGREED", "Agreed", C["green"]), ("DECLINED", "Said no", C["red"])]
# who to write to first (People › Referee Rank): the option, its heading, its short name, colour
RANKS = [("FIRST", "Ask first", "First", C["green"]), ("SECOND", "Then", "Then", C["amber"]), ("BACKUP", "As backup", "Backup", C["muted"])]
_RANK = {k: i for i, (k, _, _, _) in enumerate(RANKS)}
LETTERS = [("TO-SEND", "Chosen", C["muted"]), ("REQUESTED", "Requested", C["azure"]), ("SENT", "Sent", C["green"])]
_ASKED = {k: (t, c) for k, t, c in ASKED}
_LETTERS = {k: (t, c) for k, t, c in LETTERS}
_ORDER = {"AGREED": 0, "ASKED": 1, "TO-ASK": 2, "DECLINED": 3}

_NOUN = r"(?:referees?|reference(?:s| letters?)?|recommendation(?:s| letters?)?|recommenders?|letters?)"
_WORDS = {"one": "1", "two": "2", "three": "3", "four": "4"}
_COUNT = re.compile(rf"\b(\d)(?:\s*(?:-|–|to)\s*(\d))?\s+((?:[a-z]+\s+)??){_NOUN}\b", re.I)
_ACADEMIC = re.compile(r"\b(\d)\s+(?:of them\s+)?(?:academic|professors?|university staff)\b", re.I)


def needed(*texts: str) -> dict:
    """{n, academic, optional, known} from "2 academic referees", "2-5 referees (at least 2 academic)", "Up to 2 letters, optional".
    The first text that says a number counts; how many have to be academic can come from any of them."""
    n, academic, optional, known = 0, 0, False, False
    for text in texts:
        for line in (text or "").splitlines():
            if not re.search(_NOUN, line, re.I):
                continue
            line = re.sub(r"\b(one|two|three|four)\b", lambda m: _WORDS[m[1].lower()], line, flags=re.I)
            found = _COUNT.search(line)
            if found:
                if not known:
                    n, known = int(found[1]), True
                if (found[3] or "").strip().lower() == "academic":
                    academic = max(academic, int(found[1]))
            some = _ACADEMIC.search(line)
            if some:
                academic = max(academic, int(some[1]))
            if re.search(r"\bno (?:referees?|letters?|references?)\b", line, re.I):
                known = True
            optional = optional or bool(re.search(r"\boptional\b", line, re.I))
    return {"n": n, "academic": min(academic, n), "optional": optional, "known": known}


def _say(o: dict) -> tuple[str, str]:
    """Where an application is with its letters, in a few words, and its colour."""
    sent, have = sum(x["state"] == "SENT" for x in o["letters"]), sum(x["counts"] for x in o["letters"])
    if o["known"] and not o["n"] and not have and not o["optional"]:
        return "None needed", C["green"]
    if o["missing"]:
        if o["missing_academic"]:
            more = o["missing"] - o["missing_academic"]
            return f"{o['missing_academic']} academic to find" + (f", {more} more" if more else ""), C["amber"] if not o["soon"] else C["red"]
        return f"{o['missing']} to find", C["amber"] if not o["soon"] else C["red"]
    if have and sent >= have:
        return "All sent", C["green"]
    if have:
        return f"{sent} of {have} sent", C["azure"]
    return ("Optional", C["muted"]) if o["optional"] else ("It doesn't say how many", C["muted"])


def build(bundle: dict | None, opps: list[dict], texts: dict | None = None) -> dict:
    """{people: [who can write one], needs: [each application with its letters], agreed, to_ask, missing}."""
    folks = {}
    for r in rows(bundle, "People"):
        p = _props(r)
        state, rank = str(p.get("Referee") or "").upper(), str(p.get("Referee Rank") or "").upper()
        folks[r.get("title") or ""] = {
            "id": _key(r), "name": r.get("title") or "Untitled", "state": state if state in _ASKED else "", "rank": rank if rank in _RANK else "", "academic": p.get("Relationship") == "Academic",
            "role": str(p.get("Title") or ""), "org": ", ".join(_names(p.get("Organization"))), "email": str(p.get("E-Mail") or ""), "summary": str(p.get("Summary") or ""),
            "initials": "".join(w[0] for w in (r.get("title") or "?").split()[:2]).upper(), "chosen": 0, "sent": 0}
    given: dict[str, list[dict]] = {}
    dropped: dict[str, str] = {}
    for r in rows(bundle, DATABASE):
        p = _props(r)
        state = str(p.get("Status") or "TO-SEND").upper()
        for name in _names(p.get("Person"))[:1]:
            for opp in _names(p.get("Opportunity"))[:1]:
                if state == "DROPPED":
                    dropped[f"{name}\n{opp}"] = _key(r)
                    continue
                who = folks.get(name) or {"id": "", "academic": False, "state": ""}
                no = who["state"] == "DECLINED" and state != "SENT"
                label, colour = _ASKED["DECLINED"] if no else _LETTERS.get(state, _LETTERS["TO-SEND"])
                if state == "TO-SEND" and not no and who["state"] in _ASKED:
                    label, colour = {"TO-ASK": "to ask first", "ASKED": "asked", "AGREED": "agreed"}[who["state"]], _ASKED[who["state"]][1]
                given.setdefault(opp, []).append({"id": _key(r), "person": who["id"], "name": name, "academic": who["academic"], "state": state, "label": label.lower(),
                                                  "colour": colour, "counts": not no})
                if name in folks and not no:
                    folks[name]["chosen"] += 1
                    folks[name]["sent"] += state == "SENT"
    needs = []
    for o in opps:
        letters = given.get(o["name"], [])
        if not o["stage"] or not letters and (o["area"] == "jobs" or o["stage"] == "watching"):
            continue
        want = needed(((texts or {}).get(o["id"]) or {}).get("text") or "", o["notes"])
        have, good = sum(x["counts"] for x in letters), sum(x["counts"] and x["academic"] for x in letters)
        short_of = 0 if want["optional"] else max(want["academic"] - good, 0)
        one = {**o, **want, "letters": letters, "missing": 0 if want["optional"] else max(want["n"] - have, short_of), "missing_academic": short_of}
        one["asks"] = "" if not want["n"] else f"{want['n']}" + (" academic" if want["academic"] == want["n"] else f", {want['academic']} academic" if want["academic"] else "") \
            + (", optional" if want["optional"] else "")
        one["say"], one["say_colour"] = _say(one)
        needs.append(one)
    people = sorted((p for p in folks.values() if p["state"]), key=lambda p: (p["state"] == "DECLINED", _RANK.get(p["rank"], len(RANKS)), _ORDER[p["state"]], not p["academic"], p["name"].lower()))
    ranked, last = any(p["rank"] for p in people), None
    for p in people:                                     # a heading above the first of each group, once anyone has a rank
        group = "Said no" if p["state"] == "DECLINED" else next((t for k, t, _, _ in RANKS if k == p["rank"]), "Not decided")
        p["heading"], last = group if ranked and group != last else "", group
    return {"people": people, "can_rank": any("Referee Rank" in _props(r) for r in rows(bundle, "People")), "needs": needs, "dropped": dropped, "names": sorted((p["name"] for p in folks.values()), key=str.lower), "ids": {n: p["id"] for n, p in folks.items()},
            "agreed": sum(p["state"] == "AGREED" for p in people), "to_ask": sum(p["state"] == "TO-ASK" for p in people), "missing": sum(o["missing"] for o in needs)}


def choose(found: dict, person: dict, needs: list[dict]) -> list[dict]:
    """The changes that give a person's letter to these applications (one taken off before comes back)."""
    out = []
    for o in needs:
        if any(x["person"] == person["id"] for x in o["letters"]):
            continue
        old = found["dropped"].get(f"{person['name']}\n{o['name']}")
        out.append({"operation": "UPDATE", "database": DATABASE, "item": old, "properties": {"Status": "TO-SEND"}} if old else
                   {"operation": "CREATE", "database": DATABASE, "properties": {
                       "Name": f"{person['name']} for {o['name']}", "Person": [person["id"]], "Opportunity": [o["id"]], "Status": "TO-SEND"}})
    return out


def could_use(found: dict, person: dict) -> list[dict]:
    """The applications still short of a letter that this person can fill: someone who isn't academic doesn't take the place of a professor."""
    return [o for o in found["needs"] if o["missing"] and (person["academic"] or o["missing"] > o["missing_academic"]) and all(x["person"] != person["id"] for x in o["letters"])]


def new_referee(found: dict, name: str, academic: bool) -> dict | None:
    """Someone from People, or a new person."""
    name = " ".join(name.split())
    if not name:
        return None
    known = next((n for n in found["ids"] if n.lower() == name.lower()), "")
    if known:
        return {"operation": "UPDATE", "database": "People", "item": found["ids"][known], "properties": {"Referee": "TO-ASK"}}
    return {"operation": "CREATE", "database": "People", "properties": {"Name": name, "Referee": "TO-ASK", **({"Relationship": "Academic"} if academic else {})}}
