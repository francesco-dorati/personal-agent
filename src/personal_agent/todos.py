"""Ticking a to-do box inside a page: the user's own action in an app."""
from __future__ import annotations

import re

from . import proposals, tools
from .blocks import MAX_DEPTH
from .notion_api import plain_text
from .query import QueryError, resolve_database
from .workspace import Workspace


def _same(text: str) -> str:
    """How two texts are compared: spaces and brackets (around a link) don't count."""
    return re.sub(r"\s+", " ", re.sub(r"[\[\]()]", "", text)).strip().lower()


def _boxes(ws: Workspace, block_id: str, depth: int = 0):
    for block in ws.api.block_children(block_id):
        if block["type"] == "to_do":
            yield block
        if block.get("has_children") and block["type"] not in ("child_page", "child_database") and depth < MAX_DEPTH:
            yield from _boxes(ws, block["id"], depth + 1)


def tick_todo(ws: Workspace, item: str, database: str, text: str, done: bool = True, source: str = "me") -> str:
    """Tick (or un-tick) the to-do of an item's page that says exactly `text`. Only the box changes."""
    proposals._no_worker("tick_todo")
    if source != "me":
        raise QueryError("Only the user ticks their own boxes: ask them to do it in the app or in Notion.")
    db = resolve_database(ws.registry(), database)
    if proposals.approval_level(db) == "context":
        raise QueryError("Context changes need a proposal.")
    pid, title = proposals._resolve_item(ws, db, str(item))
    found = [b for b in _boxes(ws, pid) if _same(plain_text(b["to_do"].get("rich_text"))) == _same(text)]
    if not found:
        raise QueryError(f"No to-do says \"{text}\" in {title}: its page changed. Refresh and try again.")
    # the same text twice: the first that isn't already so
    box = next((b for b in found if bool(b["to_do"].get("checked")) != done), None)
    if box is not None:
        ws.api.update_block(box["id"], {"to_do": {"checked": done}})
        tools.forget_text(pid)
    return f"{'Ticked' if done else 'Un-ticked'} in {title}: {plain_text(found[0]['to_do'].get('rich_text'))}"
