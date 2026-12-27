"""Opportunities: what you want to apply to, the people and organizations around it, and the tasks
it takes. From the Opportunities, People, Organizations, Commitments and Interactions databases.
Pure functions, tested in tests/."""
from __future__ import annotations

import datetime as dt
import re
from collections import Counter

from .countries import flag
from . import page_text
from .hobbies_data import _date, _names, _props, _url
from .theme import C

DAYS = 30                       # how far the top of the page looks ahead
MANY = 3                        # a task for more applications than this is a general one
QUIET = 90                      # days without contact after which someone you know is worth a message
# key, title, the statuses it holds (the first is the one the app writes), colour
STAGES = [("watching", "Watching", ("WATCHING",), C["muted"]), ("to-apply", "To apply", ("TO-APPLY",), C["amber"]),
          ("applied", "Applied", ("APPLIED", "CONTACTED"), C["azure"]),
          ("interview", "Interview", ("INTERVIEWING", "IN-CONVERSATION"), C["peach"]),
          ("offer", "Offer", ("OFFER",), C["green"])]
CLOSED = [("ACCEPTED", "Accepted"), ("DECLINED", "I said no"), ("REJECTED", "Rejected")]
# which ones come first: the option in Notion, its name, the title of its group in "To apply", colour
PRIORITIES = [("FIRST", "First", "Apply first", C["amber"]), ("SECOND", "Second", "Then these", C["azure"]),
              ("BACKUP", "Backup", "Backups", C["muted"])]
STAGE_OF = {status: key for key, _, statuses, _ in STAGES for status in statuses}
TITLE = {key: title for key, title, _, _ in STAGES}
COLOUR = {key: colour for key, _, _, colour in STAGES}
CATEGORIES = {"MPHIL": "MPhil", "PHD": "PhD", "RESEARCH-ASSISTANT": "Research", "INTERNSHIP": "Internship", "JOB": "Job",
              "PROGRAM": "Program", "COLLABORATION": "Collaboration"}
CATEGORY_COLOURS = {"MPHIL": C["rose"], "PHD": C["azure"], "RESEARCH-ASSISTANT": C["green"], "INTERNSHIP": C["orange"],
                    "JOB": C["red"], "PROGRAM": C["amber"], "COLLABORATION": C["sand"]}
CHANNELS = {"PORTAL": "Website", "COLD-EMAIL": "Cold email", "PLATFORM-MESSAGE": "Message", "REFERRAL": "Referral",
            "LAB-FORM": "Lab form", "": "Other"}
ACADEMIC = {"MPHIL", "PHD", "PROGRAM"}
# the tabs: what each holds
AREAS = {"university": ("MPHIL", "PHD"), "jobs": ("INTERNSHIP", "JOB", "RESEARCH-ASSISTANT", "COLLABORATION", ""), "programs": ("PROGRAM",)}
AREA_OF = {c: area for area, its in AREAS.items() for c in its}
# what an application usually takes: one tap adds them as tasks
CHECKLISTS = {True: ["Check the requirements", "Ask the referees", "Get CV and transcripts ready", "Write the statement"],
              False: ["Adapt the CV", "Look for someone who knows the team", "Write the message"]}
KNOWN = {"In-Person", "Call", "Collaborated"}


def rows(bundle: dict | None, name: str) -> list[dict]:
    return ((bundle or {}).get("rows", {}) or {}).get(name, []) or []


def day(d: dt.date | None, today: dt.date) -> str:
    """'27 Dec', '15 Jan 2028'."""
    if d is None:
        return ""
    return f"{d.day} {d:%b}" + (f" {d.year}" if abs((d - today).days) > 300 else "")


def away(d: dt.date | None, today: dt.date) -> str:
    """'today', 'in 5 days', '12 days ago', 'in 3 months'."""
    if d is None:
        return ""
    n = (d - today).days
    if n in (-1, 0, 1):
        return {-1: "yesterday", 0: "today", 1: "tomorrow"}[n]
    size = abs(n)
    text = f"{size} days" if size < 60 else f"{round(size / 30.4)} months" if size < 700 else f"{round(size / 365)} years"
    return f"in {text}" if n > 0 else f"{text} ago"


def _word(value) -> str:
    return str(value or "").replace("-", " ").capitalize()


def short(name: str) -> str:
    """'HKU (University of Hong Kong)' → 'HKU', but 'HKUST (Guangzhou)' stays."""
    head, _, rest = name.partition(" (")
    return head if len(rest) > 14 else name


