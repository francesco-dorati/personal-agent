"""MCP server: exposes the tools in `tools.py` to any MCP client.

Run with `agent-mcp` (stdio transport, for Claude Desktop / Code) or
`agent-mcp --transport http` (one long-lived server several clients connect to;
needs PERSONAL_AGENT_TOKEN, see docs/reference.md, "Running it over HTTP").
"""
from __future__ import annotations

import argparse
import functools
import hmac
import inspect
import json
import logging
import os
import threading
import time
import traceback
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import Field

from . import books, calllog, domain, films, habits, letterboxd, page_edit, page_shape, places, proposals, review as review_mod, screen, sleep, todos, tools, workouts
from .config import load_settings
from .guide import guide_text
from .once import once
from .notion_api import NotionError
from .query import QueryError
from .workspace import Workspace

mcp = MCPServer(
    "personal-agent",
    instructions=(
        "Read the user's personal Notion workspace: their life, work, meetings, "
        "commitments (tasks), people, goals and areas. Prefer these tools over a "
        "generic Notion connector for reading. If you have not been given the "
        "workspace guide, call `guide` first; then start with `overview`. Use `search` "
        "when you only know a name, `find` to list or filter one database. "
        "To change anything, use `propose` or a shortcut: it only writes a PENDING row in the "
        "Assistant Queue. Show the user the preview and wait for their OK; then `approve` and "
        "`apply`. Exception: habit logs and check-ins the user reported (`log_habit`, "
        "`log_checkin`) are written at once. `review` gives the weekly review. "
        "Nothing is ever deleted, except a habit log the user un-ticks or something they delete in an app "
        "(`unlog_habit`, `remove_place`, `remove_opportunity`, `remove_paper`, `remove_item`), an item whose DELETE they approved, and text they take out of a page there (`write_page`): all moved to Notion's "
        "trash; never on your own initiative."
    ),
)
READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
WRITES = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)
REMOVES = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False)
log = logging.getLogger("personal-agent")


def _safe(fn):
    """Report failures as error results (is_error=True) the model can read.

    Expected problems (bad arguments, Notion refusing a request) pass their
    message through. Anything else is logged with its traceback and reported
    with its type and message, so the model can still tell the user what broke.
    """
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ToolError:
            raise
        except (QueryError, NotionError) as err:
            raise ToolError(str(err)) from err
        except Exception as err:   # noqa: BLE001 - report everything to the client
            log.error("%s failed:\n%s", fn.__name__, traceback.format_exc())
            raise ToolError(f"Error in {fn.__name__}: {type(err).__name__}: {err}") from err
    return wrapper


_ws: Workspace | None = None


def _workspace() -> Workspace:
    global _ws
    if _ws is None:
        _ws = Workspace()
    return _ws


def _requests() -> int:
    """Notion requests made so far (0 before the first call)."""
    return _ws.api.request_count if _ws is not None and "api" in _ws.__dict__ else 0


