"""The one shape an opportunity's page has, checked when an agent proposes its text.

Rules in a guide get forgotten; here a page that doesn't follow them is refused, and the answer
says what to change and shows the shape. The user's own edits (the app, Notion, a waiting row) are
never checked."""
from __future__ import annotations

import re
from datetime import date

from . import bodies, proposals
from .query import QueryError, resolve_database
from .workspace import Workspace

DATABASE = "Opportunities"
STUDY = {"MPHIL", "PHD", "PROGRAM"}
# heading, what its lines are, an example
SECTIONS = [
    ("What it is", "text", "2 years, research master in robotics. Thesis."),
    ("Why", "text", "One line: why it's worth it."),
    ("Dates", "list", "- Round 2: 12 Jan 2027 (interview 18 Feb)\n- Round 3, last: 31 Mar 2027\n- Start: 1 Sep 2027"),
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
DATES = """The dates, which are easy to mix up:
- **Deadline** (property): the FINAL one, the last day the application can be sent at all. With rounds it's the last
  round, never the next one: rounds on 12 Jan and 31 Mar → Deadline 31 Mar. It doesn't move when a round passes.
- **Rounds**: only in the page, under Dates, one line each, with the last one marked: `- Round 2: 12 Jan 2027`,
  `- Round 3, last: 31 Mar 2027`. The app reads them from there, shows the next one and puts all of them in the timeline.
- **Several intakes**: one line each under Dates, `- Aug 2027 intake: 31 Jan 2027`, `- Jan 2028 intake: 31 Jul 2027`.
  Start Date is the intake the user aims for, and Deadline is the final day for that one.
- **Apply By** (property): the day the USER wants to send it. Only they choose it: never fill it with a round or a deadline.
- **Start Date** (property): when the course or the job starts. Not a deadline."""

_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_DAY = re.compile(r"\b(\d{1,2}) (" + "|".join(_MONTHS) + r")[a-z]*\.?,? (20\d\d)\b", re.I)
_INTAKE = re.compile(r"\b(?:(" + "|".join(_MONTHS) + r")[a-z]*|(spring|summer|fall|autumn|winter)) (20\d\d)\b", re.I)
_LAST = re.compile(r"round|deadline|\blast\b|\bfinal\b|^applications?\b|^apply\b", re.I)
_OTHER = re.compile(r"start|interview|result|open|offer|notif", re.I)

_LINE = {"todo": (re.compile(r"^- \[[ xX]\] \S"), "a box to tick: `- [ ] …`"),
         "list": (re.compile(r"^- (?!\[[ xX]\])\S"), "a bullet: `- …`"),
         "links": (re.compile(r"^- \[[^\]]+\]\((https?://|mailto:)\S+\)$"), "a named link: `- [Name](https://…)`")}
_LINK = re.compile(r"\[([^\]]+)\]\([^)\s]+\)")


def _said(line: str) -> str:
    """What a line is about: 'IELTS 6.5 (5.5 each part)' and 'IELTS' are the same thing."""
    text = _LINK.sub(r"\1", re.sub(r"^- (\[[ xX]\] )?", "", line)).lower()
    return re.sub(r"[^a-z\u00c0-\uffff ]", "", re.split(r"[(:,;0-9]", text)[0]).strip()


def _term(month: int, year: int) -> tuple[int, int]:
    """Starts from July to October are one intake, from November to March the next."""
    return (year, 9) if 7 <= month <= 10 else (year + (month >= 11), 1) if month >= 11 or month <= 3 else (year, month)


def last_days(text: str) -> tuple[list[date], dict[tuple[int, int], date]]:
    """The days to apply by in the Dates section: (the rounds and deadlines, {intake: its last day})."""
    plain: list[date] = []
    intakes: dict[tuple[int, int], date] = {}
    title = ""
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#"):
            title = line.lstrip("#").strip().lower()
            continue
        label, colon, rest = line.lstrip("- ").partition(":")
        days = _DAY.findall(rest.split("(")[0])
        if title != "dates" or not colon or not days or re.search(r"\bclosed\b", rest, re.I):
            continue
        try:
            day = date(int(days[-1][2]), _MONTHS.index(days[-1][1].lower()) + 1, int(days[-1][0]))
        except ValueError:
            continue
        named = _INTAKE.search(label)
        if named:
            month = _MONTHS.index(named[1].lower()) + 1 if named[1] else {"spring": 1, "winter": 1, "summer": 6}.get(named[2].lower(), 9)
            intakes[_term(month, int(named[3]))] = day
        elif _LAST.search(label) and not _OTHER.search(label):
            plain.append(day)
    return plain, intakes


def _day(value) -> date | None:
    text = str((value.get("start") if isinstance(value, dict) else value) or "")[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def deadline_problem(text: str, given, start, saved=None) -> str:
    """What's wrong with the Deadline (`given`; `saved`: the one in Notion, if it isn't being changed) next to the Dates."""
    plain, intakes = last_days(text)
    start = _day(start)
    mine = intakes.get(_term(start.month, start.year)) if start else None
    right = mine or (max(plain) if plain else next(iter(intakes.values())) if len(intakes) == 1 else None)
    now = _day(given) or _day(saved)
    every = {*plain, *intakes.values()}
    if right is None and not every:
        return ""
    if now is None:
        return f"property `Deadline` is missing: it's the final day to apply{f', {right}' if right else ', for the intake in Start Date'}"
    if right is None:
        return "" if now in every else f"`Deadline` is {now}, which isn't one of the days under Dates"
    if now == right or not _day(given) and now not in every:        # (a day the user set by hand stays)
        return ""
    return (f"`Deadline` is {now}, but the last day to apply is {right}: Deadline is always the FINAL one"
            + (", and that one is only a round. Rounds go under Dates" if now in every else ""))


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


def check(ws: Workspace, changes: list[dict], source: str = "assistant") -> None:
    """Refuse proposed opportunities that don't have the shape. Only an agent's proposals come here."""
    for n, change in enumerate(changes if isinstance(changes, list) else [], 1):
        if not isinstance(change, dict) or str(change.get("database", "")).strip().lower() not in (DATABASE.lower(), "opportunity"):
            continue
        op = str(change.get("operation", "")).strip().upper()
        props = {str(k).strip().lower(): v for k, v in (change.get("properties") or {}).items()} if isinstance(change.get("properties") or {}, dict) else {}
        body = change.get("body") if isinstance(change.get("body"), str) else ""
        text_too = op == "CREATE" or bool(body.strip())
        if op not in ("CREATE", "UPDATE") or not text_too and not {"deadline", "apply by"} & set(props):
            continue
        db = resolve_database(ws.registry(), DATABASE)
        has = {p.name.lower(): p.name for p in db.properties}
        wrong: list[str] = []
        category, was = str(props.get("category") or ""), ""
        now: dict = {}
        if props.get("apply by") and source != "me":
            wrong.append("`Apply By` is the day the user chose to send it: leave it out (if they told you the day, use source \"me\")")
        if op == "UPDATE" and change.get("item"):
            pid, _ = proposals._resolve_item(ws, db, str(change["item"]))
            was = bodies.plain(ws.api.block_children(pid), links=True)
            names = [has[k] for k in ("category", "deadline", "start date") if k in has]
            now = {k.lower(): v for k, v in proposals._page_values(ws.api.page(pid), names).items()}
        if op == "CREATE":
            needed = ["Category", "Status", "Organizations"]
            if str(props.get("status") or "").upper() == "TO-APPLY":
                needed += [*RANKED, "Link", "Notes"]
            wrong += [f"property `{has[p.lower()]}` is missing" for p in needed if p.lower() in has and not props.get(p.lower())]
        elif text_too:
            first, _, rest = body.strip().partition("\n")
            if not proposals.REPLACES.match(first.strip()):
                wrong.append("an added text would land at the end, outside its section: read the page with `get`, then send all of it, "
                             "with your change and the user's own lines and ticks, under a first line `Replaces the page.`")
                rest = body
            body = rest
            category = category or str(now.get("category") or "")
        if text_too:
            wrong += problems(body, category.upper() in STUDY, was)
        if "deadline" in has and (late := deadline_problem(body if text_too else was, props.get("deadline"), props.get("start date") or now.get("start date"),
                                                           now.get("deadline"))):
            wrong.append(late)
        if wrong:
            raise QueryError(f"Change {n}: an opportunity's page has one shape, and this one doesn't follow it:\n- " + "\n- ".join(wrong)
                             + f"\n\n{RULES}\n\n{DATES}\n\n{SHAPE}")