def split_name(title: str, orgs: list[str]) -> str:
    """The title without the organization, which the card says already: 'HKUST - MPhil CSE' → 'MPhil CSE'."""
    parts = [x.strip() for x in re.split(r"\s+[-–]\s+", title) if x.strip()]
    words = {w.lower() for o in orgs for w in re.findall(r"[\w*]{2,}", o)} - {"university", "of", "the", "and"}
    rest = [x for x in parts if not ({w.lower() for w in re.findall(r"[\w*]{2,}", x)} & words)]
    return " - ".join(rest) if rest and len(rest) < len(parts) else title


def detail(name: str, kind: str) -> str:
    """What's left of a name once its kind is said: 'MPhil CSE' → 'CSE', 'PhD Robotics (Jan 2028 intake)' → 'Robotics'."""
    rest = re.sub(rf"\b{re.escape(kind)}\b", " ", name, flags=re.I) if kind in ("MPhil", "PhD") else name
    rest = re.sub(r"\(?\b[A-Z][a-z]+ 20\d\d intake\b\)?", " ", rest)        # (the page says it apart)
    rest = re.sub(r"\s+", " ", rest).strip(" -–/,:")
    rest = re.sub(r"^in (?=\S)", "", rest)
    rest = rest[1:-1] if re.fullmatch(r"\([^()]*\)", rest) else rest
    return "" if rest.lower() == kind.lower() else rest[:1].upper() + rest[1:]


def _key(r: dict) -> str:
    return r.get("page_id") or r.get("id") or ""


def tasks(bundle: dict | None, today: dt.date) -> list[dict]:
    """Every commitment: open ones first, by date; then the done ones."""
    out = []
    for r in rows(bundle, "Commitments"):
        p = _props(r)
        due, status = _date(p.get("Due")), str(p.get("Status") or "OPEN").upper()
        if status == "DROPPED":
            continue
        out.append({"id": _key(r), "title": r.get("title") or "Untitled", "url": _url(r), "done": status == "DONE",
                    "waiting": status == "WAITING", "due": due.isoformat() if due else "", "when": day(due, today),
                    "late": bool(due and due < today and status != "DONE"), "high": p.get("Importance") == "HIGH",
                    "opps": _names(p.get("Opportunities")), "people": _names(p.get("People"))})
    out.sort(key=lambda t: (t["done"], t["due"] or "9999", t["title"].lower()))
    return out


def _pages(saved: dict) -> dict:
    """What its page in Notion says is ready and what's missing (`texts`: {id: {edited, text}})."""
    page = page_text.summary(saved.get("text") or "")
    left = [re.sub(r"\s*\([^)]*\)", "", x) for x in page["missing"]]
    left = [x for i, x in enumerate(left) if not any(x != y and y.startswith(x) or x == y and j < i for j, y in enumerate(left))]
    return {"rounds": page_text.rounds(saved.get("text") or ""), "named": page_text.intakes(saved.get("text") or ""), "ready": page["ready"], "needed": page["needed"], "missing_items": left, "gist": page["gist"]}