def _logged(fn):
    """Write each call to the local call log (see calllog.py)."""
    signature = inspect.signature(fn)

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        started, before = time.monotonic(), _requests()
        arguments = dict(signature.bind_partial(*args, **kwargs).arguments)
        try:
            result = fn(*args, **kwargs)
        except Exception as err:   # noqa: BLE001 - recorded, then re-raised for _safe
            calllog.record(fn.__name__, arguments, started, 0, _requests() - before,
                           error=f"{type(err).__name__}: {err}")
            raise
        calllog.record(fn.__name__, arguments, started, len(result), _requests() - before)
        return result
    return wrapper


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def overview(
    refresh: Annotated[bool, Field(description="Rebuild the map from Notion (about 30 s). "
                                               "Only after the structure changed.")] = False,
) -> str:
    """Map of the user's personal Notion workspace: every section, page and
    database (meetings/interactions, commitments/tasks, people, organizations,
    goals, areas, priorities…), what each is for and how many items it holds.
    Call this at the start of a session, before answering anything about the
    user."""
    return tools.overview(_workspace(), refresh=refresh)


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def find(
    database: Annotated[str, Field(description='Database name exactly as shown by overview, e.g. "Interactions".')],
    where: Annotated[dict[str, str] | None, Field(description=(
        'Filters as {property: value}. A value may start with an operator: "!=DONE", "~word" (contains), '
        '">=2026-10-01", "<=+7d", ">5", "empty", "not empty"; plain text equals (text: contains). '
        "Dates: YYYY-MM-DD, today, yesterday, tomorrow, +Nd, -Nd. Links: a name or ID, "
        'e.g. {"People": "John Doe"}.'))] = None,
    search: Annotated[str | None, Field(description="Text the title contains.")] = None,
    sort: Annotated[str | None, Field(description='Property name, "-" prefix for descending, e.g. "-Due". '
                                                  "Default: recently edited.")] = None,
    limit: Annotated[int, Field(description="Maximum rows to return; the server caps it.")] = 20,
) -> str:
    """List items of one database in the user's Notion workspace, filtered by
    property values. Use the names shown by `overview`: "Interactions" for
    meetings/calls/emails, "Commitments" for tasks and deadlines, "People".
    Links to other items are shown as names; each row has an ID (e.g. INT-14)
    to pass to `get` for its full content.

    Example: find("Interactions", {"Date": "yesterday"})."""
    return tools.find(_workspace(), database, where, search, sort, limit)


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def search(
    text: Annotated[str, Field(description="Part of a title or an ID, e.g. a person, company or project name. "
                                           "Misspellings are tolerated.")],
    databases: Annotated[list[str] | None, Field(description="Only these databases (names as shown by overview). "
                                                              "Default: all databases and pages.")] = None,
    limit: Annotated[int, Field(description="Maximum matches to return (default 15, at most 50).")] = 15,
) -> str:
    """Find items of the user's Notion workspace by name when you do not know
    which database they live in: people, organizations, meetings, commitments,
    goals, pages. Returns ID, title and database for each match, best first.
    Searches titles and IDs only, not the text inside notes. Open a match with
    `get`."""
    return tools.search(_workspace(), text, databases, limit)


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def get(
    item: Annotated[str | list[str], Field(description=(
        "An ID like INT-14 or PER-2 (best), a page ID or link, or a title. "
        "Pass a list (at most 10) to open several at once."))],
    database: Annotated[str | None, Field(description="Narrow a title lookup to one database.")] = None,
    offset: Annotated[int, Field(description="Character offset into the page content, to read the rest of a "
                                             "long page. The truncation notice gives the value to use.")] = 0,
) -> str:
    """Open one item of the user's Notion workspace with everything in it:
    all properties, linked items (with their IDs) and the page content, e.g.
    meeting notes. Also opens text pages such as "Profile" or "Professional
    Direction". Long pages are cut after about 8000 characters, with a notice
    saying how to continue. If a title is ambiguous you get the candidates:
    ask the user which one."""
    return tools.get(_workspace(), item, database, offset)


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def data(
    database: Annotated[str | None, Field(description='Rows of this database, e.g. "Priorities".')] = None,
    item: Annotated[str | None, Field(description='Or one item or text page, e.g. "PRI-24" or "Profile".')] = None,
    where: Annotated[dict[str, str] | None, Field(description="Same filters as find.")] = None,
    search: Annotated[str | None, Field(description="Text the title contains.")] = None,
    sort: Annotated[str | None, Field(description='Property name, "-" prefix for descending.')] = None,
    limit: Annotated[int, Field(description="Maximum rows (at most 200).")] = 50,
) -> str:
    """For apps, not for conversation: the same reads as `find` (database=...)
    and `get` (item=...), returned as JSON. Prefer `find` and `get` when
    talking with the user; their text is easier to read."""
    return tools.data(_workspace(), database, item, where, search, sort, limit)


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def snapshot(
    databases: Annotated[list[str], Field(description="Database names, e.g. [\"Books\", \"Movies\"].")],
    known: Annotated[dict[str, str] | None, Field(description="{database: hash} the app has: unchanged ones come back without rows.")] = None,
    max_age: Annotated[float, Field(description="How many seconds behind Notion the answer may be; 0 looks now.")] = 60,
) -> str:
    """For apps, not for conversation: all the rows of several databases in one answer (JSON),
    only those that changed since the app's last copy. Prefer `find` when talking with the user."""
    return tools.snapshot(_workspace(), databases, known, max_age)


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def person(
    name: Annotated[str, Field(description="Name as heard or written; misspellings are fine.")],
) -> str:
    """Look up a person in the user's People database by name, tolerating
    misspellings (e.g. from meeting transcripts), and return their details,
    organization, recent interactions and links. Use the spelling it returns.
    If the name is unclear you get the closest people: ask the user."""
    return tools.person(_workspace(), name)


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def agenda(
    start: Annotated[str, Field(description="First day: YYYY-MM-DD, today, yesterday, tomorrow, +Nd or -Nd.")] = "today",
    end: Annotated[str, Field(description="Last day, same formats.")] = "+7d",
) -> str:
    """What is dated in a period across the user's whole Notion workspace:
    commitments due, meetings and interactions, goal target dates, decisions
    to make, deadlines, grouped by day, plus overdue items that are not done.
    For "what did I do yesterday" use start="yesterday", end="yesterday"."""
    return tools.agenda(_workspace(), start, end)


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def propose(
    changes: Annotated[list[dict[str, Any]], Field(description=(
        "The changes, each {operation, database, item?, properties?, allow_duplicate?}. operation: CREATE, UPDATE or "
        "SET-INACTIVE; or DELETE (to Notion's trash, takes only item; the guide says for which databases). database: name as shown by overview. item: for all but CREATE, an "
        "ID like HAB-1, a page ID or a title. properties: {property: value}; select values must be existing options; "
        "relations take names or IDs; dates take YYYY-MM-DD, 'YYYY-MM-DD HH:MM' (user's time zone), now, today, "
        "yesterday. In a batch, refer to the Nth new item as '$N', e.g. {\"Habit\": \"$1\"}. A log row's Name is "
        "taken from the habit it links if omitted. body?: Markdown for the page content (CREATE: the new page's body; "
        "UPDATE: added at the end of the page, alone or with properties; to replace what the page says instead of adding to it, make "
        "'Replaces the page.' the first line, followed by an empty one): headings, lists, - [ ] to-dos, quotes, "
        "code, **bold**, [links](url)."))],
    reason: Annotated[str, Field(description="Why, with the evidence: quote the user's words or the email.")],
    summary: Annotated[str, Field(description=(
        "What you changed, in your own words and fewer than 20 of them, for the user who reviews it. Not their request: "
        "the result, and where it comes from. E.g. 'Rewrote 3 MPhil pages with this year's dates from the official sites', "
        "'Added 4 PhDs that weren't in your list'. If one batch does different things, make one proposal for each."))],
    source: Annotated[str, Field(description='"me" if the user dictated it, "assistant" if you inferred it, '
                                             '"import" if it came from an email or document.')] = "assistant",
    dry_run: Annotated[bool, Field(description="Validate and show the preview without creating queue rows.")] = False,
) -> str:
    """Propose changes to the user's Notion workspace. This writes only PENDING
    rows in the Assistant Queue; nothing else changes until the user approves and
    the change is applied. Everything is validated first (properties, options,
    relations, duplicates, one check-in per day) and a bad change rejects the whole
    proposal. Show the user the returned preview and ask. Never delete: use
    SET-INACTIVE, or propose a DELETE when it should not be there at all. The page of an opportunity has one shape (the guide shows it):
    a text that doesn't follow it is refused. Its Deadline is the FINAL day to
    apply, never the next round: rounds go in the page, under Dates.

    The user can edit the proposal before approving it: every value, an extra
    'Property: value' line, and the body, directly in the queue row's page in
    Notion. approve, apply and queue always use their edited version (marked
    ✎): show it as it is, never write the original values back, and never
    "correct" an edit. To change a pending proposal yourself, reject it and
    propose again.

    Example: propose([{"operation": "CREATE", "database": "Habits Log",
    "properties": {"Habit": "Learn Mandarin", "Date": "now", "Value": 1}}],
    reason="User: 'did my Mandarin lesson'", summary="Logs today's Mandarin lesson")."""
    ws = _workspace()
    page_shape.check(ws, changes, source)
    return proposals.propose(ws, changes, reason, source, dry_run=dry_run, summary=summary)


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def queue(
    status: Annotated[str, Field(description="PENDING (default), APPROVED, APPLIED, FAILED, REJECTED, EXPIRED or ALL.")] = "PENDING",
    batch: Annotated[str | None, Field(description="Only this batch (B-…).")] = None,
    limit: Annotated[int, Field(description="Maximum rows (at most 100).")] = 30,
) -> str:
    """List the Assistant Queue: what was proposed, its preview, and for finished
    rows what happened. Numbers like #12 are the IDs for approve, reject, apply.
    Open rows show the user's edited version (marked ✎) when they changed
    something in the row: that is what will be written."""
    return proposals.queue(_workspace(), status, batch, limit)


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def approve(
    ids: Annotated[list[str | int] | None, Field(description="Queue numbers, e.g. [12, 13].")] = None,
    batch: Annotated[str | None, Field(description="A whole batch (B-…).")] = None,
    approved_by: Annotated[str, Field(description="The user's own words agreeing to these changes. Required; stored on the row.")] = "",
    confirmed: Annotated[bool, Field(description="Only after the user explicitly confirmed closing a goal or question, "
                                                 "or changing a target date.")] = False,
    request_id: Annotated[str | None, Field(description="For apps: the same value on a retry, so it's done once.")] = None,
) -> str:
    """Mark PENDING rows APPROVED. Call this only after the user has said yes to
    exactly what the preview showed; never to move work along on your own. Context
    changes are approved one at a time. If the user edited the row, the reply
    shows the final values: tell them what will be written. An edit that cannot
    be applied (unknown option, bad date) blocks approval and says why.
    Disabled for background workers."""
    return once(request_id, lambda: proposals.approve(_workspace(), ids, batch, approved_by, confirmed))


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def reject(
    ids: Annotated[list[str | int] | None, Field(description="Queue numbers.")] = None,
    batch: Annotated[str | None, Field(description="A whole batch (B-…).")] = None,
    reason: Annotated[str, Field(description="Why it was declined.")] = "",
) -> str:
    """Mark PENDING or APPROVED rows REJECTED. Nothing is applied."""
    return proposals.reject(_workspace(), ids, batch, reason)


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def apply(
    ids: Annotated[list[str | int] | None, Field(description="Queue numbers to apply. Omit to apply every APPROVED row.")] = None,
    batch: Annotated[str | None, Field(description="A whole batch (B-…).")] = None,
    dry_run: Annotated[bool, Field(description="Check what would happen without changing anything.")] = False,
    request_id: Annotated[str | None, Field(description="For apps: the same value on a retry, so it's done once.")] = None,
) -> str:
    """Perform APPROVED queue rows: create or update the real items, link them,
    and record the outcome on each row. Rows that are not APPROVED are never
    touched. An update fails (and says so) if the value changed since it was
    proposed. Context changes are applied one at a time. Disabled for background workers."""
    return once(request_id, lambda: proposals.apply(_workspace(), ids, batch, dry_run))


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def revert(
    id: Annotated[str | int, Field(description="Queue number of an APPLIED row.")],
) -> str:
    """Propose the inverse of an applied change as a new PENDING row: an update
    restores the old values, a creation becomes inactive. Needs approval like
    anything else."""
    return proposals.revert(_workspace(), id)


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def refresh() -> str:
    """Start reloading the workspace map and all names from Notion (runs in the background, 1-2 minutes). Normally
    unnecessary: the server refreshes itself in the background. Call it after the
    user changed the structure of a database and the change is not showing up."""
    return tools.refresh(_workspace())


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def log_habit(
    habit: Annotated[str | list[str], Field(description="Habit name, ID like HAB-1, or a list of them.")],
    date: Annotated[str, Field(description="YYYY-MM-DD, 'YYYY-MM-DD HH:MM', now, today or yesterday.")] = "now",
    value: Annotated[float | None, Field(description="Amount (pages, minutes, drinks). Default 1.")] = None,
    notes: Annotated[str | None, Field(description="Optional note stored on the log.")] = None,
    reason: Annotated[str, Field(description="The user's words. Defaults to a generic line.")] = "",
    source: Annotated[str, Field(description='"me" if dictated, "assistant" if inferred, "import" if from a document.')] = "me",
    dry_run: Annotated[bool, Field(description="Show the preview without writing anything.")] = False,
    request_id: Annotated[str | None, Field(description="For apps: the same value on a retry, so it's written once.")] = None,
) -> str:
    """Log that the user did a habit: one Habits Log row per habit. When the user
    said it (source "me") it is written at once, no approval needed; if you
    inferred it (source "assistant") it is proposed for approval. Warns if the
    habit is paused/archived or already logged that day.

    Example: log_habit("Learn Mandarin", notes="lesson 12")."""
    return once(request_id, lambda: habits.log_habit(_workspace(), habit, date, value, notes, reason, source, dry_run))


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def book_lookup(
    isbn: Annotated[str | None, Field(description="An ISBN-10 or ISBN-13 (the barcode on the back is the ISBN-13).")] = None,
    title: Annotated[str | None, Field(description="Or a title, to find editions and their ISBNs.")] = None,
    author: Annotated[str | None, Field(description="With `title`: the author (\"A. Camus\" is fine).")] = None,
    language: Annotated[str | None, Field(description="With `title`: the edition's language, e.g. ITALIAN.")] = None,
) -> str:
    """Book details from Open Library, SBN (the Italian libraries) and Google Books: by `isbn`, one edition's title,
    authors, year, pages, subjects, cover and language; by `title`, the matching editions with
    their ISBNs, to pick the one the user owns. JSON. Read-only: to save, use propose_book."""
    if isbn:
        return json.dumps(books.lookup(isbn), ensure_ascii=False)
    if title:
        return json.dumps(books.search(title, author or "", language or ""), ensure_ascii=False)
    raise QueryError("Give an `isbn` or a `title`.")


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def save(
    changes: Annotated[list[dict[str, Any]], Field(description="As in `propose`.")],
    reason: Annotated[str, Field(description="What the user did in the app.")],
    request_id: Annotated[str | None, Field(description="For apps: the same value on a retry, so it's written once.")] = None,
) -> str:
    """ONLY for an app's own Save button, never from a conversation: there, use `propose` and wait
    for the user's OK. Writes at once a change the user made with their own hands in an app, with
    the same checks as a proposal and its history in the queue. Refuses Context changes and those
    that need an explicit confirmation."""
    return once(request_id, lambda: proposals.save(_workspace(), changes, reason))


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def save_book(
    isbn: Annotated[str | None, Field(description="As in `propose_book`.")] = None,
    book: Annotated[str | None, Field(description="As in `propose_book`.")] = None,
    page: Annotated[int | None, Field(description="The page the user reached.")] = None,
    status: Annotated[str | None, Field(description="Want to read, Reading, Finished or Abandoned.")] = None,
    verdict: Annotated[str | None, Field(description="One of the Verdict options.")] = None,
    date: Annotated[str | None, Field(description="YYYY-MM-DD for Started/Finished; default today.")] = None,
    reason: Annotated[str | None, Field(description="What the user did in the app.")] = None,
    request_id: Annotated[str | None, Field(description="For apps: the same value on a retry, so it's written once.")] = None,
) -> str:
    """ONLY for an app's own Save button, never from a conversation: there, use `propose_book`.
    The same change, written at once."""
    return once(request_id, lambda: books.propose_book(_workspace(), isbn or "", book or "", page, status or "",
                                                       verdict or "", date or "", False, reason or "", save=True))


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def change(
    id: Annotated[int, Field(description="The queue number, like 12.")],
) -> str:
    """For apps, not for conversation: one waiting change as the whole page it's about, before
    and after (JSON), with the user's edits. Prefer `queue` when talking with the user."""
    return proposals.change(_workspace(), id)


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def propose_book(
    isbn: Annotated[str | None, Field(description="Add the book with this ISBN, or give an existing book its ISBN "
                                                  "and the details it lacks.")] = None,
    book: Annotated[str | None, Field(description="The book to change (its name or page ID).")] = None,
    page: Annotated[int | None, Field(description="The page the user reached: sets Current Page; the first sets "
                                                  "Started and Reading, the last Finished.")] = None,
    status: Annotated[str | None, Field(description="Want to read, Reading, Finished or Abandoned.")] = None,
    verdict: Annotated[str | None, Field(description="One of the Verdict options (e.g. ESSENTIAL, GOOD, MEDIUM).")] = None,
    date: Annotated[str | None, Field(description="YYYY-MM-DD for Started/Finished; default today.")] = None,
    reason: Annotated[str | None, Field(description="Why, in the user's words.")] = None,
    dry_run: Annotated[bool, Field(description="Show what would be proposed without creating queue rows.")] = False,
) -> str:
    """PROPOSE a book or changes to one in Books: by ISBN the catalogue's cover, year, pages,
    subjects, author and language (only where empty), plus progress, status or verdict. A
    PENDING row in the Assistant Queue: show the preview and wait for the user's OK."""
    return books.propose_book(_workspace(), isbn or "", book or "", page, status or "", verdict or "",
                              date or "", dry_run, reason or "")


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def fill_books(
    dry_run: Annotated[bool, Field(description="Show what would be proposed without creating queue rows.")] = False,
) -> str:
    """PROPOSE, in one batch, the details (cover, year, pages, subjects, author, language) that
    books with an ISBN lack, from Open Library / Google Books. Lists the books without an ISBN."""
    return books.fill_books(_workspace(), dry_run)


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def book_suggestions(
    limit: Annotated[int, Field(description="Books per row (at most 30).")] = 12,
) -> str:
    """What to read next, as JSON `rows`: Up next on your shelf (Want to read), More by authors
    you love (the user's ESSENTIAL/GOOD verdicts), Well-loved in your subjects. Each book has
    `why`. From Open Library; cached a week. Read-only."""
    return json.dumps(books.suggestions(_workspace(), max(1, min(limit, 30))), ensure_ascii=False)


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def sync_letterboxd(
    user: Annotated[str | None, Field(description="Letterboxd username (or profile address); default LETTERBOXD_USER.")] = None,
    dry_run: Annotated[bool, Field(description="Show what would be proposed without creating queue rows.")] = False,
) -> str:
    """Bring the user's public Letterboxd diary (its RSS feed) into Movies: films missing there
    (Name, Rating, Last Watched, the review as Comment), what differs for the others (rating, a
    later watch), and a habit log for a first watch. The user made this automatic: changes from
    their own diary are written at once, with their history in the Assistant Queue (`revert` undoes
    an update). Uncertain ones (a similar title, another year) are PROPOSED and wait for approval,
    as is everything from another user's diary. The first line says "Synced N, M to review".
    An entry handled once is not repeated; a changed rating is a new entry. Diary only, not lists."""
    return letterboxd.sync(_workspace(), user, dry_run)


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def import_letterboxd(
    diary_csv: Annotated[str, Field(description="The text of diary.csv from Letterboxd's data export.")],
    reviews_csv: Annotated[str | None, Field(description="The text of reviews.csv from the same export (optional).")] = None,
    watchlist_csv: Annotated[str | None, Field(description="The text of watchlist.csv (optional): kept on the "
                                                           "server for movie_watchlist, not written to Notion.")] = None,
    dry_run: Annotated[bool, Field(description="Show what would be proposed (runs while you wait).")] = False,
) -> str:
    """For apps: the user's whole Letterboxd diary from its data export (Settings → Data →
    Export), when the RSS feed holds only recent entries. Proposes the same Movies changes and
    habit logs as sync_letterboxd, in batches, in the background (a few minutes for a long
    diary): the user reviews them in the Assistant Queue. Entries proposed before are skipped."""
    kept = ""
    if watchlist_csv and not dry_run:
        kept = f" Watchlist: {films.save_watchlist(_workspace(), watchlist_csv)} films kept."
    entries = letterboxd.parse_export(diary_csv, reviews_csv)
    if not entries:
        return "That diary.csv has no entries." + kept
    if dry_run:
        return letterboxd.sync(_workspace(), entries=entries, dry_run=True)
    ws = _workspace()
    threading.Thread(target=letterboxd.import_in_background, args=(ws, entries), name="import-letterboxd",
                     daemon=True).start()
    return (f"Importing {len(entries)} diary entries in the background: the changes appear in the Assistant "
            "Queue (To review) over the next few minutes. letterboxd_status() says how it's going." + kept)


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def movie_watchlist(
    limit: Annotated[int, Field(description="Most films to return (at most 500).")] = 200,
) -> str:
    """The user's Letterboxd watchlist without the films they've seen, latest added first, as JSON
    data, not advice. When they ask what to watch, YOU choose: read their Movies ratings and
    comments (find "Movies"), weigh what they asked for tonight, and draw on your own knowledge
    of cinema, from this list or beyond it (say which). Give a few films with an honest reason
    each; never offer one they have already seen as new, and don't invent films. Read-only."""
    return json.dumps(films.watchlist(_workspace(), max(1, min(limit, 500))), ensure_ascii=False)


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def letterboxd_status() -> str:
    """For apps: how the last whole-diary Letterboxd import went (JSON: state running, done or
    failed; message; proposed; error)."""
    return letterboxd.status(_workspace())


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def set_logged(
    days: Annotated[str, Field(description="YYYY-MM-DD, today, yesterday, a range first..last, or several with commas.")] = "today",
    logged: Annotated[bool, Field(description="False un-ticks the day.")] = True,
    source: Annotated[str, Field(description='"me", or "import" when it comes from an old tracker.')] = "me",
    request_id: Annotated[str | None, Field(description="For apps: the same value on a retry, so it's written once.")] = None,
) -> str:
    """Mark days as logged ("this day is logged": what isn't there wasn't done), or not. Only when the
    user says so. Logging a habit already ticks its day. Written at once. With many days it may stop
    before the end and say how many are left: make the same call again.

    Example: set_logged("2026-12-13..2026-12-16")."""
    return once(request_id, lambda: habits.set_logged(_workspace(), days, logged, source))


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def set_app_category(
    app: Annotated[str, Field(description="The app, as Screen time apps names it.")],
    category: Annotated[str, Field(description="One of: " + ", ".join(screen.CATEGORIES) + ".")],
    request_id: Annotated[str | None, Field(description="For apps: the same value on a retry, so it's written once.")] = None,
) -> str:
    """Say which category an app counts as in the user's screen time. Only when the user says so.
    Written at once; it holds for the days to come too.

    Example: set_app_category("Strava", "Social")."""
    return once(request_id, lambda: screen.set_category(_workspace(), app, category))


