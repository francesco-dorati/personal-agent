"""The text of an application's page in Notion: one structure for all of them, kept by the app.

A page is a list of sections, each under a `## heading`. The ones in SECTIONS have a fixed place and a
shape (a list to tick, lines, links, or free text); any other heading is a section of your own.
`organize` puts a page written any other way into that shape without losing a line; the edits are
small functions from a text to a text, which the server then writes to Notion line by line.
Pure functions, tested in tests/."""
from __future__ import annotations

import datetime as dt
import re
from urllib.parse import urlsplit

LONG = 700                  # characters after which a text starts closed
# key, heading, shape, what to write there
SECTIONS = [
    ("about", "What it is", "text", "In two lines: what, where, how long"),
    ("why", "Why", "text", "Why you want it, and what worries you"),
    ("dates", "Dates", "list", "Round 2: 10 Jan 2027"),
    ("requirements", "Requirements", "todo", "Something you need to be or have"),
    ("documents", "Documents", "todo", "Something you have to send"),
    ("admission", "Admission", "list", "How you apply, then how they choose"),
    ("people", "People to contact", "people", "A name: a professor, a lab"),
    ("money", "Money", "list", "Stipend, fees, what is left"),
    ("ask", "To find out", "todo", "Something you don't know yet"),
    ("links", "Links", "links", "https://"),
    ("notes", "Notes", "text", "Thoughts and what happened, with the date"),
    ("original", "Original text", "text", "What you pasted from their website, as it was")]
_KEYS = [k for k, *_ in SECTIONS]
_TITLE = {k: t for k, t, _, _ in SECTIONS}
_SHAPE = {k: s for k, _, s, _ in SECTIONS}
_HINT = {k: h for k, _, _, h in SECTIONS}
_BY_TITLE = {t.lower(): k for k, t, _, _ in SECTIONS}
APART = {"ask", "people"}   # lists to tick that aren't about being ready to send it
START = ["about", "why", "dates", "requirements", "documents", "admission", "people", "money", "ask", "links", "notes"]   # a new application's page
# the headings people write for the same thing
_ALIASES = [("links", r"^(links?|sources?|websites?)$"), ("ask", r"to find out|to check|open questions?|^next( steps?)?$"),
            ("documents", r"documents?\b|materials|^what to send"), ("requirements", r"requirement|eligib|^needs$|criteria"),
            ("dates", r"^(dates?|deadlines?|timeline|key dates|schedule|application periods?)$"), ("people", r"^(professors?|supervisors?|labs?|people|contacts?|who to (contact|ask|write to))\b|to contact$"),
            ("admission", r"^(admissions?|how to apply|to apply|application process|application procedures?|steps|selection( stage| process)?|interviews?)$"),
            ("money", r"^pay\b|^money|tuition|\bfees?\b|s[ch]*olarships?\b|\bcosts?\b|stipend|funding|^terms$"),
            ("why", r"^why\b|^risks?$|^focus check|^fit$"), ("about", r"^(what|what it is|what is it|about|topic|overview|in short|programme?)$"),
            ("notes", r"^(notes?|updates?)$|^\d{4}-\d\d-\d\d")]

_CHECK = re.compile(r"^(\s*)[-*]\s*\[([ xX])\]\s*(.*)$")
_BULLET = re.compile(r"^\s*(?:[-*•+]|\d{1,2}[.)]|[a-h][.)]|\(\d{1,2}\))\s+")
_FACT = re.compile(r"^([A-Z][^:\n]{1,28}):\s+(\S.{0,140})$")
_LINK = re.compile(r"\[([^\[\]]+)\]\(((?:https?://|mailto:)[^\s)]+)\)")
_BARE = re.compile(r"(?<![\](])\bhttps?://[^\s\])>]+")
_CARD = re.compile(r"^\s*\[link: (\S+)\]$")                                # a bookmark
_WEAK = re.compile(r"^[\[(]*(?:here|tips?|links?|page|more|website|site|info)[\])]*$", re.I)   # says nothing by itself
_WEAK_LEFT = re.compile(r"\s*\[(?:here|tips|link|page|more)\]", re.I)      # the same, from a server that drops addresses
_HEAD = re.compile(r"^(#{1,2})\s+(.*)$")