def opportunities(bundle: dict | None, today: dt.date | None = None, texts: dict | None = None) -> list[dict]:
    """All of them, open and closed. An open one's `date` is the day you chose, or else the deadline."""
    today = today or dt.date.today()
    todo = tasks(bundle, today)
    out = []
    for r in rows(bundle, "Opportunities"):
        p, title = _props(r), r.get("title") or "Untitled"
        status = str(p.get("Status") or "WATCHING").upper()
        stage = STAGE_OF.get(status, "")
        deadline, mine, starts = _date(p.get("Deadline")), _date(p.get("Apply By")), _date(p.get("Start Date"))
        to_send = stage in ("watching", "to-apply")
        page = _pages((texts or {}).get(_key(r)) or {})
        turn = next((x for x in page["rounds"] if x["date"] >= today.isoformat()), None) if to_send else None      # the round that's open
        date = (mine or (turn and dt.date.fromisoformat(turn["date"])) or deadline) if to_send else None
        category = str(p.get("Category") or "")
        its = [t for t in todo if title in t["opps"]]
        country = _names(p.get("Country"))
        out.append({
            "id": _key(r), "name": title, "url": _url(r), "status": status, "stage": stage,
            "stage_label": TITLE.get(stage) or dict(CLOSED).get(status, _word(status)), "colour": COLOUR.get(stage, C["faint"]),
            "category": category, "kind": CATEGORIES.get(category, _word(category)),
            "kind_colour": CATEGORY_COLOURS.get(category, C["muted"]),
            "orgs": _names(p.get("Organizations")), "org": ", ".join(_names(p.get("Organizations"))), "org_short": short((_names(p.get("Organizations")) or [title])[0]),
            "short": split_name(title, _names(p.get("Organizations"))), "edited": r.get("last_edited") or "",
            "hard": _word(p.get("Difficulty")), "place": ", ".join(country), "flag": flag(country[0]) if len(country) == 1 else "",
            "deadline": deadline.isoformat() if deadline else "", "deadline_label": day(deadline, today),
            "apply_by": mine.isoformat() if mine else "",
            "date": date.isoformat() if date else "", "date_label": day(date, today), "away": away(date, today),
            "yours": bool(mine), "missed": bool(to_send and deadline and deadline < today),
            "late": bool(to_send and date and date < today), "soon": bool(date and 0 <= (date - today).days <= DAYS),
            "starts": starts.isoformat() if starts and starts > today else "", "starts_on": starts.isoformat() if starts else "",
            "priority": str(p.get("Priority") or ""), "fit_raw": str(p.get("Fit") or ""), "hard_raw": str(p.get("Difficulty") or ""), "pay_raw": str(p.get("Gross Pay") or ""),
            "starts_label": f"{starts:%b %Y}" if starts and starts > today else "",
            "applied": day(_date(p.get("Applied On")), today), "applied_on": str((_date(p.get("Applied On")) or "")),
            "channel": str(p.get("Channel") or ""), "ended": str(p.get("Ended At") or ""),
            "fit": _word(p.get("Fit")), "pay": "" if str(p.get("Gross Pay") or "").strip().lower() in ("none", "?", "-") else str(p.get("Gross Pay") or ""),
            "notes": str(p.get("Notes") or ""), "link": str(p.get("Link") or ""),
            "people": ", ".join(_names(p.get("People"))), "questions": _names(p.get("Open Questions")),
            "left": sum(not t["done"] for t in its), "tasks": len(its),
            "days": (date - today).days if date else 0, **page, "round": turn["label"] if turn and not mine else "",
            "next": next((t["title"].removesuffix(f": {title}") for t in its if not t["done"]), "")})
    for o in out:
        o["area"] = AREA_OF.get(o["category"], "jobs")
        o["intakes"], o["main"] = _intakes(o)
        o["intake_keys"] = list(o["intakes"])
        o["intake_label"] = " or ".join(intake_name(k) for k in o["intakes"])
        o["detail"] = detail(o["short"] if o["org"] else o["name"], o["kind"])
        o["effort"] = {"EASY": 1, "MEDIUM": 2, "HARD": 3}.get(o["hard_raw"], 0)
        o["rank"] = next((t for p, t, *_ in PRIORITIES if p == o["priority"]), "")
        o["rank_colour"] = next((c for p, _, _, c in PRIORITIES if p == o["priority"]), "")
    folks = [set(_names(_props(r).get("Organization"))) for r in rows(bundle, "People")]
    for o in out:
        its = set(o["orgs"])
        o["known"] = sum(bool(its & x) for x in folks)
        o["sent_before"] = sum(bool(x["applied_on"] and x["id"] != o["id"] and its & set(x["orgs"])) for x in out)
    out.sort(key=lambda o: (o["date"] or "9999", o["name"].lower()))
    return out


def ahead(bundle: dict | None, today: dt.date | None = None, texts: dict | None = None) -> dict:
    """The top of the page. `items`: what to do in the next 30 days, what's late first: tasks for an open
    application or for a person, and applications to send. `missed`: deadlines that passed without you
    applying. `undated`: to apply, with no day of your own."""
    today = today or dt.date.today()
    opps = [o for o in opportunities(bundle, today, texts) if o["stage"]]
    open_ones, limit = {o["name"] for o in opps}, (today + dt.timedelta(days=DAYS)).isoformat()
    near = {o["name"] for o in opps if o["date"] and o["date"] <= limit}
    items = []
    for t in tasks(bundle, today):
        if t["done"] or (t["due"] and t["due"] > limit) or not (open_ones & set(t["opps"]) or (t["people"] and not t["opps"])):
            continue
        its = [o for o in t["opps"] if o in open_ones]
        if not t["due"] and t["opps"] and len(its) <= MANY and not near & set(t["opps"]):
            continue                                # no date, for something that isn't near: it waits in its window
        about = (f"{len(its)} applications" if len(its) > MANY else ", ".join(its)) or ", ".join(t["people"])
        items.append({"kind": "task", "id": t["id"], "title": t["title"], "about": about, "date": t["due"],
                      "when": t["when"] or "no date", "away": away(_date(t["due"]), today) if t["due"] else "", "late": t["late"]})
    for o in opps:
        if o["date"] and o["date"] <= limit and not o["missed"]:
            verb = "Send" if o["stage"] == "to-apply" else "Decide on"
            items.append({"kind": "send", "id": o["id"], "title": f"{verb} {o['name']}", "date": o["date"], "when": o["date_label"],
                          "about": "the day you chose" if o["yours"] else f"{o['round']} closes" if o["round"] else "final deadline", "away": o["away"], "late": o["late"]})
    items.sort(key=lambda x: (x["date"] or "9999", x["kind"]))
    return {"items": items, "missed": [o for o in opps if o["missed"]],
            "undated": [o for o in opps if o["stage"] == "to-apply" and not o["apply_by"] and not o["missed"]]}