@mcp.tool(annotations=REMOVES)
@_safe
@_logged
def unlog_habit(
    habit: Annotated[str, Field(description="Habit name or ID like HAB-1.")],
    date: Annotated[str, Field(description="The day of the log: YYYY-MM-DD, today or yesterday.")] = "today",
    reason: Annotated[str, Field(description="The user's words.")] = "",
    source: Annotated[str, Field(description='Must be "me": only the user removes logs.')] = "me",
    request_id: Annotated[str | None, Field(description="For apps: the same value on a retry, so it's written once.")] = None,
) -> str:
    """For apps, when the user un-ticks a day: move that habit's log for the day to Notion's
    trash (restorable there for 30 days). Only on the user's own request (source "me"); never
    on your own initiative. If it was logged more than once that day, the latest log goes."""
    return once(request_id, lambda: habits.unlog_habit(_workspace(), habit, date, reason, source))


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def remove_place(
    place: Annotated[str, Field(description="City or country: its name, ID like CITY-3, or page ID.")],
    database: Annotated[str, Field(description='"Cities" or "Countries".')] = "Cities",
    source: Annotated[str, Field(description='Must be "me": only the user removes places.')] = "me",
    request_id: Annotated[str | None, Field(description="For apps: the same value on a retry, so it's written once.")] = None,
) -> str:
    """For apps, when the user removes a city or a country: move it to Notion's trash
    (restorable there for 30 days). Only on the user's own request (source "me"); never on
    your own initiative. Trips and other items linked to it stay."""
    return once(request_id, lambda: places.remove_place(_workspace(), place, database, source))


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def remove_opportunity(
    item: Annotated[str, Field(description="The opportunity: its name, ID like OPP-3, or page ID.")],
    source: Annotated[str, Field(description='Must be "me": only the user deletes opportunities.')] = "me",
    request_id: Annotated[str | None, Field(description="For apps: the same value on a retry, so it's done once.")] = None,
) -> str:
    """For apps, when the user deletes an opportunity: move it to Notion's trash (restorable
    there for 30 days). Only on the user's own request (source "me"); never on your own
    initiative: to close one, propose a Status. Tasks and people linked to it stay."""
    return once(request_id, lambda: places.remove_opportunity(_workspace(), item, source))


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def remove_paper(
    item: Annotated[str, Field(description="The paper: its name, ID like PAPER-3, or page ID.")],
    source: Annotated[str, Field(description='Must be "me": only the user deletes papers.')] = "me",
    request_id: Annotated[str | None, Field(description="For apps: the same value on a retry, so it's done once.")] = None,
) -> str:
    """For apps, when the user deletes a paper of a supervisor: move it to Notion's trash, with
    its scores (restorable there for 30 days). Only on the user's own request (source "me");
    never on your own initiative: propose a DELETE instead."""
    return once(request_id, lambda: places.remove_paper(_workspace(), item, source))


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def remove_item(
    item: Annotated[str, Field(description="The item: its page ID (best), its ID like SUP-3, or its name.")],
    database: Annotated[str, Field(description="Its database: " + ", ".join(places.REMOVABLE) + ".")],
    source: Annotated[str, Field(description='Must be "me": only the user deletes.')] = "me",
    request_id: Annotated[str | None, Field(description="For apps: the same value on a retry, so it's done once.")] = None,
) -> str:
    """For apps, when the user deletes an item (a supervisor, a person, a task…): move it to
    Notion's trash, restorable there for 30 days. Only on the user's own request (source
    "me"); never on your own initiative: propose a DELETE instead."""
    return once(request_id, lambda: places.remove_item(_workspace(), item, database, source))


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def write_page(
    item: Annotated[str, Field(description="The item: name, ID like OPP-3, or page ID.")],
    database: Annotated[str, Field(description='Its database, e.g. "Opportunities".')],
    content: Annotated[str, Field(description="The whole text its page should have, as Markdown.")],
    was: Annotated[str, Field(description="The text the user started from, as `data` gave it.")],
    source: Annotated[str, Field(description='Must be "me": only the user\'s own edits.')] = "me",
    request_id: Annotated[str | None, Field(description="For apps: the same value on a retry, so it's done once.")] = None,
) -> str:
    """For apps, when the user edits the text of an item's page. Only the lines that differ are
    written; what's taken away goes to Notion's trash. Refused if the page changed in the meantime.
    Only on the user's own request (source "me"); never on your own initiative: to suggest a text,
    use `propose` with a `body`."""
    return once(request_id, lambda: page_edit.write_page(_workspace(), item, database, content, was, source))


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def tick_todo(
    item: Annotated[str, Field(description="The item whose page holds the to-do: name, ID like OPP-3, or page ID.")],
    database: Annotated[str, Field(description='Its database, e.g. "Opportunities".')],
    text: Annotated[str, Field(description="What the to-do says, exactly.")],
    done: Annotated[bool, Field(description="True ticks it, false un-ticks it.")] = True,
    source: Annotated[str, Field(description='Must be "me": only the user ticks their boxes.')] = "me",
    request_id: Annotated[str | None, Field(description="For apps: the same value on a retry, so it's done once.")] = None,
) -> str:
    """For apps, when the user ticks a to-do inside an item's page (a requirement, a document).
    Only that box changes. Only on the user's own request (source "me"); never on your own
    initiative."""
    return once(request_id, lambda: todos.tick_todo(_workspace(), item, database, text, done, source))


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def log_checkin(
    date: Annotated[str, Field(description="Day of the check-in: YYYY-MM-DD, today or yesterday.")] = "today",
    sleep_hours: Annotated[float | str | None, Field(description="Hours slept, 0-24 (7.5 or '7:30').")] = None,
    wakeup_time: Annotated[float | str | None, Field(description="Wake-up time as 'HH:MM' or decimal hours (7.75).")] = None,
    morning_energy: Annotated[float | None, Field(description="0-100.")] = None,
    evening_energy: Annotated[float | None, Field(description="0-100.")] = None,
    satisfaction: Annotated[float | None, Field(description="How life outside work went, 0-100.")] = None,
    work_satisfaction: Annotated[float | None, Field(description="How work went, 0-100. Nothing on a day off.")] = None,
    log_complete: Annotated[bool | None, Field(description="Whether the day is logged. Leave it out: logging a habit ticks it; for a whole day use set_logged.")] = None,
    note: Annotated[str | None, Field(description="Free text for the day.")] = None,
    city: Annotated[str | None, Field(description="Where the user was: a city in Cities. Only when it changes; trips in Experiences count by themselves. Said for today, the days after keep it; for a past day it is that day only. \"\" removes it.")] = None,
    city_until: Annotated[str | None, Field(description="With city: the last day there (YYYY-MM-DD), for a stretch of past days.")] = None,
    still_there: Annotated[bool | None, Field(description="With city: true if the days after keep it until the next change, false for this day only. Default: true for today, false for a past day.")] = None,
    reason: Annotated[str, Field(description="The user's words.")] = "",
    source: Annotated[str, Field(description='"me", "assistant" or "import".')] = "me",
    dry_run: Annotated[bool, Field(description="Show the preview without writing anything.")] = False,
    request_id: Annotated[str | None, Field(description="For apps: the same value on a retry, so it's written once.")] = None,
) -> str:
    """Record the day's Daily Check-In. Creates the day's row, or updates it if it
    exists (only the fields given). Written at once when the user said it
    (source "me"); proposed for approval otherwise.

    Example: log_checkin(sleep_hours=7.5, satisfaction=80, work_satisfaction=40)."""
    return once(request_id, lambda: habits.log_checkin(_workspace(), date, sleep_hours, wakeup_time, morning_energy, evening_energy,
                              satisfaction, log_complete, note, reason, source, dry_run, city, city_until, still_there,
                              work_satisfaction))


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def habits_status(
    date: Annotated[str, Field(description="Reference day; default today.")] = "today",
    include_inactive: Annotated[bool, Field(description="Also list paused/archived habits.")] = False,
) -> str:
    """How the user is doing on each active habit: progress against target for the
    day/week, streaks, limits for negative habits, what is unlogged, and whether
    today's check-in exists."""
    return habits.habits_status(_workspace(), date, include_inactive)


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def log_interaction(
    name: Annotated[str, Field(description="What happened and with whom, e.g. 'Call with Anna about the draft'.")],
    date: Annotated[str, Field(description="YYYY-MM-DD, 'YYYY-MM-DD HH:MM', now, today, yesterday.")] = "now",
    type: Annotated[str | None, Field(description="EVENT, INTERVIEW, MEETING, CALL, MESSAGE or E-MAIL.")] = None,
    category: Annotated[str | None, Field(description="e.g. INFORMATIVE, PROPOSAL, COLLABORATION, PERIODICAL-CHECK-IN.")] = None,
    direction: Annotated[str | None, Field(description="INGOING, OUTGOING or BOTH.")] = None,
    description: Annotated[str | None, Field(description="What was said or decided.")] = None,
    people: Annotated[list[str] | str | None, Field(description='Existing people (names or IDs).')] = None,
    organizations: Annotated[list[str] | str | None, Field(description='Existing organizations.')] = None,
    opportunities: Annotated[list[str] | str | None, Field(description='Existing opportunities.')] = None,
    areas: Annotated[list[str] | str | None, Field(description='Existing areas.')] = None,
    goals: Annotated[list[str] | str | None, Field(description='Existing goals.')] = None,
    commitments: Annotated[list[dict[str, Any]] | None, Field(description=(
        "Commitments this interaction created, each {name (verb first), due?, importance?, kind?, people?, goals?, "
        "areas?, opportunities?, period?, status?}. They are linked to the interaction; people default to the "
        "interaction's."))] = None,
    reason: Annotated[str, Field(description="The user's words / the evidence.")] = "",
    source: Annotated[str, Field(description='"me" if dictated, "assistant" if inferred, "import" if from a document.')] = "me",
    dry_run: Annotated[bool, Field(description="Show the preview without creating queue rows.")] = False,
    body: Annotated[str | None, Field(description="Markdown for the interaction's page: meeting notes, what was said.")] = None,
) -> str:
    """Dump-and-file: propose an interaction (something that already happened)
    plus the commitments it created, all linked, in one batch. Find the people,
    organizations and opportunities first; unknown names reject the proposal.

    Example: log_interaction("Call with Anna", type="CALL", people=["Anna"],
    commitments=[{"name": "Send the draft", "due": "2026-10-30"}])."""
    return domain.log_interaction(_workspace(), name, date, type, category, direction, description, people,
                                  organizations, opportunities, areas, goals, commitments, reason, source, dry_run,
                                  body=body)


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def add_commitment(
    name: Annotated[str, Field(description="Starts with a verb: 'Send the draft'.")],
    due: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
    importance: Annotated[str | None, Field(description="LOW, NORMAL or HIGH.")] = None,
    kind: Annotated[str | None, Field(description="FOLLOW-UP, DEADLINE or TASK.")] = None,
    people: Annotated[list[str] | str | None, Field(description='Existing people.')] = None,
    goals: Annotated[list[str] | str | None, Field(description='Existing goals.')] = None,
    areas: Annotated[list[str] | str | None, Field(description='Existing areas.')] = None,
    opportunities: Annotated[list[str] | str | None, Field(description='Existing opportunities.')] = None,
    origin: Annotated[str | None, Field(description="Interaction it came from: ID like INT-16 or title.")] = None,
    period: Annotated[str | None, Field(description="Free text for recurring ones.")] = None,
    reason: Annotated[str, Field(description="The user's words / the evidence.")] = "",
    source: Annotated[str, Field(description='"me" if dictated, "assistant" if inferred, "import" if from a document.')] = "me",
    dry_run: Annotated[bool, Field(description="Show the preview without creating queue rows.")] = False,
) -> str:
    """Propose one commitment (status OPEN). Needs approval like any change."""
    return domain.add_commitment(_workspace(), name, due, importance, kind, people, goals, areas, opportunities,
                                 origin, period, reason, source, dry_run)


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def complete_commitment(
    commitment: Annotated[str, Field(description="ID like COM-4, page ID or title.")],
    status: Annotated[str, Field(description="DONE or DROPPED.")] = "DONE",
    done_via: Annotated[str | None, Field(description="Interaction that closed it (ID or title).")] = None,
    reason: Annotated[str, Field(description="The user's words / the evidence.")] = "",
    source: Annotated[str, Field(description='"me" if dictated, "assistant" if inferred, "import" if from a document.')] = "me",
    dry_run: Annotated[bool, Field(description="Show the preview without creating queue rows.")] = False,
) -> str:
    """Propose marking a commitment DONE or DROPPED, optionally linking the interaction."""
    return domain.complete_commitment(_workspace(), commitment, status, done_via, reason, source, dry_run)


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def update_item(
    database: Annotated[str, Field(description="Database name as shown by overview.")],
    item: Annotated[str, Field(description="ID like HAB-1, page ID or title.")],
    fields: Annotated[dict[str, Any] | None, Field(description="{property: new value}, same value rules as propose.")] = None,
    reviewed: Annotated[bool, Field(description="Also set Last Reviewed to today (databases that have it).")] = False,
    reason: Annotated[str, Field(description="The user's words / the evidence.")] = "",
    source: Annotated[str, Field(description='"me" if dictated, "assistant" if inferred, "import" if from a document.')] = "me",
    dry_run: Annotated[bool, Field(description="Show the preview without creating queue rows.")] = False,
) -> str:
    """Propose changing fields of one existing item. Goal/question closing and
    target-date changes still need confirmation at approval."""
    return domain.update_item(_workspace(), database, item, fields, reviewed, reason, source, dry_run)


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def set_inactive(
    database: Annotated[str, Field(description="Database name as shown by overview.")],
    item: Annotated[str, Field(description="ID like HAB-1, page ID or title.")],
    reason: Annotated[str, Field(description="The user's words / the evidence.")] = "",
    source: Annotated[str, Field(description='"me" if dictated, "assistant" if inferred, "import" if from a document.')] = "me",
    dry_run: Annotated[bool, Field(description="Show the preview without creating queue rows.")] = False,
) -> str:
    """Propose retiring an item (status becomes its inactive option). Nothing is ever deleted."""
    return domain.set_inactive(_workspace(), database, item, reason, source, dry_run)


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def add_person(
    name: Annotated[str, Field(description="Full name.")],
    organization: Annotated[str | None, Field(description="Existing organization.")] = None,
    title: Annotated[str | None, Field(description="Job title.")] = None,
    relationship: Annotated[str | None, Field(description="Recruiter, Academic, Technical, Mentor, Manager, Peer, Personal.")] = None,
    familiarity: Annotated[str | None, Field(description="Collaborated, In-Person, Call, Online, No-Contact.")] = None,
    email: Annotated[str | None, Field(description="E-mail address.")] = None,
    summary: Annotated[str | None, Field(description="Who they are to the user, in a line.")] = None,
    fields: Annotated[list[str] | str | None, Field(description='Existing fields.')] = None,
    areas: Annotated[list[str] | str | None, Field(description='Existing areas.')] = None,
    channels: Annotated[str | None, Field(description="How to reach them (LinkedIn, WhatsApp…).")] = None,
    allow_duplicate: Annotated[bool, Field(description="Only after the look-alike check showed it is a different person.")] = False,
    reason: Annotated[str, Field(description="The user's words / the evidence.")] = "",
    source: Annotated[str, Field(description='"me" if dictated, "assistant" if inferred, "import" if from a document.')] = "me",
    dry_run: Annotated[bool, Field(description="Show the preview without creating queue rows.")] = False,
) -> str:
    """Propose a new person. Refuses if someone with a similar name exists: use that person instead."""
    return domain.add_person(_workspace(), name, organization, title, relationship, familiarity, email, summary,
                             fields, areas, channels, allow_duplicate, reason, source, dry_run)


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def add_organization(
    name: Annotated[str, Field(description="Organization name.")],
    category: Annotated[str | None, Field(description="STARTUP, COMPANY, LAB, INSTITUTE, UNIVERSITY, PROGRAM.")] = None,
    relationship: Annotated[str | None, Field(description="WORKED-WITH, CURRENT, CONTACTED, TARGET, NONE.")] = None,
    website: Annotated[str | None, Field(description="URL.")] = None,
    country: Annotated[str | None, Field(description="Existing place.")] = None,
    fields: Annotated[list[str] | str | None, Field(description='Existing fields.')] = None,
    part_of: Annotated[str | None, Field(description="Parent organization.")] = None,
    allow_duplicate: Annotated[bool, Field(description="Only after the look-alike check showed it is a different one.")] = False,
    reason: Annotated[str, Field(description="The user's words / the evidence.")] = "",
    source: Annotated[str, Field(description='"me" if dictated, "assistant" if inferred, "import" if from a document.')] = "me",
    dry_run: Annotated[bool, Field(description="Show the preview without creating queue rows.")] = False,
) -> str:
    """Propose a new organization. Refuses if one with a similar name exists."""
    return domain.add_organization(_workspace(), name, category, relationship, website, country, fields, part_of,
                                   allow_duplicate, reason, source, dry_run)


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def review(
    date: Annotated[str, Field(description="Reference day; default today.")] = "today",
    horizon_days: Annotated[int, Field(description="How far ahead 'due soon' looks (days).")] = 7,
    contact_days: Annotated[int, Field(description="People not contacted for more than this many days are listed.")] = 60,
    sections: Annotated[list[str] | None, Field(description=(
        "Only these sections: commitments, decisions, goals, opportunities, people, habits, checkins, "
        "conversations, queue. Default: all."))] = None,
) -> str:
    """The weekly review, read-only: overdue and upcoming commitments, things
    waiting on others, decisions past or near their decide-by date, goals at
    risk or past target, goals and areas due for review, opportunity deadlines,
    people not contacted in a while, lapsed habits, the check-in trend (sleep,
    energy) and open conversations. Go through it with the user, then stamp what
    they reviewed with update_item(reviewed=true) and propose any updates."""
    return review_mod.review(_workspace(), date, horizon_days, contact_days, sections)