def site(url: str) -> str:
    return urlsplit(url).netloc.removeprefix("www.") or url


def _words(line: str) -> str:
    """A line without its links' addresses; a link that only says "here" goes whole."""
    text = re.sub(r"\[?" + _LINK.pattern + r"\]?", lambda m: "" if _WEAK.match(m.group(1)) else m.group(1), line)
    return re.sub(r"\s+", " ", _WEAK_LEFT.sub("", text).replace("**", "")).strip()


def _plain(text: str) -> str:
    """Prices and names as they are: Markdown would read S$2,700 … S$3,200 as a formula, and A*B … A*B as italics."""
    return re.sub(r"(?<=\w)\*(?=\w)", r"\\*", text.replace("$", "\\$"))


def _key(title: str) -> str:
    """The section a heading stands for, or ""."""
    text = _words(title).strip(" :—–-").lower()
    return _BY_TITLE.get(text) or next((k for k, p in _ALIASES if re.search(p, text)), "")


# ── a page into its sections, and back ────────────────────────────────────

def split(text: str) -> tuple[list[str], list[dict]]:
    """(the lines before the first heading, [{title, lines}])."""
    top: list[str] = []
    out: list[dict] = []
    for line in (text or "").replace("\r\n", "\n").split("\n"):
        head = _HEAD.match(line)
        if head:
            out.append({"title": head.group(2).strip(), "lines": []})
        elif line.strip():
            (out[-1]["lines"] if out else top).append(line.rstrip())
    return top, out


def join(sections: list[dict]) -> str:
    """The text of a page. Known sections in their order, yours before the original text."""
    def place(x: dict) -> int:
        key = _BY_TITLE.get(x["title"].lower())
        return _KEYS.index(key) * 2 if key else _KEYS.index("notes") * 2 + 1
    return "\n".join("\n".join([f"## {x['title']}", *x["lines"]]) for x in sorted(sections, key=place))


def tidy(text: str) -> bool:
    """Is it in the common structure already? (An empty page is.)"""
    top, found = split(text)
    titles = [x["title"].lower() for x in found]
    return not top and len(set(titles)) == len(titles) and all(t in _BY_TITLE or not _key(t) for t in titles)


def _heading(line: str, after: str) -> str:
    """The title a line stands for in a text without headings, or ""."""
    raw = line.strip()
    text = _words(raw).strip("—–- ")
    if not text or len(text) > 60 or _BULLET.match(raw) and not re.match(r"^[A-H]\. [A-Z]", raw):
        return ""
    if text.endswith(":"):
        return text[:-1].strip()
    if raw[0] in "—–":
        return text
    if re.match(r"^[A-H]\. [A-Z]", after.strip()) and raw[-1] not in ".;" and len(text.split()) <= 5:
        return text                                                     # above "A. First group"
    if len(_words(after)) > 120 and text[-1] not in ".;,)!?" and len(text.split()) <= 8:
        return text
    return ""


