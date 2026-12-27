"""What you wrote in a Notion page, taken apart: short facts, lists to tick, sections of text, and
its links. Pages are written in many ways, so this only trusts simple signs: a heading, a line ending
with a colon, a short line above a long one. Pure functions, tested in tests/."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

LONG = 420                  # characters after which a section starts closed
_CHECK = re.compile(r"^\s*[-*]\s*\[([ xX])\]\s*(.+)$")
_BULLET = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)]|[a-h][.)]|\(\d{1,2}\))\s+")
_FACT = re.compile(r"^([A-Z][^:\n]{1,28}):\s+(\S.{0,110})$")
_LINK = re.compile(r"\[([^\[\]]+)\]\(((?:https?://|mailto:)[^\s)]+)\)")
_BARE = re.compile(r"(?<![\](])\bhttps?://[^\s\])>]+")
_CARD = re.compile(r"^\s*\[link: (\S+)\]$")                                # a bookmark
_WEAK = re.compile(r"^[\[(]*(?:here|tips?|links?|page|more|website|site|info)[\])]*$", re.I)   # says nothing by itself
_WEAK_LEFT = re.compile(r"\s*\[(?:here|tips|link|page|more)\]", re.I)      # the same, from a server that drops addresses


def site(url: str) -> str:
    return urlsplit(url).netloc.removeprefix("www.") or url


def _words(line: str) -> str:
    """A line without its links' addresses; a link that only says "here" goes whole."""
    text = re.sub(r"\[?" + _LINK.pattern + r"\]?", lambda m: "" if _WEAK.match(m.group(1)) else m.group(1), line)
    return re.sub(r"\s+", " ", _WEAK_LEFT.sub("", text).replace("**", "")).strip()


def _exact(line: str) -> str:
    """The words exactly as in Notion, to find the line again there."""
    return _LINK.sub(r"\1", line).strip()


def _plain(text: str) -> str:
    """Prices and names as they are: Markdown would read S$2,700 … S$3,200 as a formula, and A*B … A*B as italics."""
    return re.sub(r"(?<=\w)\*(?=\w)", r"\\*", text.replace("$", "\\$"))


def _heading(line: str, after: str) -> str:
    """The title a line stands for, or ""."""
    raw = line.strip()
    if raw.startswith("#"):
        return _words(raw.lstrip("# "))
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


def read(content: str) -> dict:
    """{facts: [{label, value, url}], checks: [{title, items: [{text, done, url, exact}]}],
    sections: [{title, text, long, start, url}], links: [{label, url, site}], done, total, missing}."""
    lines = [_CARD.sub(r"\1", x.rstrip()) for x in (content or "").splitlines()]
    facts, checks, sections, links = [], [], [], []
    title, title_url, items, text = "", "", [], []

    def close():
        body = re.sub(r"\n{3,}", "\n\n", "\n".join(text)).strip()
        if items:
            checks.append({"title": title or "Checklist", "items": list(items)})
        if body:
            flat = " ".join(_words(re.sub(r"^\s*[-*]\s+", "", x)) for x in body.splitlines() if x.strip())
            sections.append({"title": title if not items else "", "url": title_url if not items else "", "text": _plain(body),
                             "long": len(flat) > LONG, "start": flat[:180].rsplit(" ", 1)[0] + "…" if len(flat) > 180 else flat})
        items.clear()
        text.clear()

    def note(line: str, words: str) -> str:
        """Keep the line's links; returns the first."""
        found = [(m.group(1), m.group(2)) for m in _LINK.finditer(line)]
        found += [("", u.rstrip(".,;")) for u in _BARE.findall(_LINK.sub("", line))]
        for label, url in found:
            if url not in {x["url"] for x in links}:
                # what it's about: its own words, or the line's when it only says "here"
                own = "" if not label or _WEAK.match(label) else label
                about = _BARE.sub("", words).strip(" :-–—") if not own else ""
                if len(about) > 45:
                    about = title or site(url)              # a whole sentence is no name
                links.append({"label": (own or about.split(": ")[0] or site(url))[:70], "url": url, "site": site(url)})
        return found[0][1] if found else ""
    for i, line in enumerate(lines):
        if not line.strip():
            text.append("")
            continue
        found = _CHECK.match(line)
        if found:
            words = _words(found.group(2))
            items.append({"text": words, "done": found.group(1) != " ", "url": note(found.group(2), words), "exact": _exact(found.group(2))})
            continue
        after = next((x for x in lines[i + 1:] if x.strip()), "")
        head = _heading(line, after)
        if head:
            close()
            title = head
            title_url = note(line, head)
            continue
        words = _words(line)
        fact = _FACT.match(words) if not line.startswith((" ", "\t")) and not _BULLET.match(line) else None
        url = note(line, words)
        if fact and not text and len(facts) < 8 and not _BARE.search(fact.group(2)):
            facts.append({"label": fact.group(1), "value": fact.group(2), "url": url})
            continue
        # each line of the page stays a line of its own
        shown = _WEAK_LEFT.sub("", line).strip() if not url else line.strip()
        text.append("- " + _BULLET.sub("", shown).strip() if _BULLET.match(shown) and shown[0] in "-*•" else "\n" + shown + "\n")
    close()
    every = [x for c in checks for x in c["items"]]
    return {"facts": [f for f in facts if f["label"].lower() != "deadline"], "checks": checks, "sections": sections, "links": links,
            "done": sum(x["done"] for x in every), "total": len(every), "missing": [x["text"] for x in every if not x["done"]]}