@mcp.tool(annotations=WRITES)
@_safe
@_logged
def log_conversation(
    title: Annotated[str, Field(description="What it was about, e.g. 'Low energy since moving to Germany'.")],
    summary: Annotated[str, Field(description="3-6 lines: what was explored and what came out of it. Not the transcript.")],
    date: Annotated[str, Field(description="Day of the conversation: YYYY-MM-DD, today or yesterday.")] = "today",
    conclusions: Annotated[str | None, Field(description="What the user concluded or decided, in their words if possible.")] = None,
    outcome: Annotated[str, Field(description="CHANGED (it changed the workspace), NO-CHANGE, or OPEN (unresolved).")] = "NO-CHANGE",
    link: Annotated[str | None, Field(description="Link to the chat.")] = None,
    areas: Annotated[list[str] | str | None, Field(description="Existing areas it touched.")] = None,
    goals: Annotated[list[str] | str | None, Field(description="Existing goals it touched.")] = None,
    open_questions: Annotated[list[str] | str | None, Field(description="Existing open questions it touched.")] = None,
    people: Annotated[list[str] | str | None, Field(description="Existing people it was about.")] = None,
    commitments: Annotated[list[str] | str | None, Field(description="Existing commitments it touched.")] = None,
    follow_ups: Annotated[list[dict[str, Any]] | None, Field(description=(
        "New commitments it produced, each {name (verb first), due?, importance?, kind?}; linked to the record."))] = None,
    reason: Annotated[str, Field(description="Why it is worth keeping / the user's words.")] = "",
    source: Annotated[str, Field(description='"assistant" when you summarised it (default), "me" if the user dictated it.')] = "assistant",
    dry_run: Annotated[bool, Field(description="Show the preview without creating queue rows.")] = False,
    body: Annotated[str | None, Field(description="Markdown for the record's page, if the summary is not enough.")] = None,
) -> str:
    """Keep a conversation worth remembering in Conversations, even when nothing
    else changed: a short summary, conclusions and the chat link, linked to the
    areas, goals, questions and people it touched. Proposes only; needs approval.
    Offer it at the end of a substantial conversation; search Conversations before
    discussing a recurring topic.

    Example: log_conversation("Feeling low on energy", summary="...", outcome="OPEN",
    areas=["Health"], open_questions=["..."])."""
    return domain.log_conversation(_workspace(), title, summary, date, conclusions, outcome, link, areas, goals,
                                   open_questions, people, commitments, follow_ups, reason, source, dry_run, body=body)