def organize(text: str) -> str:
    """The same page in the common structure. Every line is still there: those that fit no section
    stay together, in their order, under Original text."""
    if tidy(text):
        return text
    lines = [_CARD.sub(r"\1", x.rstrip()) for x in (text or "").split("\n")]
    body: dict[str, list[str]] = {}
    own: list[dict] = []
    links: list[tuple[str, str]] = []

    def add(key: str, *what: str) -> None:
        body.setdefault(key, []).extend(what)

    def link(label: str, url: str) -> None:
        if url not in {u for _, u in links}:
            links.append((re.sub(r"[\[\]]", "", label).strip(" :-–—·,")[:80] or site(url), url))

    def take_weak(line: str) -> str:
        """Its "here" links, named after the line, go to Links."""
        words = _words(line)
        for m in _LINK.finditer(line):
            if _WEAK.match(m.group(1)):
                said = m.group(1).strip("[]() ")
                name = _BULLET.sub("", re.sub(r"^\s*[-*]\s*\[[ xX]\]\s*", "", words)).split(": ")[0].strip(" :")
                link(name if said.lower() == "here" or not name else f"{name}: {said}", m.group(2))
        return re.sub(r"\s*\[?" + _LINK.pattern + r"\]?", lambda m: "" if _WEAK.match(m.group(1)) else m.group(0), line)

    def put(key: str, line: str, ticks: bool) -> None:
        shape = _SHAPE[key]
        fact = _FACT.match(_words(line)) if ticks and line[:1].isalpha() else None       # "Fees: …", under the last list
        other = _key(fact.group(1)) if fact else ""
        if other and other != key and _SHAPE[other] == "list":
            put(other, line, False)
            return
        if shape == "text":
            add(key, line)
            return
        if shape == "links":
            for m in _LINK.finditer(line):
                link(m.group(1), m.group(2))
            left = _LINK.sub("", line)
            for url in _BARE.findall(left):
                link(site(url), url.rstrip(".,;"))
            rest = _BULLET.sub("", _BARE.sub("", left)).strip(" ·,;:-")
            if rest:
                add("notes", rest)
            return
        line = take_weak(line)
        box = _CHECK.match(line)
        what = (box.group(3) if box else _BULLET.sub("", line)).strip().rstrip(";")
        if not what:
            return
        if shape == "list":
            add(key, f"- {what}")
        elif box:
            add(key, f"- [{'x' if box.group(2) != ' ' else ' '}] {what}")
        elif ticks or len(what) > 260:                              # a remark among boxes
            add("notes", what)
        else:
            add(key, f"- [ ] {what}")
    # a line that goes on in the next one ("ranking (if the" / "school can't, …)")
    whole: list[str] = []
    for x in lines:
        if whole and whole[-1].count("(") > whole[-1].count(")") and x.strip() and not _HEAD.match(x) and ")" in x + " ".join(lines[len(whole):len(whole) + 3]):
            whole[-1] += " " + x.strip()
        else:
            whole.append(x)
    lines = whole
    # which lines belong together
    parts: list[tuple[str, str, list[str], bool]] = [("", "", [], False)]        # (heading, its line, lines, a real heading?)
    real = False                                                    # before the first one, any short line can be a title
    for i, line in enumerate(lines):
        head = _HEAD.match(line)
        after = next((x for x in lines[i + 1:] if x.strip()), "")
        real = real or bool(head)
        name = head.group(2) if head else "" if real else _heading(line, after)
        if name:
            parts.append((_words(name), line, [], real))
        elif line.strip():
            parts[-1][2].append(line)
    for name, raw, inside, real in parts:
        key = _key(name) if name else ""
        if key == "original" and real:
            add("original", *inside)
        elif key:
            take_weak(raw)                                          # the heading's own links
            if key == "notes" and name.lower() not in ("notes", "note", "updates", "update"):
                add("notes", f"### {name}")
            elif key in ("why", "money") and real and body.get(key) and name.lower() != _TITLE[key].lower():
                add(key, *([f"### {name}"] if _SHAPE[key] == "text" else []))
            ticks = any(_CHECK.match(x) for x in inside)
            for line in inside:
                put(key, line, ticks)
        elif name and real:
            own.append({"title": name, "lines": inside})
        else:                                                       # before any heading, or under one that says nothing
            boxes = [x for x in inside if _CHECK.match(x)]
            loose = []
            for line in inside:
                fact = _FACT.match(_words(line)) if not name and not _BULLET.match(line) and not line.startswith(" ") else None
                where = _key(fact.group(1)) if fact else ""
                if line in boxes:
                    put("documents", line, True)
                elif where and _SHAPE[where] == "list":
                    put(where, line, False)
                elif fact and where == "about":
                    add("about", line)
                else:
                    loose.append(line)
            if name or sum(map(len, loose)) > 600:
                add("original", *([raw] if name else []), *loose)
            else:
                add("about", *loose)
    if links:
        body["links"] = [f"- [{label}]({url})" for label, url in links]
    out = join([{"title": _TITLE[k], "lines": v} for k, v in body.items() if v] + own)
    # nothing may get lost: a line that isn't there any more goes to the original text
    def bare(x: str) -> str:
        return re.sub(r"\W+", "", _BARE.sub("", _LINK.sub(r"\1", re.sub(r"^\s*[-*]\s*\[[ xX]\]", "", _BULLET.sub("", x)))).lower())
    have, urls = bare(out.replace("\n", " ")), set(re.findall(r"https?://[^\s)\]>]+", out))
    heads = {raw for _, raw, _, _ in parts if raw}
    lost = [x for x in lines if x.strip() and x not in heads and (bare(_words(x)) not in have or not
            {u.rstrip(".,;") for u in re.findall(r"https?://[^\s)\]>]+", x)} <= {u.rstrip(".,;") for u in urls})]
    if lost:
        top, found = split(out)
        old = next((x for x in found if x["title"] == _TITLE["original"]), None)
        if old is None:
            found.append(old := {"title": _TITLE["original"], "lines": []})
        old["lines"] += lost
        out = join(found)
    return out