def intake_name(key: str) -> str:
    return f"{dt.date(int(key[:4]), int(key[5:]), 1):%b %Y}"


def _intakes(o: dict) -> tuple[dict[str, str], str]:
    """({intake: its last day to apply, or ""}, the main one: that of its Start Date). Closed ones are out."""
    named = o["named"]
    start = _date({"start": o["starts_on"]}) if o["starts_on"] else None
    main = page_text.intake(start.month, start.year) if start else ""
    if not named and not main:                  # a name can say it: "PhD (Jan 2028 intake)"
        named = {k: {"date": "", "closed": False} for k in page_text._intakes_in(o["name"])}
    found = {k: x["date"] for k, x in named.items() if not x["closed"]}
    if main and not (named.get(main) or {}).get("closed"):
        found.setdefault(main, "")
    return dict(sorted(found.items())), main if main in found else next(iter(sorted(found)), "")


def intakes(opps: list[dict]) -> list[dict]:
    """The intakes to choose from, in order, then what has none: {key, label, count}. All of them is ""."""
    n = Counter(k for o in opps if o["stage"] for k in (o["intakes"] or {"none": ""}))
    return [{"key": k, "label": "No intake yet" if k == "none" else intake_name(k), "count": n[k]} for k in sorted(n, key=lambda k: (k == "none", k))]


def for_intake(opps: list[dict], key: str, today: dt.date | None = None) -> list[dict]:
    """Those with that intake, each with the day to apply for it."""
    today = today or dt.date.today()
    if not key:
        return opps
    out = []
    for o in opps:
        if key not in (o["intakes"] or {"none": ""}):
            continue
        own = o["intakes"].get(key, "")
        if o["stage"] in ("watching", "to-apply") and not (o["yours"] and key == o["main"]) and (own or key not in ("none", o["main"])):
            date = _date({"start": own}) if own else None       # (another intake's day would be wrong here)
            o = {**o, "date": own, "date_label": day(date, today), "away": away(date, today), "round": "", "yours": False,
                 "late": bool(date and date < today), "soon": bool(date and 0 <= (date - today).days <= DAYS), "missed": bool(date and date < today)}
        out.append(o)
    return sorted(out, key=lambda o: (o["date"] or "9999", o["name"].lower()))


def road(opps: list[dict], today: dt.date | None = None, months: int = 12) -> list[dict]:
    """The coming months, each with its `marks`: the day you chose for an application, each of its
    rounds, or its deadline if it has none: {id, org, kind, label, date, when, colour, name, yours}."""
    today = today or dt.date.today()
    marks = []
    for o in opps:
        days = [("Your day", o["apply_by"])] if o["apply_by"] else []
        days += [(x["label"], x["date"]) for x in o["rounds"]] or [("Final deadline", o["deadline"])]
        days += [(f"{intake_name(k)} intake", d) for k, d in o["intakes"].items() if d and d not in {x for _, x in days}]
        if o["stage"] not in ("watching", "to-apply"):
            days = []
        marks += [{"id": o["id"], "org": o["org_short"], "kind": o["kind"], "label": label, "date": day_, "when": day(_date({"start": day_}), today),
                   "colour": o["kind_colour"], "name": o["name"], "yours": label == "Your day"} for label, day_ in days if day_ >= today.isoformat()]
    marks.sort(key=lambda x: (x["date"], x["org"]))
    out = []
    for i in range(months):
        year, month = divmod(today.year * 12 + today.month - 1 + i, 12)
        key = f"{year}-{month + 1:02d}"
        out.append({"label": f"{dt.date(year, month + 1, 1):%b}", "year": str(year) if i == 0 or month == 0 else "", "now": i == 0,
                    "marks": [x for x in marks if x["date"][:7] == key]})
    while len(out) > 6 and not out[-1]["marks"]:
        out.pop()
    return out