@mcp.tool(annotations=READ_ONLY)
@_safe
@_logged
def guide() -> str:
    """The rules for working with the user's personal Notion workspace: what
    each section means, how to read and write, approval rules and workflows.
    Call this once at the start of a session unless these rules are already
    in your instructions."""
    return guide_text(_workspace().settings)


@mcp.resource("guide://agent", name="agent-guide", title="Agent guide",
              description="Rules for working with the personal Notion workspace.",
              mime_type="text/markdown")
def guide_resource() -> str:
    return guide_text(_workspace().settings)


@mcp.prompt(name="start-session", title="Start session",
            description="Load the agent guide and the current workspace map into the chat.")
def start_session() -> str:
    ws = _workspace()
    try:
        workspace_map = tools.overview(ws)
    except Exception as err:   # noqa: BLE001
        workspace_map = f"(Could not load the workspace map: {err}. Call `overview` to retry.)"
    return (
        "You are my personal agent for this session. Follow the guide below, "
        "use the personal-agent tools, and answer from my Notion workspace.\n\n"
        f"{guide_text(ws.settings)}\n\n---\n\n# Current workspace map\n\n{workspace_map}\n\n"
        "Reply with one short line confirming you are ready, then wait for my request."
    )


OAUTH_PUBLIC_PATHS = frozenset({"/authorize", "/token", "/register", "/revoke", "/login", "/healthz"})