# ── what the page shows ───────────────────────────────────────────────────

def _row(i: int, line: str) -> dict:
    box = _CHECK.match(line)
    text = box.group(3) if box else _BULLET.sub("", line).strip()
    links = _LINK.findall(text)
    whole = _LINK.fullmatch(text.strip())
    bare = _BARE.search(_LINK.sub("", text))
    return {"at": i, "tick": bool(box), "done": bool(box) and box.group(2) != " ", "raw": text, "text": _words(text) or text,
            "label": whole.group(1) if whole else "" if bare else text, "url": links[0][1] if links else bare.group(0) if bare else ""}


def sections(text: str) -> list[dict]:
    """What to show, also for a page that isn't in order yet: {at, key, title, shape, hint, rows, body, show, long, start}."""
    out = []
    for at, x in enumerate(split(organize(text))[1]):
        key = _BY_TITLE.get(x["title"].lower(), "")
        shape = _SHAPE.get(key) or ("todo" if any(_CHECK.match(y) for y in x["lines"]) else "text")
        body = "\n".join(x["lines"])
        shown = "\n".join(y if _BULLET.match(y) or _BULLET.match(y.strip()) else f"\n{y}\n" for y in x["lines"])
        flat = " ".join(_words(_BULLET.sub("", y.lstrip("# "))) for y in x["lines"])
        out.append({"at": at, "key": key, "title": x["title"], "shape": shape, "hint": _HINT.get(key, "Something to do or to have"),
                    "rows": [_row(i, y) for i, y in enumerate(x["lines"])] if shape != "text" else [],
                    "body": body, "show": _plain(re.sub(r"\n{3,}", "\n\n", shown).strip()), "long": len(flat) > LONG or key == "original",
                    "start": flat[:180].rsplit(" ", 1)[0] + "…" if len(flat) > 180 else flat})
    return out


_DAY = re.compile(r"\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*,? (20\d\d)\b", re.I)
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def rounds(text: str) -> list[dict]:
    """The rounds you can apply in, from the Dates section: "Round 2: 12 Jan 2027 (interview…)" → {label, date},
    in order. Of a range, the last day counts. The other dates (interviews, the start) aren't rounds."""
    out = []
    for x in split(organize(text))[1]:
        if _BY_TITLE.get(x["title"].lower()) != "dates":
            continue
        for y in x["lines"]:
            label, colon, rest = _words(_BULLET.sub("", y)).partition(":")
            if not colon or len(label) > 40 or not re.search(r"round|intake|deadline|entry", label, re.I) or re.search(r"interview|result|start", label, re.I):
                continue
            found = _DAY.findall(rest.split("(")[0])
            if found:
                day, month, year = found[-1]
                try:
                    out.append({"label": label.strip(), "date": dt.date(int(year), _MONTHS.index(month.lower()[:3]) + 1, int(day)).isoformat()})
                except ValueError:
                    pass
    return sorted(out, key=lambda r: r["date"])