def groups(opps: list[dict], category: str = "") -> list[dict]:
    """The open ones by stage, the furthest along first. The ones to apply to are split by priority, once one has it."""
    out = []
    for key, title, _, colour in reversed(STAGES):
        found = [o for o in opps if o["stage"] == key and category in ("", o["category"])]
        if key == "to-apply" and any(o["priority"] for o in found):
            known = {p for p, *_ in PRIORITIES}
            split = [(f"{key}-{p.lower()}", head, shade, [o for o in found if o["priority"] == p]) for p, _, head, shade in PRIORITIES]
            split.append((key, "To apply, no priority yet", colour, [o for o in found if o["priority"] not in known]))
        else:
            split = [(key, title, colour, found)]
        out += [{"key": k, "title": t, "colour": c, "opps": its} for k, t, c, its in split if its]
    return out


def categories(opps: list[dict]) -> list[dict]:
    n = Counter(o["category"] for o in opps if o["stage"] and o["category"])
    return [{"key": k, "label": CATEGORIES.get(k, _word(k)), "count": c, "colour": CATEGORY_COLOURS.get(k, C["muted"])}
            for k, c in n.most_common()]


def past(opps: list[dict]) -> dict:
    """What came of the ones you sent, by the way you sent them."""
    def answered(o):
        return o["ended"] != "NO-REPLY" and (o["ended"] != "" or o["status"] in ("OFFER", "ACCEPTED", "DECLINED"))

    def offer(o):
        return o["status"] in ("OFFER", "ACCEPTED", "DECLINED") or o["ended"] == "AFTER-OFFER"
    sent = [o for o in opps if o["applied_on"]]
    by: dict[str, list[dict]] = {}
    for o in sent:
        by.setdefault(o["channel"], []).append(o)
    most = max((len(v) for v in by.values()), default=1)
    ways = [{"label": CHANNELS.get(k, _word(k)), "sent": len(v), "answers": sum(map(answered, v)), "offers": sum(map(offer, v)),
             "width": f"{100 * len(v) / most:.0f}%", "part": f"{100 * sum(map(answered, v)) / most:.0f}%"}
            for k, v in sorted(by.items(), key=lambda kv: -len(kv[1]))]
    return {"sent": len(sent), "answers": sum(map(answered, sent)), "offers": sum(map(offer, sent)), "ways": ways}


def pages(bundle: dict | None) -> list[dict]:
    """What the text of a page can name with @: {kind, id, name, url, sub}."""
    out = []
    for kind, name in (("person", "People"), ("org", "Organizations"), ("opp", "Opportunities")):
        for r in rows(bundle, name):
            p = _props(r)
            sub = " · ".join(filter(None, [str(p.get("Title") or p.get("Relationship") or "").replace("-", " "),
                                           ", ".join(map(short, _names(p.get("Organization"))))])) if kind == "person" else ""
            out.append({"kind": kind, "id": _key(r), "name": r.get("title") or "", "sub": sub,
                        "url": _url(r) or f"https://www.notion.so/{_key(r)}"})
    return out


def sections(bundle: dict | None, text: str) -> list[dict]:
    """The sections of its page (page_text.sections); each line knows who or what it names: {kind, who, sub, initials}."""
    known = pages(bundle)
    by = {page_text.page_id(x["url"]): x for x in known}
    out = page_text.sections(text)
    for x in out:
        x["edit"] = page_text.name_links(x["body"], known)
        x["show"] = page_text._LINK.sub(lambda m: f"~~{m.group(1)}~~" if page_text.page_id(m.group(2)) in by else m.group(0), x["show"].replace("~", "\\~"))
        for r in x["rows"]:
            urls = [u for _, u in page_text._LINK.findall(r["raw"])]
            named = next((by[i] for u in urls if (i := page_text.page_id(u)) in by), None)
            r["url"] = next((u for u in urls if page_text.page_id(u) not in by), "" if urls else r["url"])
            r.update({"kind": named["kind"], "who": named["id"], "sub": named["sub"], "initials": "".join(w[0] for w in named["name"].split()[:2]).upper()}
                     if named else {"kind": "", "who": "", "sub": "", "initials": ""})
            if x["shape"] != "links":
                r["label"] = page_text.name_links(r["raw"], known)
    return out


