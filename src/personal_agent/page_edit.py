"""Writing the text of an item's page: the user edits it in an app, as Markdown.

The new text is compared with the page line by line. Blocks whose lines are still there stay as they
are (with their colours, comments and nested blocks); a block that only changed its words is updated
in place; the rest is added or moved to Notion's trash. What Markdown can't hold (images, files,
sub-pages, tables…) is never removed: a text without its line is refused.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from . import bodies, proposals, tools
from .blocks import _render
from .query import QueryError, resolve_database
from .workspace import Workspace

EDITABLE = {"paragraph", "heading_1", "heading_2", "heading_3", "heading_4", "bulleted_list_item", "numbered_list_item", "to_do", "quote",
            "divider", "code", "bookmark", "link_preview", "toggle", "callout"}
MAX_CHARS = 60000


class _One:
    """The page's first level, already read; deeper ones come from Notion."""
    def __init__(self, api, block):
        self.api, self.block = api, block

    def block_children(self, block_id):
        return [self.block] if block_id == "" else self.api.block_children(block_id)


def _lines(api, block: dict) -> list[str]:
    out: list[str] = []
    _render(_One(api, block), "", 0, out)
    return "\n".join(out).split("\n")


def _same(line: str) -> str:
    """How lines are compared: a list's numbers depend on what comes before."""
    return re.sub(r"^\d+\. ", "1. ", re.sub(r"\s+", " ", line).strip())


def _full(lines: list[str]) -> list[str]:
    return [x for x in map(_same, lines) if x]


def _updatable(old: dict, new: dict) -> bool:
    kind = old["type"]
    return (kind == new["type"] and kind not in ("divider", "code") and "rich_text" in new[kind]
            and not old.get("has_children") and not new[kind].get("children"))


def write_page(ws: Workspace, item: str, database: str, content: str, was: str, source: str = "me") -> str:
    """Make the page of an item say `content`. `was`: the text the user started from; if the page says
    something else by now, nothing is written."""
    proposals._no_worker("write_page")
    if source != "me":
        raise QueryError("Only the user's own edits in an app. To suggest a text, use propose with a `body`.")
    db = resolve_database(ws.registry(), database)
    if proposals.approval_level(db) == "context":
        raise QueryError("Context changes need a proposal.")
    if len(content) > MAX_CHARS:
        raise QueryError(f"The text is {len(content)} characters; at most {MAX_CHARS}.")
    pid, title = proposals._resolve_item(ws, db, str(item))
    old = [(b, _lines(ws.api, b)) for b in ws.api.block_children(pid)]
    if _full([x for _, lines in old for x in lines]) != _full(was.split("\n")):
        raise QueryError(f"{title} was changed in Notion in the meantime: refresh, then try again.")

    # each old line knows its block; a block stays only if all its lines are still there, together
    before = [(i, _same(x)) for i, (_, lines) in enumerate(old) for x in lines if x.strip()]
    after = [x for x in content.replace("\r\n", "\n").split("\n") if x.strip()]
    kept: dict[int, int] = {}                                    # old block → where its lines start in `after`
    size = {i: sum(bool(x.strip()) for x in lines) for i, (_, lines) in enumerate(old)}
    for a, b, n in SequenceMatcher(None, [x for _, x in before], [_same(x) for x in after], autojunk=False).get_matching_blocks():
        for k in range(n):
            i = before[a + k][0]
            first = k == 0 or before[a + k - 1][0] != i
            if first and (a + k == 0 or before[a + k - 1][0] != i) and k + size[i] <= n:
                kept[i] = b + k
    for i, (block, lines) in enumerate(old):
        if i not in kept and size[i] and block["type"] not in EDITABLE:
            raise QueryError(f"That would remove \"{lines[0].strip()[:60]}\" from the page. Do that in Notion.")

    # what's new, in runs between the blocks that stay
    runs, start, last = [], 0, -1
    for i in sorted(kept):
        runs.append((last, i, after[start:kept[i]]))
        start, last = kept[i] + size[i], i
    runs.append((last, len(old), after[start:]))
    added = changed = removed = 0
    try:
        for left, right, lines in runs:
            gone = [old[i][0] for i in range(left + 1, right) if size[i] and i not in kept]
            blanks = [old[i][0] for i in range(left + 1, right) if not size[i] and old[i][0]["type"] == "paragraph"] if gone else []
            # a line of its own stays one, also without an empty line in between
            new = bodies.markdown_to_blocks("\n".join(x if re.match(r"^\s*([-*+>#]|\d+[.)])", x) else f"\n{x}\n" for x in lines))
            if gone and len(gone) == len(new) and all(map(_updatable, gone, new)):
                for block, fresh in zip(gone, new):
                    kind = block["type"]
                    values = {"rich_text": fresh[kind]["rich_text"]}
                    if kind == "to_do":
                        values["checked"] = fresh[kind].get("checked", False)
                    ws.api.update_block(block["id"], {kind: values})
                    changed += 1
                continue
            if new:                                             # first the new, then the old: a failure never loses text
                ws.api.insert_blocks(pid, new, old[left][0]["id"] if left >= 0 else "")
                added += len(new)
            for block in [*gone, *blanks]:
                ws.api.delete_block(block["id"])
                removed += 1
    finally:
        tools.forget_text(pid)
    parts = [f"{n} {word}" for n, word in ((changed, "changed"), (added, "added"), (removed, "moved to the trash")) if n]
    return f"Saved the page of {title}: {', '.join(parts) if parts else 'nothing to change'}."