_SEASONS = {"spring": 1, "winter": 1, "summer": 6, "fall": 9, "autumn": 9}
_WHEN = re.compile(r"\b(" + "|".join(_SEASONS) + r"|" + "|".join(m + r"[a-z]*" for m in _MONTHS) + r")\.? (20\d\d)\b", re.I)


def intake(month: int, year: int) -> str:
    """The intake a start belongs to, as "2027-09": terms that start from July to October are one, from November to March the next."""
    if 7 <= month <= 10:
        return f"{year}-09"
    return f"{year + (month >= 11)}-01" if month >= 11 or month <= 3 else f"{year}-{month:02d}"


def _intakes_in(words: str) -> list[str]:
    return [intake(_SEASONS.get(m.lower()) or _MONTHS.index(m.lower()[:3]) + 1, int(y)) for m, y in _WHEN.findall(words)]


def intakes(text: str) -> dict[str, dict]:
    """The intakes named in the Dates section: "Jan 2028 intake: 31 Jul 2027", "Start: 1 Sep 2027" →
    {"2028-01": {"date": "2027-07-31", "closed": False}}. The date is the last day to apply for that one, if it says."""
    out: dict[str, dict] = {}
    for x in split(organize(text))[1]:
        if _BY_TITLE.get(x["title"].lower()) != "dates":
            continue
        for y in x["lines"]:
            label, colon, rest = _words(_BULLET.sub("", y)).partition(":")
            if not colon or len(label) > 40:
                continue
            if re.match(r"starts?\b", label, re.I):
                for key in _intakes_in(rest):
                    out.setdefault(key, {"date": "", "closed": False})
                continue
            days = _DAY.findall(rest.split("(")[0])
            for key in _intakes_in(label):
                shut = bool(re.search(r"\bclosed\b", rest, re.I))
                date = "" if shut or not days else f"{int(days[-1][2])}-{_MONTHS.index(days[-1][1].lower()[:3]) + 1:02d}-{int(days[-1][0]):02d}"
                out[key] = {"date": date, "closed": shut}
    return out


def missing(text: str) -> list[dict]:
    """The sections it could still have."""
    have = {x["key"] for x in sections(text)}
    return [{"key": k, "title": t} for k, t, _, _ in SECTIONS if k not in have and k != "original"]


def summary(text: str) -> dict:
    """For the card: {ready, needed, missing, gist}. What you still have to find out doesn't count."""
    found = sections(text)
    every = [r for x in found if x["shape"] == "todo" and x["key"] not in APART for r in x["rows"] if r["tick"]]
    gist = next((x["start"] for k in ("about", "why", "original") for x in found if x["key"] == k and x["start"]), "")
    return {"ready": sum(r["done"] for r in every), "needed": len(every), "missing": [r["text"] for r in every if not r["done"]], "gist": gist}


# ── changes: a text in, a text out ────────────────────────────────────────