def about(bundle: dict | None, o: dict, text: str, today: dt.date | None = None) -> dict:
    """What its own page shows besides its fields: {sections, people, before, talks}."""
    today = today or dt.date.today()
    folks = [p for g in people(bundle, today) for p in g["people"]]
    direct = set(o["people"].split(", "))
    found = sections(bundle, text)
    named = {r["who"] for x in found for r in x["rows"] if r["kind"] == "person"}       # they show in the text already
    close = [p for p in folks if (p["name"] in direct or o["name"] in p["helps"]) and p["id"] not in named]
    talks = sorted(((_date(_props(i).get("Date")), i) for i in rows(bundle, "Interactions")
                    if o["name"] in _names(_props(i).get("Opportunities"))), key=lambda x: x[0] or dt.date.min, reverse=True)
    return {"sections": found, "people": close,
            "before": [x for x in opportunities(bundle, today) if x["id"] != o["id"] and set(x["orgs"]) & set(o["orgs"])],
            "talks": [{"title": i.get("title") or "Untitled", "when": day(d, today), "url": _url(i)} for d, i in talks]}


# ── people and organizations ──────────────────────────────────────────────

def people(bundle: dict | None, today: dt.date | None = None) -> list[dict]:
    """In groups: who to write to, who could help with something open, everyone else."""
    today = today or dt.date.today()
    opps = [o for o in opportunities(bundle, today) if o["stage"]]
    todo = [t for t in tasks(bundle, today) if not t["done"]]
    found: dict[str, list[dict]] = {"write": [], "help": [], "others": []}
    for r in rows(bundle, "People"):
        p, name = _props(r), r.get("title") or "Untitled"
        orgs, linked = _names(p.get("Organization")), _names(p.get("Opportunities"))
        talks = sorted(((_date(_props(i).get("Date")), i) for i in rows(bundle, "Interactions")
                        if name in _names(_props(i).get("People"))), key=lambda x: x[0] or dt.date.min, reverse=True)
        last = max(filter(None, [_date(p.get("Last Contact")), *(d for d, _ in talks if d and d <= today)]), default=None)
        mine = [t for t in todo if name in t["people"]]
        direct = [o for o in opps if o["name"] in linked or name in o["people"].split(", ")]
        near = [o for o in opps if o not in direct and set(o["orgs"]) & set(orgs)]
        one = {"id": _key(r), "name": name, "url": _url(r), "role": str(p.get("Title") or p.get("Relationship") or ""),
               "org": ", ".join(orgs), "email": str(p.get("E-Mail") or ""), "summary": str(p.get("Summary") or ""),
               "initials": "".join(w[0] for w in name.split()[:2]).upper(), "how": str(p.get("Familiarity") or "").replace("-", " "),
               "last": away(last, today), "last_iso": last.isoformat() if last else "",
               "quiet": bool(last and (today - last).days > QUIET and p.get("Familiarity") in KNOWN),
               "task": mine[0]["title"] if mine else "", "task_when": mine[0]["when"] if mine else "",
               "task_late": bool(mine and mine[0]["late"]),
               "helps": [o["name"] for o in direct + near], "direct": bool(direct),
               "talks": [{"title": i.get("title") or "Untitled", "when": day(d, today), "url": _url(i)} for d, i in talks]}
        found["write" if mine else "help" if direct or near else "others"].append(one)
    found["write"].sort(key=lambda x: (x["task_when"] == "", x["name"]))
    found["help"].sort(key=lambda x: (not x["direct"], x["name"]))
    found["others"].sort(key=lambda x: x["last_iso"], reverse=True)
    titles = {"write": "To write to", "help": "Could help with an open application", "others": "Everyone else"}
    return [{"key": k, "title": titles[k], "people": v} for k, v in found.items() if v]