class BearerAuth:
    """ASGI middleware: every request must carry `Authorization: Bearer <token>`.

    The token is either the static `PERSONAL_AGENT_TOKEN` (Claude Code, the Jetson worker) or, when
    OAuth is on, an access token issued by `OwnerOAuthProvider` (hosted assistants). The OAuth
    endpoints themselves stay reachable without a token; they refuse everyone but the owner.
    The sleep, workout and screen time addresses take their own token only, and that token opens nothing else.
    """

    def __init__(self, app, token: str, oauth=None, resource_metadata_url: str | None = None,
                 health_token: str = "") -> None:
        self.app = app
        self._health = health_token.encode()
        self._token = token.encode()
        self._oauth = oauth
        self._metadata_url = resource_metadata_url

    def _is_public(self, path: str) -> bool:
        return self._oauth is not None and (path in OAUTH_PUBLIC_PATHS or path.startswith("/.well-known/"))

    async def _allowed(self, value: bytes) -> bool:
        if hmac.compare_digest(value, self._token):
            return True
        return self._oauth is not None and await self._oauth.load_access_token(value.decode("utf-8", "replace")) is not None

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and not self._is_public(scope["path"]):
            supplied = dict(scope["headers"]).get(b"authorization", b"")
            scheme, _, value = supplied.partition(b" ")
            if scope["path"] in HEALTH_PATHS:
                allowed = bool(self._health) and hmac.compare_digest(value.strip(), self._health)
            else:
                allowed = await self._allowed(value.strip())
            if scheme.lower() != b"bearer" or not allowed:
                body = b'{"error": "unauthorized"}'
                challenge = b"Bearer"
                if self._metadata_url:    # tells OAuth-capable clients where to log in
                    challenge = f'Bearer resource_metadata="{self._metadata_url}"'.encode()
                await send({"type": "http.response.start", "status": 401, "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                    (b"www-authenticate", challenge),
                ]})
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)