def _one_line(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _line(shape: str, text: str, url: str = "", done: bool = False, indent: str = "") -> str:
    if shape == "links":
        text, url = _one_line(text), _one_line(url)
        if not url and _BARE.fullmatch(text):
            text, url = "", text
        if url and "://" not in url and not url.startswith("mailto:"):
            url = "https://" + url
        url = url.replace("(", "%28").replace(")", "%29").replace(" ", "%20")
        return f"- [{re.sub(r'[][]', '', text) or site(url)}]({url})" if url else f"- {text}"
    return f"{indent}- [{'x' if done else ' '}] {_one_line(text)}" if shape in ("todo", "people") else f"{indent}- {_one_line(text)}"


def _change(text: str, at: int, how) -> str:
    """`how(section, all)` changes one section (as numbered by `sections`)."""
    found = split(organize(text))[1]
    if not 0 <= at < len(found):
        return text
    how(found[at], found)
    return join(found)


def set_row(text: str, at: int, row: int, words: str, url: str = "") -> str:
    """New words for a line; none takes it away."""
    shape = next((x["shape"] for x in sections(text) if x["at"] == at), "")

    def how(x, _):
        if not 0 <= row < len(x["lines"]):
            return
        box = _CHECK.match(x["lines"][row])
        if not words.strip() and not url.strip():
            del x["lines"][row]
        else:
            indent = re.match(r"^\s*", x["lines"][row]).group(0)
            x["lines"][row] = _line(shape if shape == "links" or box else "list", words, url, bool(box) and box.group(2) != " ", indent)
    return _change(text, at, how)


def tick(text: str, at: int, row: int, done: bool) -> str:
    def how(x, _):
        if 0 <= row < len(x["lines"]) and (box := _CHECK.match(x["lines"][row])):
            x["lines"][row] = f"{box.group(1)}- [{'x' if done else ' '}] {box.group(3)}"
    return _change(text, at, how)


def add_row(text: str, at: int, words: str) -> str:
    shape = next((x["shape"] for x in sections(text) if x["at"] == at), "list")
    found = _LINK.search(words) if shape == "links" else None
    bare = _BARE.search(words) if shape == "links" and not found else None
    new = (_line("links", found.group(1), found.group(2)) if found else
           _line("links", words.replace(bare.group(0), "").strip(" :-–"), bare.group(0)) if bare else _line(shape, words))
    return _change(text, at, lambda x, _: x["lines"].append(new)) if words.strip() else text


def set_section(text: str, at: int, title: str, body: str) -> str:
    """A section rewritten as text. A heading inside it starts another section."""
    def how(x, found):
        name = _one_line(title).lstrip("# ")
        if name and name.lower() not in {y["title"].lower() for y in found if y is not x}:
            x["title"] = name
        top, more = split(body)
        x["lines"] = top
        found += more
    return _change(text, at, how)


def add_section(text: str, name: str) -> str:
    """A known one (its key) or one of your own. The text gets an empty heading, to be filled."""
    title = _TITLE.get(name) or _one_line(name).lstrip("# ")
    top, found = split(organize(text))
    if not title or title.lower() in {x["title"].lower() for x in found}:
        return organize(text)
    return join([*found, {"title": title, "lines": []}])


def empty() -> str:
    """The page of a new application: the headings, to be filled."""
    return "\n".join(f"## {_TITLE[k]}" for k in START)


# ── people, places and applications of yours, named in the text ───────────
# In Notion they are links to their page; in the app they open here, and are written as @Name.

def page_id(url: str) -> str:
    """The Notion page a link goes to, or ""."""
    parts = urlsplit(url)
    if not re.search(r"(^|\.)notion\.(so|com|site)$", parts.netloc):
        return ""
    last = parts.path.rstrip("/").rsplit("/", 1)[-1]
    found = re.search(r"[0-9a-f]{32}$", last.replace("-", ""))
    return found.group(0) if found else last


def link_names(text: str, known: list[dict]) -> str:
    """@Sam Lee → a link to Sam Lee's page. `known`: [{name, url}]."""
    for x in sorted(known, key=lambda x: -len(x["name"])):
        if x["url"] and x["name"]:
            text = re.sub(rf"(?<![\w\[])@{re.escape(x['name'])}(?!\w)", lambda _, x=x: f"[{re.sub(r'[][]', '', x['name'])}]({x['url']})", text, flags=re.I)
    return text


def name_links(text: str, known: list[dict]) -> str:
    """The other way, for editing."""
    names = {page_id(x["url"]): x["name"] for x in known if x["url"]}
    return _LINK.sub(lambda m: f"@{m.group(1)}" if names.get(page_id(m.group(2)) or "-") == m.group(1) else m.group(0), text)


def drop_section(text: str, at: int) -> str:
    return _change(text, at, lambda x, found: found.remove(x))
