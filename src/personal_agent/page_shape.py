"""The one shape an opportunity's page has, checked when an agent proposes its text.

Rules in a guide get forgotten; here a page that doesn't follow them is refused, and the answer
says what to change and shows the shape. The user's own edits (the app, Notion, a waiting row) are
never checked."""
from __future__ import annotations

import re

from . import bodies, proposals
from .query import QueryError, resolve_database
from .workspace import Workspace

DATABASE = "Opportunities"
STUDY = {"MPHIL", "PHD", "PROGRAM"}
# heading, what its lines are, an example
SECTIONS = [
    ("What it is", "text", "2 years, research master in robotics. Thesis."),
    ("Why", "text", "One line: why it's worth it."),
    ("Dates", "list", "- Round 2: 12 Jan 2027"),
    ("Requirements", "todo", "- [ ] Bachelor degree (second class or B average)"),
    ("Documents", "todo", "- [ ] Transcripts (year 1 to now)"),
    ("Admission", "list", "- Interview in English, then a professor has to accept you"),
    ("People to contact", "todo", "- [ ] [Ada Moss](https://example.org): robot grasping"),
    ("Money", "list", "- Stipend: 2,000 / month"),
    ("To find out", "todo", "- [ ] Is my grade enough?"),
    ("Links", "links", "- [Apply](https://example.org/apply)"),
    ("Notes", "text", "What happened, with the date."),
]
TITLES = [t for t, *_ in SECTIONS]
KIND = {t.lower(): k for t, k, _ in SECTIONS}
NEEDED = {True: ["What it is", "Dates", "Requirements", "Money", "Links"], False: ["What it is"]}
RANKED = ("Priority", "Fit", "Difficulty")
LONG = 140                      # characters in a line, without the addresses of its links
SHAPE = "\n".join(f"## {t}\n{example}" for t, _, example in SECTIONS)
RULES = f"""Sections in this order, only these headings; leave out the ones with nothing to say, but a course or a PhD
always has {', '.join(NEEDED[True])}. One fact a line, under {LONG} characters, in plain words. Say a thing once:
a document isn't also a requirement. Keep the user's own sections, lines and ticks. What you couldn't confirm on the official site goes under To find out."""

_LINE = {"todo": (re.compile(r"^- \[[ xX]\] \S"), "a box to tick: `- [ ] …`"),
         "list": (re.compile(r"^- (?!\[[ xX]\])\S"), "a bullet: `- …`"),
         "links": (re.compile(r"^- \[[^\]]+\]\((https?://|mailto:)\S+\)$"), "a named link: `- [Name](https://…)`")}
_LINK = re.compile(r"\[([^\]]+)\]\([^)\s]+\)")


def _said(line: str) -> str:
    """What a line is about: 'IELTS 6.5 (5.5 each part)' and 'IELTS' are the same thing."""
    text = _LINK.sub(r"\1", re.sub(r"^- (\[[ xX]\] )?", "", line)).lower()
    return re.sub(r"[^a-z\u00c0-\uffff ]", "", re.split(r"[(:,;0-9]", text)[0]).strip()


def problems(text: str, study: bool = False, was: str = "") -> list[str]:
    """What isn't as it should be in the text of a page. What was there already (the user's own
    sections and lines) may stay as it is."""
    old = {x.strip() for x in was.splitlines() if x.strip()}
    own = {x[3:].strip() for x in old if x.startswith("## ")} - set(TITLES)
    out: list[str] = []
    found: list[str] = []
    title = ""
    seen: dict[str, str] = {}
    count: dict[str, int] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            title = line.lstrip("#").strip()
            if not line.startswith("## ") or title not in TITLES and title not in own:
                right = next((t for t in TITLES if t.lower() == title.lower()), "")
                out.append(f"`{line}`: " + (f"write it `## {right}`" if right else "not one of the headings"))
            elif title in found:
                out.append(f"`{title}` is there twice")
            found.append(title)
            count[title] = 0
            continue
        if not title:
            out.append(f"`{line[:50]}` is above the first heading")
            continue
        count[title] += 1
        if title in own or line in old:
            continue
        rule = _LINE.get(KIND.get(title.lower(), ""))
        if rule and not rule[0].match(line):
            out.append(f"{title}, `{line[:50]}`: every line is {rule[1]}")
        if len(_LINK.sub(r"\1", line)) > LONG and title != "Notes":
            out.append(f"{title}, `{line[:50]}…`: too long, under {LONG} characters")
        if title in ("Requirements", "Documents") and (what := _said(line)):
            if what in seen:
                out.append(f"`{line[:50]}` says again what {seen[what]} says")
            seen.setdefault(what, title)
    known = [TITLES.index(t) for t in found if t in TITLES]
    if known != sorted(known):
        out.append("the sections are in another order")
    out += [f"`{t}` is empty: leave it out" for t, n in count.items() if not n]
    missing = [t for t in NEEDED[study] if t not in found]
    if missing:
        out.append(f"missing: {', '.join(missing)}")
    return out


def check(ws: Workspace, changes: list[dict]) -> None:
    """Refuse proposed opportunities that don't have the shape. Only an agent's proposals come here."""
    for n, change in enumerate(changes if isinstance(changes, list) else [], 1):
        if not isinstance(change, dict) or str(change.get("database", "")).strip().lower() not in (DATABASE.lower(), "opportunity"):
            continue
        op = str(change.get("operation", "")).strip().upper()
        props = {str(k).strip().lower(): v for k, v in (change.get("properties") or {}).items()} if isinstance(change.get("properties") or {}, dict) else {}
        body = change.get("body") if isinstance(change.get("body"), str) else ""
        if op not in ("CREATE", "UPDATE") or op == "UPDATE" and not body.strip():
            continue
        db = resolve_database(ws.registry(), DATABASE)
        has = {p.name.lower(): p.name for p in db.properties}
        wrong: list[str] = []
        category, was = str(props.get("category") or ""), ""
        if op == "CREATE":
            needed = ["Category", "Status", "Organizations"]
            if str(props.get("status") or "").upper() == "TO-APPLY":
                needed += [*RANKED, "Link", "Notes"]
            wrong += [f"property `{has[p.lower()]}` is missing" for p in needed if p.lower() in has and not props.get(p.lower())]
        else:
            first, _, rest = body.strip().partition("\n")
            if not proposals.REPLACES.match(first.strip()):
                wrong.append("an added text would land at the end, outside its section: read the page with `get`, then send all of it, "
                             "with your change and the user's own lines and ticks, under a first line `Replaces the page.`")
                rest = body
            body = rest
            if change.get("item"):
                pid, _ = proposals._resolve_item(ws, db, str(change["item"]))
                was = bodies.plain(ws.api.block_children(pid), links=True)
            if not category and "category" in has and change.get("item"):
                category = str(proposals._page_values(ws.api.page(pid), [has["category"]]).get(has["category"]) or "")
        wrong += problems(body, category.upper() in STUDY, was)
        if wrong:
            raise QueryError(f"Change {n}: an opportunity's page has one shape, and this one doesn't follow it:\n- " + "\n- ".join(wrong)
                             + f"\n\n{RULES}\n\n{SHAPE}")
