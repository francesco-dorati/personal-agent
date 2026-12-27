"""One waiting change, as the page it's about: every line of the page as it would be, marked as the same,
new, changed (with what it said before) or removed. From the server's `change` tool.
Pure functions, tested in tests/."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from .page_text import _BULLET, _BY_TITLE, _CHECK, _LINK, _key, _words

ALIKE = 0.5                 # how much two lines must share to be one line that changed
FEW, SHORT = 4, 300         # removed lines, and characters, shown at once; more start closed
_COMMON = {"the", "a", "an", "of", "and", "or", "to", "in", "for", "with", "at", "on", "is", "are", "you", "your", "from", "by", "year", "month"}


def _lines(text: str) -> list[dict]:
    """The lines with words, each with its section."""
    out, title = [], ""
    for raw in (text or "").replace("\r\n", "\n").split("\n"):
        if not raw.strip() or raw.strip() in ("-", "---"):
            continue
        head = re.match(r"^(#{1,2})\s+(.*)$", raw)
        if head:
            title = _words(head.group(2))
            out.append({"head": True, "text": title, "title": title, "raw": raw})
            continue
        box, sub = _CHECK.match(raw), re.match(r"^#{3,6}\s+(.*)$", raw)
        what = box.group(3) if box else sub.group(1) if sub else _BULLET.sub("", raw).strip()
        link = _LINK.search(what)
        out.append({"head": False, "title": title, "raw": what, "text": _words(what) or what, "url": link.group(2) if link else "",
                    "kind": "box" if box else "sub" if sub else "item" if _BULLET.match(raw) else "text",
                    "done": bool(box) and box.group(2) != " "})
    return out


def _place(title: str) -> str:
    return _BY_TITLE.get(title.lower()) or _key(title) or title.lower()


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[\w*]+", text.lower()) if w not in _COMMON}


def _alike(a: dict, b: dict) -> float:
    """How likely `b` is `a` rewritten, 0 to 1. In the same section, sharing the words that matter is enough."""
    one, two = a["tokens"], b["tokens"]
    shared = len(one & two)
    if not shared:
        return 0.0
    score = SequenceMatcher(None, a["text"].lower(), b["text"].lower(), autojunk=False).ratio() if shared * 4 >= min(len(one), len(two)) else 0.0
    if a["place"] == b["place"]:
        score = max(score, 0.75 * shared / min(len(one), len(two)))
    return score


def compare(before: str, after: str) -> dict:
    """{sections: [{title, state, lines, gone}], gone, added, changed, removed}. A line is {kind, text, url, done, state,
    before}; `gone`: what isn't there any more, under its section, or at the end when that went too."""
    old, new = _lines(before), _lines(after)
    for x in old + new:
        x["place"], x["tokens"] = _place(x["title"]), _tokens(x["text"])
    left = [x for x in old if not x["head"]]
    todo = []
    for x in new:                                               # the same words, wherever they were
        if x["head"]:
            continue
        same = [y for y in left if y["raw"] == x["raw"]]
        if same:
            y = next((y for y in same if y["place"] == x["place"]), same[0])
            left.remove(y)
            ticked = y["done"] != x["done"] and "box" in (y["kind"], x["kind"])
            x["state"], x["before"] = ("changed", "Ticked" if y["done"] else "Not ticked") if ticked else ("same", "")
        else:
            todo.append(x)
    pairs = sorted(((_alike(y, x), i, j) for i, x in enumerate(todo) for j, y in enumerate(left)), key=lambda p: -p[0])
    used_new, used_old = set(), set()
    for score, i, j in pairs:
        if score < ALIKE:
            break
        if i in used_new or j in used_old:
            continue
        used_new.add(i), used_old.add(j)
        x, y = todo[i], left[j]
        same_words = x["text"] == y["text"]
        x["state"], x["before"] = "changed", f"{y['text']} ({y['url'] or 'no link'})" if same_words and x["url"] != y["url"] else y["text"]
        if same_words and x["url"] == y["url"]:
            x["state"], x["before"] = "same", ""
    for i, x in enumerate(todo):
        if i not in used_new:
            x["state"], x["before"] = "added", ""
    left = [y for j, y in enumerate(left) if j not in used_old]
    heads, sections = {x["place"] for x in old if x["head"]}, []
    for x in new:
        if x["head"]:
            sections.append({"title": x["text"], "place": x["place"], "state": "same" if x["place"] in heads else "added", "lines": [], "gone": []})
            continue
        if not sections:
            sections.append({"title": "", "place": "", "state": "same", "lines": [], "gone": []})
        sections[-1]["lines"].append(x)
    rest = []
    for y in left:
        y["state"], y["before"] = "removed", ""
        home = next((s for s in sections if s["place"] == y["place"]), None) if y["title"] else None
        (home["gone"] if home else rest).append(y)
    lines = [x for s in sections for x in s["lines"]]
    return {"sections": sections, "gone": rest, "added": sum(x["state"] == "added" for x in lines),
            "changed": sum(x["state"] == "changed" for x in lines), "removed": len(left)}


def many(gone: list[dict]) -> bool:
    return len(gone) > FEW or sum(len(x["text"]) for x in gone) > SHORT


def counted(added: int, changed: int, removed: int) -> str:
    return ", ".join(f"{n} {word}" for n, word in ((added, "added"), (changed, "changed"), (removed, "removed")) if n)


def view(got: dict) -> dict:
    """What the page shows of a change: the properties and the text, marked; nothing is marked on a new item."""
    create = got.get("op") == "CREATE"
    text = compare(got.get("text_before") or "", got.get("text_after") or "")
    props = []
    for p in got.get("properties") or []:
        if p.get("type") == "title" and not p.get("changed"):
            continue
        state = "same" if create or not p.get("changed") else "added" if not p.get("before") else "removed" if not p.get("value") else "changed"
        if p.get("type") == "title" and create:
            continue
        value = str(p.get("value") or "")
        props.append({"name": p.get("name") or "", "value": value or str(p.get("before") or ""), "before": str(p.get("before") or "") if state == "changed" else "",
                      "state": state, "edited": bool(p.get("edited")), "url": value if value.startswith(("http://", "https://")) else ""})
    if create:
        for s in text["sections"]:
            s["state"] = "same"
            for x in s["lines"]:
                x["state"] = "same"
        text.update(added=0)
    n = [sum(p["state"] == s for p in props) for s in ("added", "changed", "removed")]
    return {"n": got.get("n") or 0, "title": got.get("title") or "", "create": create, "props": props, "sections": text["sections"], "gone": text["gone"],
            "added": n[0] + text["added"], "changed": n[1] + text["changed"], "removed": n[2] + text["removed"],
            "counts": "New page" if create else counted(n[0] + text["added"], n[1] + text["changed"], n[2] + text["removed"]) or "Nothing changes",
            "summary": got.get("summary") or "", "warnings": got.get("warnings") or []}