def organizations(bundle: dict | None, today: dt.date | None = None) -> list[dict]:
    """In groups: with something open, where you've worked, targets, and the ones from before."""
    today = today or dt.date.today()
    opps, known = opportunities(bundle, today), rows(bundle, "People")
    found: dict[str, list[dict]] = {"open": [], "yours": [], "target": [], "before": []}
    for r in rows(bundle, "Organizations"):
        p, name = _props(r), r.get("title") or "Untitled"
        its = [o for o in opps if name in o["orgs"]]
        live = [o for o in its if o["stage"]]
        sent = [o for o in its if o["applied_on"]]
        relation, country = str(p.get("Relationship") or "").upper(), _names(p.get("Country"))
        won = [o for o in its if o["status"] in ("ACCEPTED", "DECLINED") or o["ended"] == "AFTER-OFFER"]
        said = sum(o["ended"] not in ("", "NO-REPLY") for o in sent)
        found["open" if live else "yours" if relation in ("CURRENT", "WORKED-WITH") else "target" if relation == "TARGET" and not sent
              else "before"].append({
                  "id": _key(r), "name": name, "url": _url(r), "kind": _word(p.get("Category")), "site": str(p.get("Website") or ""),
                  "flag": flag(country[0]) if len(country) == 1 else "", "place": ", ".join(country), "open": len(live),
                  "sent": len(sent), "history": ("an offer" if won else "an answer" if said else "no answer") if sent else "",
                  "won": bool(won), "people": [x.get("title") or "" for x in known if name in _names(_props(x).get("Organization"))],
                  "opps": live + [o for o in its if not o["stage"]]})
    for v in found.values():
        v.sort(key=lambda x: (-x["open"], -x["sent"], x["name"].lower()))
    titles = {"open": "Something open", "yours": "Where you work or worked", "target": "Where you'd like to be", "before": "From before"}
    return [{"key": k, "title": titles[k], "orgs": v} for k, v in found.items() if v]


# ── changes ───────────────────────────────────────────────────────────────

def move(item: str, stage: str, applied_on: str, today: dt.date) -> dict:
    """To another stage, or closed (a status). Sending one notes the day."""
    status = next((s[0] for key, _, s, _ in STAGES if key == stage), stage)
    return {"operation": "UPDATE", "database": "Opportunities", "item": item,
            "properties": {"Status": status} | ({"Applied On": today.isoformat()} if status == "APPLIED" and not applied_on else {})}


def typed(value: str, left: bool) -> bool:
    """A date box reports every key: is this one a date to save? Half-typed years are not, and an
    empty box counts only once you've left it."""
    return left if not value else value >= "2000"


# the form: its field, the property in Notion, and what it links to
FIELDS = {"name": "Name", "category": "Category", "org": "Organizations", "place": "Country", "apply_by": "Apply By", "deadline": "Deadline",
          "starts": "Start Date", "pay": "Gross Pay", "priority": "Priority", "fit": "Fit", "hard": "Difficulty", "link": "Link", "people": "People", "notes": "Notes"}


def form(o: dict) -> dict[str, str]:
    """What the Modify form starts with."""
    return {"name": o["name"], "category": o["category"], "org": o["org"], "place": o["place"], "apply_by": o["apply_by"], "deadline": o["deadline"],
            "starts": o["starts_on"], "pay": o["pay_raw"], "priority": o["priority"], "fit": o["fit_raw"], "hard": o["hard_raw"], "link": o["link"], "people": o["people"],
            "notes": o["notes"]}


def edit(o: dict, new: dict[str, str], known: dict[str, list[str]]) -> tuple[list[dict], str]:
    """(changes, what's wrong): only what's different from before. Organizations and people you don't
    have yet are added, and countries too if they exist (`known`: {org, place, people} → names)."""
    old, props, out = form(o), {}, []
    for key, value in new.items():
        value = value.strip()
        if key not in FIELDS or value == old[key].strip():
            continue
        if key == "name" and not value:
            return [], "Give it a name"
        if key in ("apply_by", "deadline", "starts") and value and not "2000" <= value < "2100":
            return [], "One of the dates isn't complete"
        if key == "link" and value and not value.startswith(("http://", "https://")):
            value = "https://" + value
        if key not in ("org", "place", "people"):
            props[FIELDS[key]] = value or None
            continue
        links, mine = [], {n.lower(): n for n in known.get(key, [])}
        for name in dict.fromkeys(x.strip() for x in value.split(",") if x.strip()):
            if name.lower() in mine:
                links.append(mine[name.lower()])
            elif key == "place" and not flag(name):
                return [], f"{name}: no country is called that"
            else:
                database, extra = {"org": ("Organizations", {"Relationship": "TARGET"}), "place": ("Countries", {}), "people": ("People", {})}[key]
                out.append({"operation": "CREATE", "database": database, "properties": {"Name": name, **extra}})
                links.append(f"${len(out)}")
        props[FIELDS[key]] = links or None
    if props:
        out.append({"operation": "UPDATE", "database": "Opportunities", "item": o["id"], "properties": props})
    return out, ""


