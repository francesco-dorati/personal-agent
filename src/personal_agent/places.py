"""Removing a city, a country or an opportunity: the user's own action in an app."""
from __future__ import annotations

from . import proposals
from .query import QueryError, resolve_database
from .workspace import Workspace

DATABASES = ("Cities", "Countries")


def remove_place(ws: Workspace, place: str, database: str = "Cities", source: str = "me") -> str:
    """Move a city or a country to Notion's trash, where the user can restore it for 30 days.
    Only the user's own action (source "me"). What was linked to it stays, without the link."""
    if source != "me":
        raise QueryError("Only the user can remove a place: ask them to do it in the app or in Notion.")
    if database not in DATABASES:
        raise QueryError(f"remove_place only removes from {' and '.join(DATABASES)}, not {database}.")
    return _trash(ws, place, database)


def remove_opportunity(ws: Workspace, item: str, source: str = "me") -> str:
    """Move an opportunity to Notion's trash. Only the user's own action (source "me").
    Its tasks, people and organization stay, without the link."""
    if source != "me":
        raise QueryError("Only the user can delete an opportunity: ask them to do it in the app or in Notion.")
    return _trash(ws, item, "Opportunities")


def remove_paper(ws: Workspace, item: str, source: str = "me") -> str:
    """Move a paper of a supervisor to Notion's trash, with its scores. Only the user's own action (source "me")."""
    if source != "me":
        raise QueryError("Only the user can delete a paper: ask them to do it in the app or in Notion.")
    return _trash(ws, item, "Papers")


def _trash(ws: Workspace, item: str, database: str) -> str:
    db = resolve_database(ws.registry(), database)
    pid, title = proposals._resolve_item(ws, db, str(item))
    ws.api.trash_page(pid)
    ws.names.forget(db, pid)                # its name can be used again at once
    return f"Moved to Notion's trash: {title} ({database}). It can be restored from the trash in Notion for 30 days."
