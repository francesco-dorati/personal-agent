"""What you wrote in a Notion page, taken apart: short facts, lists to tick, and sections of text.
Pages are written in many ways, so this only trusts simple signs: a heading, a line ending with a
colon, a short line above a long one. Pure functions, tested in tests/."""
from __future__ import annotations

import re

LONG = 420                  # characters after which a section starts closed
_CHECK = re.compile(r"^\s*[-*]\s*\[([ xX])\]\s*(.+)$")
_BULLET = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)]|[a-h][.)]|\(\d{1,2}\))\s+")
_FACT = re.compile(r"^([A-Z][^:\n]{1,28}):\s+(\S.{0,110})$")
_LINK_WORDS = re.compile(r"\s*\[(?:here|tips|link|page|more)\]", re.I)     # what's left of a link's text


def _clean(line: str) -> str:
    return _LINK_WORDS.sub("", line).replace("**", "").strip()


def _plain(text: str) -> str:
    """Prices and names as they are: Markdown would read S$2,700 … S$3,200 as a formula, and A*B … A*B as italics."""
    return re.sub(r"(?<=\w)\*(?=\w)", r"\\*", text.replace("$", "\\$"))


def _heading(line: str, after: str) -> str:
    """The title a line stands for, or ""."""
    raw = line.strip()
    if raw.startswith("#"):
        return _clean(raw.lstrip("# "))
    text = _clean(raw).strip("—–- ")
    if not text or len(text) > 60 or _BULLET.match(raw) and not re.match(r"^[A-H]\. [A-Z]", raw):
        return ""
    if text.endswith(":"):
        return text[:-1]
    if raw[0] in "—–" or re.match(r"^[A-H]\. [A-Z]", after.strip()) and not raw[-1] in ".;" and len(text.split()) <= 5 or (len(after) > 120 and text[-1] not in ".;,)!?" and len(text.split()) <= 8):
        return text
    return ""


def read(content: str) -> dict:
    """{facts: [{label, value}], checks: [{title, items: [{text, done}]}], sections: [{title, text, long, start}],
    done, total, missing}."""
    lines = [x.rstrip() for x in (content or "").splitlines()]
    facts, checks, sections = [], [], []
    title, items, text = "", [], []

    def close():
        body = re.sub(r"\n{3,}", "\n\n", "\n".join(text)).strip()
        if items:
            checks.append({"title": title or "Checklist", "items": list(items)})
        if body:
            flat = re.sub(r"\s+", " ", re.sub(r"^[-*]\s+", "", body, flags=re.M))
            sections.append({"title": title if not items else "", "text": _plain(body), "long": len(body) > LONG,
                             "start": flat[:180].rsplit(" ", 1)[0] + "…" if len(flat) > 180 else flat})
        items.clear()
        text.clear()
    for i, line in enumerate(lines):
        if not line.strip():
            text.append("")
            continue
        found = _CHECK.match(line)
        if found:
            items.append({"text": _clean(found.group(2)), "done": found.group(1) != " "})
            continue
        after = next((x for x in lines[i + 1:] if x.strip()), "")
        head = _heading(line, after)
        if head:
            close()
            title = head
            continue
        fact = _FACT.match(_clean(line)) if not line.startswith((" ", "\t")) and not _BULLET.match(line) else None
        if fact and not text and len(facts) < 8:
            facts.append({"label": fact.group(1), "value": fact.group(2)})
            continue
        # each line of the page stays a line of its own
        text.append(_clean(line) if _BULLET.match(line) and line.strip()[0] in "-*•" else "\n" + _clean(line) + "\n")
        if text[-1][:1] not in "\n":
            text[-1] = "- " + _BULLET.sub("", line).strip()
    close()
    every = [x for c in checks for x in c["items"]]
    return {"facts": [f for f in facts if f["label"].lower() != "deadline"], "checks": checks, "sections": sections,
            "done": sum(x["done"] for x in every), "total": len(every), "missing": [x["text"] for x in every if not x["done"]]}