def new_person(name: str, o: dict, linked: bool = True) -> dict:
    """Someone to contact for an application: linked to where it is, and to it if your People have that property."""
    props = {"Name": name.strip(), "Organization": o["orgs"][:1], "Opportunities": [o["id"]] if linked else []}
    return {"operation": "CREATE", "database": "People", "properties": {k: v for k, v in props.items() if v}}


def new_task(title: str, due: str = "", opp: str | list[str] = "", person: str = "") -> dict:
    """For an application, several of them, or a person."""
    props = {"Name": title.strip(), "Status": "OPEN", "Kind": "FOLLOW-UP" if person else "TASK", "Importance": "NORMAL", "Due": due,
             "Opportunities": [opp] if isinstance(opp, str) and opp else opp, "People": [person] if person else ""}
    return {"operation": "CREATE", "database": "Commitments", "properties": {k: v for k, v in props.items() if v}}


def task_form(bundle: dict | None, item: str) -> dict | None:
    """A task as its window shows it. What it's linked to by page ID (by name, if there's no such page here)."""
    row = next((r for r in rows(bundle, "Commitments") if _key(r) == item), None)
    if row is None:
        return None
    p = _props(row)

    def linked(database: str, prop: str) -> list[str]:
        ids = {r.get("title"): _key(r) for r in rows(bundle, database)}
        return [ids.get(n) or n for n in _names(p.get(prop))]
    due = _date(p.get("Due"))
    return {"title": row.get("title") or "", "url": _url(row), "due": due.isoformat() if due else "", "importance": str(p.get("Importance") or "NORMAL"),
            "waiting": str(p.get("Status") or "").upper() == "WAITING", "opps": linked("Opportunities", "Opportunities"), "people": linked("People", "People")}


def task_change(new: dict, old: dict | None = None, item: str = "", notes: str = "") -> tuple[dict | None, str]:
    """(the change to save, what's wrong). Of a task that exists only what's different; None if nothing is."""
    if not new["title"].strip():
        return None, "Say what you have to do"
    if not new["opps"] and not new["people"]:
        return None, "Choose an application or a person: without one it wouldn't show here"
    if new["due"] and not "2000" <= new["due"] < "2100":
        return None, "The date isn't complete"
    props = {"Name": new["title"].strip(), "Due": new["due"] or None, "Importance": new["importance"], "Status": "WAITING" if new["waiting"] else "OPEN",
             "Opportunities": new["opps"] or None, "People": new["people"] or None}
    if old is None:
        props = {k: v for k, v in props.items() if v} | {"Kind": "FOLLOW-UP" if new["people"] and not new["opps"] else "TASK"}
        return {"operation": "CREATE", "database": "Commitments", "properties": props, **({"body": notes.strip()} if notes.strip() else {})}, ""
    keys = {"Name": "title", "Due": "due", "Importance": "importance", "Status": "waiting", "Opportunities": "opps", "People": "people"}
    props = {k: v for k, v in props.items() if (set(new[keys[k]]) != set(old[keys[k]]) if k in ("Opportunities", "People") else new[keys[k]] != old[keys[k]])}
    return ({"operation": "UPDATE", "database": "Commitments", "item": item, "properties": props} if props else None), ""


def checklist(o: dict, have: list[str]) -> list[dict]:
    """The usual tasks, without the ones it has. The name says for what, as they also show elsewhere."""
    return [new_task(f"{t}: {o['name']}", opp=o["id"]) for t in CHECKLISTS[o["category"] in ACADEMIC]
            if not any(h.lower().startswith(t.lower()) for h in have)]


def add(form: dict, orgs: list[str]) -> list[dict]:
    """A new opportunity, with its organization if you don't have it yet."""
    out: list[dict] = []
    org = form.get("org", "").strip()
    link = next((o for o in orgs if o.lower() == org.lower()), "")
    if org and not link:
        out.append({"operation": "CREATE", "database": "Organizations", "properties": {"Name": org, "Relationship": "TARGET"}})
        link = "$1"
    props = {"Name": form["name"].strip(), "Category": form.get("category", ""), "Status": "TO-APPLY",
             "Organizations": [link] if link else "", "Deadline": form.get("deadline", ""), "Apply By": form.get("apply_by", ""),
             "Link": form.get("link", "").strip(), "Notes": form.get("notes", "").strip()}
    return [*out, {"operation": "CREATE", "database": "Opportunities", "properties": {k: v for k, v in props.items() if v},
                   "body": page_text.empty()}]