def _receive_health(what: str, receive):
    """POST from the iPhone Shortcuts: sleep.py, workouts.py and screen.py. Answers with one line of text."""
    async def endpoint(request):
        from starlette.concurrency import run_in_threadpool
        from starlette.responses import PlainTextResponse

        raw = b""
        async for part in request.stream():
            raw += part
            if len(raw) > sleep.MAX_BYTES:
                return PlainTextResponse("Too much data: set the Shortcut to the last 3 days.", 413)
        try:
            answer = await run_in_threadpool(receive, _workspace(), raw.decode("utf-8", "replace"))
        except QueryError as err:
            log.warning("%s refused: %s", what.lower(), err)
            return PlainTextResponse(f"{what} not saved. {err}", 422)
        except Exception as err:   # noqa: BLE001 - say it on the phone, keep the details here
            log.exception("%s failed", what.lower())
            return PlainTextResponse(f"{what} not saved: {type(err).__name__}. The server's log says why.", 502)
        return PlainTextResponse(answer)
    return endpoint


HEALTH_PATHS = {sleep.PATH: ("Sleep", sleep.receive), workouts.PATH: ("Workout", workouts.receive),
                screen.PATH: ("Screen time", screen.receive)}


def build_http_app(host: str, path: str, token: str, extra_hosts: tuple[str, ...] = (),
                   oauth=None, public_url: str | None = None, health_token: str = ""):
    """The MCP endpoint at `path`, behind the bearer-token check.

    With `oauth` (an `OwnerOAuthProvider`) and `public_url` (the HTTPS address assistants use),
    the OAuth endpoints are served too and OAuth access tokens are accepted next to the static token.
    """
    from mcp.server.transport_security import TransportSecuritySettings

    security = None
    if extra_hosts:    # e.g. a Tailscale name or LAN IP; loopback is always allowed
        security = TransportSecuritySettings(
            allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*", *[f"{h}:*" for h in extra_hosts], *extra_hosts],
            allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*",
                             *[f"http://{h}:*" for h in extra_hosts], *[f"https://{h}" for h in extra_hosts]],
        )
    elif host not in ("127.0.0.1", "localhost", "::1"):
        security = TransportSecuritySettings(enable_dns_rebinding_protection=False)   # token is the guard
    app = mcp.streamable_http_app(streamable_http_path=path, host=host, transport_security=security)
    if health_token:
        from starlette.routing import Route
        for at, (what, receive) in HEALTH_PATHS.items():
            app.router.routes.insert(0, Route(at, endpoint=_receive_health(what, receive), methods=["POST"]))
    metadata_url = None
    if oauth is not None:
        from mcp.server.auth.routes import build_resource_metadata_url, create_auth_routes, create_protected_resource_routes
        from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions

        from .oauth import SCOPE

        # AuthSettings keeps a path-less issuer without a trailing slash, which RFC 8414 compares exactly.
        urls = AuthSettings(issuer_url=public_url.rstrip("/"), resource_server_url=public_url.rstrip("/") + path,
                            validate_token_resource=False)
        issuer, resource = urls.issuer_url, urls.resource_server_url
        routes = [
            *create_auth_routes(
                oauth, issuer,
                client_registration_options=ClientRegistrationOptions(
                    enabled=True, valid_scopes=[SCOPE], default_scopes=[SCOPE]),
                revocation_options=RevocationOptions(enabled=True)),
            *create_protected_resource_routes(resource, [issuer], scopes_supported=[SCOPE],
                                              resource_name="Personal Agent"),
            *oauth.login_routes(),
        ]
        app.router.routes[:0] = routes
        metadata_url = str(build_resource_metadata_url(resource))
    return BearerAuth(app, token, oauth, metadata_url, health_token)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="agent-mcp", description="Personal Agent MCP server.")
    parser.add_argument("--transport", choices=("stdio", "http"),
                        default=os.environ.get("PERSONAL_AGENT_TRANSPORT", "stdio"))
    parser.add_argument("--host", default=os.environ.get("PERSONAL_AGENT_HOST", "127.0.0.1"),
                        help="HTTP only. Default 127.0.0.1 (this machine). Use 0.0.0.0 to reach it from other devices.")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PERSONAL_AGENT_PORT", "8765")))
    parser.add_argument("--path", default=os.environ.get("PERSONAL_AGENT_PATH", "/mcp"))
    args = parser.parse_args(argv)

    if args.transport == "stdio":
        threading.Thread(target=_workspace().warm, daemon=True).start()    # first tool call is then fast
        mcp.run()
        return

    settings = load_settings()
    if not settings.http_token or len(settings.http_token) < 24:
        raise SystemExit(
            "PERSONAL_AGENT_TOKEN is missing or too short (min. 24 characters). Set it in .env. Generate one with:\n"
            "  python3 -c \"import secrets; print(secrets.token_urlsafe(32))\""
        )
    if settings.health_token and (len(settings.health_token) < 24 or settings.health_token == settings.http_token):
        raise SystemExit("PERSONAL_AGENT_HEALTH_TOKEN needs at least 24 characters, and must differ from PERSONAL_AGENT_TOKEN.")
    import uvicorn
    from urllib.parse import urlparse

    from .oauth import MIN_PASSWORD_LENGTH, OwnerOAuthProvider

    oauth, hosts = None, settings.allowed_hosts
    if settings.public_url:
        if not settings.public_url.startswith("https://"):
            raise SystemExit("PERSONAL_AGENT_PUBLIC_URL must start with https:// (e.g. https://jetson.your-tailnet.ts.net).")
        if len(settings.owner_password) < MIN_PASSWORD_LENGTH:
            raise SystemExit(
                f"PERSONAL_AGENT_OWNER_PASSWORD is missing or shorter than {MIN_PASSWORD_LENGTH} characters. "
                "It is the password you type on the login page when an assistant connects."
            )
        oauth = OwnerOAuthProvider(settings.public_url, settings.owner_password, settings.state_dir / "oauth.json")
        hosts = (*hosts, urlparse(settings.public_url).hostname or "")
    logging.basicConfig(level=logging.INFO)
    threading.Thread(target=_workspace().keep_fresh, daemon=True).start()
    log.info("Serving on http://%s:%s%s (%s)", args.host, args.port, args.path,
             f"bearer token or OAuth via {settings.public_url}" if oauth else "bearer token required")
    uvicorn.run(build_http_app(args.host, args.path, settings.http_token, hosts, oauth, settings.public_url,
                               settings.health_token),
                host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
