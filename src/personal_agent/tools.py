"""The tools, as plain functions returning text.

The MCP server (`server.py`) and the command line (`cli.py`) both call these
functions, so running a tool from the terminal shows exactly what the model
receives.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import difflib
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from .blocks import render_text, window
from .names import Item
from .notion_api import NotionError

from .query import QueryError, build_filter, build_sort, parse_date, resolve_database
from .registry import Database, Registry
from .values import decode, format_value, norm_id
from .rows import rows_of
from .workspace import Workspace

def _count(db: Database) -> str:
    if db.row_count is None:
        return ""
    if db.row_count > 100:
        return "100+ items"
    return "empty" if db.row_count == 0 else f"{db.row_count} item{'s' if db.row_count != 1 else ''}"


def _one_line(text: str, limit: int = 140) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def refresh(ws: Workspace) -> str:
    """Start reloading the workspace map and every database's names. It takes 1-2 minutes, longer than a
    chat client waits, so it runs in the background and the old copy keeps being served meanwhile."""
    if not ws._refreshing.acquire(blocking=False):
        return "A refresh is already running. It finishes within a couple of minutes."

    def run():
        try:
            ws.refresh_all()
        finally:
            ws._refreshing.release()
    threading.Thread(target=run, daemon=True).start()
    return "Refresh started in the background (1-2 minutes). Answers use the current copy until it finishes."


def overview(ws: Workspace, refresh: bool = False) -> str:
    """Map of the workspace: every section, page and database, what each is
    for, and how many items each database holds. Call this first."""
    reg = ws.registry(refresh=refresh)
    entries: list[tuple[int, list[str], str]] = []
    for db in reg.databases:
        details = ", ".join(x for x in ("database", _count(db)) if x)
        line = f"{db.name} ({details})"
        if db.description:
            line += f": {_one_line(db.description)}"
        entries.append((db.order, db.path, line))
    for page in reg.pages:
        state = "page, empty" if page.is_empty else "page"
        line = f"{page.name} ({state})"
        if page.intro:
            line += f": {_one_line(page.intro)}"
        entries.append((page.order, page.path, line))

    # Group by path, in the order things appear in Notion.
    entries.sort(key=lambda e: e[0])
    groups: dict[tuple[str, ...], list[str]] = {}
    for _, path, line in entries:
        groups.setdefault(tuple(path), []).append(line)

    built = datetime.fromtimestamp(reg.built_at, ZoneInfo(ws.settings.timezone)).strftime("%Y-%m-%d %H:%M")
    out = [f"Workspace: {reg.root_title} (map built {built})", ""]
    for path in groups:
        out.append(" › ".join(path) if path else "(top level)")
        out += [f"  - {line}" for line in groups[path]]
        out.append("")
    undescribed = [d.name for d in reg.databases if not d.description]
    if undescribed:
        out.append("No description yet (ask the user what these are for): " + ", ".join(undescribed))
    return "\n".join(out).rstrip()


# --------------------------------------------------------------------------
LONG_TEXT = 90
MAX_LIMIT = 100


def _resolve_relations(ws: Workspace, reg: Registry, db: Database, values: dict) -> dict:
    out = {}
    for prop in db.properties:
        value = values.get(prop.name)
        if prop.type == "relation" and value:
            target = reg.database_by_id(prop.relation_to)
            value = [ws.names.name_of(target, pid) for pid in value]
        out[prop.name] = value
    return out


def format_row(db: Database, page_id: str, values: dict) -> str:
    """One item as a compact block: header line, short fields, links, long text."""
    title_prop = next((p for p in db.properties if p.type == "title"), None)
    label = next((values[p.name] for p in db.properties if p.type == "unique_id" and values.get(p.name)), "")
    title = values.get(title_prop.name) if title_prop else "Untitled"
    lines = [f"{label + ' · ' if label else ''}{title or 'Untitled'}  [id {page_id}]"]
    short, links, long = [], [], []
    for prop in db.properties:
        if prop.type in ("title", "unique_id"):
            continue
        text = format_value(values.get(prop.name))
        if not text:
            continue
        if prop.type == "relation":
            links.append(f"{prop.name}: {text}")
        elif len(text) > LONG_TEXT:
            long.append(f"{prop.name}: {text}")
        else:
            short.append(f"{prop.name}: {text}")
    for group in (short, links):
        if group:
            lines.append("  " + " · ".join(group))
    lines += [f"  {line}" for line in long]
    return "\n".join(lines)


def _query(ws: Workspace, database: str, where: dict[str, str] | None, search: str | None,
           sort: str | None, limit: int, max_limit: int | None = None):
    """Shared by find and data: resolve the database, build the filter, fetch one page of rows."""
    reg = ws.registry()
    db = resolve_database(reg, database)
    conditions = dict(where or {})
    if search:
        title = next(p.name for p in db.properties if p.type == "title")
        conditions[title] = f"~{search}"
    notes: list[str] = []
    notion_filter = build_filter(reg, db, conditions, ws.names, ws.settings.timezone, notes)
    sorts = build_sort(db, sort)
    limit = max(1, min(limit, max_limit or MAX_LIMIT))
    rows = ws.api.query(db.data_source_id, filter=notion_filter, sorts=sorts, limit=limit + 1)
    more = len(rows) > limit
    return db, rows[:limit], more, notes, conditions, limit


def find(ws: Workspace, database: str, where: dict[str, str] | None = None, search: str | None = None,
         sort: str | None = None, limit: int = 20) -> str:
    """Rows of one database, filtered. Links are shown as names."""
    reg = ws.registry()
    db, rows, more, notes, conditions, limit = _query(ws, database, where, search, sort, limit)

    described = " and ".join(f"{k} {v}" if str(v)[:1] in "<>!~=" else f"{k} = {v}" for k, v in conditions.items())
    head = f"{db.name}: {len(rows)}{'+' if more else ''} result{'s' if len(rows) != 1 else ''}"
    head += f" where {described}" if described else ""
    head += f", sorted by {sort}" if sort else ", most recently edited first"
    if notes:
        head += "\nNote: " + "; ".join(notes) + "."
    if not rows:
        return head + ". Nothing matches."
    blocks = []
    for row in rows:
        values = {name: decode(prop) for name, prop in row["properties"].items()}
        blocks.append(format_row(db, norm_id(row["id"]), _resolve_relations(ws, reg, db, values)))
    if more:
        hint = "narrow with `where` or `search`" + (f", or raise `limit` (max {MAX_LIMIT})" if limit < MAX_LIMIT else "")
        tail = f"\n\nShowing the first {len(rows)}; more exist: {hint}."
    else:
        tail = ""
    return head + "\n\n" + "\n\n".join(blocks) + tail


# --------------------------------------------------------------------------
# get / person / agenda


LABEL_RE = re.compile(r"^\s*([A-Za-z]+)-(\d+)\s*$")
HEX_RE = re.compile(r"[0-9a-fA-F]{32}")
CLOSED_STATES = {"done", "dropped", "closed", "cancelled", "canceled", "declined", "rejected",
                 "achieved", "abandoned", "resolved", "accepted", "inactive", "completed"}


def _load_row(ws: Workspace, page_id: str) -> dict | None:
    try:
        return ws.api.page(page_id)
    except NotionError as err:
        if err.status in (400, 404):
            return None
        raise


def _row_database(reg: Registry, page: dict) -> Database | None:
    parent = page.get("parent", {})
    source = (parent.get("data_source_id") or "").replace("-", "")
    return reg.database_by_id(source) if source else None


def _locate(ws: Workspace, item: str, database: str | None) -> tuple[str, Database | None] | str:
    """Find a page from an ID like INT-14, a page ID or link, or a title.
    Returns (page_id, database or None), or a message asking which of several items is meant.
    Raises QueryError when nothing matches."""
    reg = ws.registry()
    label = LABEL_RE.match(item)
    if label:
        db = reg.database_by_prefix(label.group(1))
        if db:
            prop = next(p for p in db.properties if p.type == "unique_id" and p.prefix.upper() == label.group(1).upper())
            rows = ws.api.query(db.data_source_id, filter={"property": prop.name, "unique_id": {"equals": int(label.group(2))}}, limit=1)
            if not rows:
                raise QueryError(f"No item {item.upper()} in {db.name}.")
            return norm_id(rows[0]["id"]), db
    hexid = HEX_RE.search(item.replace("-", ""))
    if hexid:
        return hexid.group(0).lower(), None
    # By title: in one database, or everywhere (databases and text pages).
    dbs = [resolve_database(reg, database)] if database else reg.databases
    candidates: list[tuple[Item, float]] = []
    for db in dbs:
        candidates += ws.names.match(db, item, cutoff=0.7)
    if not database:
        for page in reg.pages:
            score = 1.0 if page.name.lower() == item.strip().lower() else 0.0
            if score:
                candidates.append((Item(page.page_id, page.name, "", "page"), score))
    candidates.sort(key=lambda c: -c[1])
    if not candidates:
        raise QueryError(f"Nothing called '{item}'. Try find(..., search=...) or check the spelling.")
    best, score = candidates[0]
    close = [c for c in candidates[1:] if c[1] >= score - 0.05]
    if close and score < 1.0:
        options = "\n".join(f"- {i.label + ' · ' if i.label else ''}{i.title} ({i.database})" for i, _ in [candidates[0]] + close[:7])
        return f"'{item}' could be several items; ask which one, or call get with its ID:\n{options}"
    return best.page_id, reg.find_database(best.database)


CONTENT_CHARS = 8000        # page content returned per call for one item
BATCH_CHARS = 12000         # total page content shared by the items of a batch
MAX_BATCH = 10


def _get_one(ws: Workspace, item: str, database: str | None, offset: int, max_chars: int) -> str:
    located = _locate(ws, item, database)
    if isinstance(located, str):
        return located
    page_id, db = located
    page = _load_row(ws, page_id)
    if page is None:
        raise QueryError(f"No page with ID {page_id}, or the integration can't see it.")
    reg = ws.registry()
    db = db or _row_database(reg, page)
    values = {name: decode(prop) for name, prop in page.get("properties", {}).items()}
    if db is None:   # a plain page (Profile, Direction…)
        title = next((v for k, v in values.items() if isinstance(v, str)), "Untitled")
        head = f"{title}  [page, id {page_id}]"
    else:
        # Links with their IDs, so the model can follow them with get().
        shown = {}
        for prop in db.properties:
            value = values.get(prop.name)
            if prop.type == "relation" and value:
                target = reg.database_by_id(prop.relation_to)
                items = ws.names.items(target) if target else {}
                value = [f"{items[p].title} ({items[p].label})" if p in items and items[p].label
                         else (items[p].title if p in items else p) for p in value]
            shown[prop.name] = value
        head = f"[{db.name}] " + format_row(db, page_id, shown)
    text = render_text(ws.api, page_id)
    edited = page.get("last_edited_time", "")[:10]
    heading = "Page content:"
    if offset >= len(text) > 0:
        body = f"(no content after character {offset}: the page has {len(text)} characters)"
    else:
        chunk, end = window(text, offset, max_chars)
        body = chunk or "(empty)"
        if offset or end < len(text):
            heading = f"Page content (characters {offset}-{end} of {len(text)}):"
        if end < len(text):
            body += (f"\n… {len(text) - end} more characters. "
                     f"Continue with get(item=\"{page_id}\", offset={end}).")
    return f"{head}\n  Last edited: {edited}\n\n{heading}\n{body}"


def get(ws: Workspace, item: str | list[str], database: str | None = None, offset: int = 0) -> str:
    """One item (or several) with all properties, links (with IDs) and page content."""
    if isinstance(item, str):
        return _get_one(ws, item, database, max(0, offset), CONTENT_CHARS)
    if not item:
        raise QueryError("`item` is an empty list.")
    if len(item) > MAX_BATCH:
        raise QueryError(f"At most {MAX_BATCH} items at once; got {len(item)}.")
    if offset:
        raise QueryError("`offset` works with a single item. Open it alone to read the rest of its content.")
    budget = max(1500, BATCH_CHARS // len(item))
    parts = []
    for one in item:
        try:
            parts.append(_get_one(ws, one, database, 0, budget))
        except QueryError as err:          # one bad ID must not hide the others
            parts.append(f"{one}: {err}")
    return ("\n\n" + "=" * 40 + "\n\n").join(parts)


# --------------------------------------------------------------------------
# data: the same reads as find / get, as JSON for apps (the terminal app)

DATA_MAX_ROWS = 200
DATA_MAX_CHARS = 60000


def _icon_json(page: dict) -> dict | None:
    """A page's icon, for apps: {"emoji": "🏃"}, {"notion": "pizza", "color": "red"} (Notion's own
    icon set), or {"url": ...} (an uploaded or linked image; uploaded ones expire after an hour)."""
    icon = page.get("icon") or {}
    kind = icon.get("type")
    if kind == "emoji" and icon.get("emoji"):
        return {"emoji": icon["emoji"]}
    if kind == "icon" and (icon.get("icon") or {}).get("name"):
        return {"notion": icon["icon"]["name"], "color": icon["icon"].get("color") or "gray"}
    if kind in ("external", "file", "custom_emoji"):
        url = (icon.get(kind) or {}).get("url")
        if url:
            return {"url": url, **({"expires": True} if kind == "file" else {})}
    return None


def _row_json(db: Database, page: dict, values: dict) -> dict:
    title_prop = next((p for p in db.properties if p.type == "title"), None)
    label = next((values[p.name] for p in db.properties if p.type == "unique_id" and values.get(p.name)), None)
    return {
        "id": label or norm_id(page["id"]),
        "page_id": norm_id(page["id"]),
        "title": (values.get(title_prop.name) if title_prop else None) or "Untitled",
        "last_edited": page.get("last_edited_time", ""),
        "icon": _icon_json(page),
        "properties": {p.name: values.get(p.name) for p in db.properties if p.type not in ("title", "unique_id")},
    }


def data(ws: Workspace, database: str | None = None, item: str | None = None,
         where: dict[str, str] | None = None, search: str | None = None, sort: str | None = None,
         limit: int = 50) -> str:
    """Rows of one database (database=...) or one item/page with its content (item=...), as JSON.
    Links are names. Dates are {start, end}. Same filters as find."""
    if bool(database) == bool(item):
        raise QueryError("Give exactly one of `database` (rows) or `item` (one page).")
    reg = ws.registry()
    if database:
        db, rows, more, notes, _, _ = _query(ws, database, where, search, sort, limit, DATA_MAX_ROWS)
        out = []
        for row in rows:
            values = {name: decode(prop) for name, prop in row["properties"].items()}
            out.append(_row_json(db, row, _resolve_relations(ws, reg, db, values)))
        return json.dumps({"database": db.name, "rows": out, "more": more, "notes": notes}, ensure_ascii=False)

    located = _locate(ws, item, None)
    if isinstance(located, str):
        raise QueryError(located)
    page_id, db = located
    page = _load_row(ws, page_id)
    if page is None:
        raise QueryError(f"No page with ID {page_id}, or the integration can't see it.")
    db = db or _row_database(reg, page)
    values = {name: decode(prop) for name, prop in page.get("properties", {}).items()}
    if db is None:
        result = {"id": page_id, "page_id": page_id, "database": None,
                  "title": next((v for v in values.values() if isinstance(v, str)), "Untitled"),
                  "last_edited": page.get("last_edited_time", ""), "properties": {}}
    else:
        result = {**_row_json(db, page, _resolve_relations(ws, reg, db, values)), "database": db.name}
    text = _content(ws, page_id, page.get("last_edited_time", ""))
    result["content"], result["links"] = text[:DATA_MAX_CHARS], True      # links: the text keeps them
    result["truncated"] = len(text) > DATA_MAX_CHARS
    return json.dumps(result, ensure_ascii=False)


_texts: dict[str, tuple[str, str]] = {}          # page → (when it was last edited, its text)


def forget_text(page_id: str) -> None:
    """Its content was changed here: read it again next time."""
    for key in {page_id, page_id.replace("-", "")}:
        _texts.pop(key, None)


def _content(ws: Workspace, page_id: str, edited: str) -> str:
    """A page's text, read again only when the page was edited."""
    kept = _texts.get(page_id)
    if kept and edited and kept[0] == edited:
        return kept[1]
    text = render_text(ws.api, page_id)
    # Notion's times are whole minutes: a page edited just now may be edited again within the same one
    if edited and edited < time.strftime("%Y-%m-%dT%H:%M", time.gmtime(time.time() - 180)):
        _texts[page_id] = (edited, text)
    return text


def snapshot(ws: Workspace, databases: list[str], known: dict[str, str] | None = None, max_age: float = 60) -> str:
    """Every row of the databases named, as JSON, from the live copy (rows.py): {name: {hash, rows}},
    {name: {hash, same: true}} when the app already has exactly that (`known`: name → hash),
    {name: {missing: true}} or {name: {problem}}. Of the Assistant Queue: what's PENDING and the 60
    changes applied last."""
    reg = ws.registry()

    def one(name: str) -> dict:
        try:
            db = resolve_database(reg, name)
        except QueryError:
            return {"missing": True}
        try:
            found = rows_of(ws, db, max_age)
            if db.name.lower() == "assistant queue":
                status = lambda p: decode(p["properties"]["Status"])                      # noqa: E731
                when = lambda p: (decode(p["properties"].get("Applied At", {"type": "date", "date": None})) or {}).get("start") or ""  # noqa: E731,E501
                found = [p for p in found if status(p) == "PENDING"] + sorted(
                    (p for p in found if status(p) == "APPLIED"), key=when, reverse=True)[:60]
            else:
                found = sorted(found, key=lambda p: p.get("last_edited_time") or "", reverse=True)
            rows = [_row_json(db, p, _resolve_relations(ws, reg, db, {n: decode(v) for n, v in p["properties"].items()}))
                    for p in found]
        except NotionError as err:
            return {"problem": str(err)[:200]}
        mark = hashlib.md5(json.dumps(rows, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        return {"hash": mark, "same": True} if (known or {}).get(name) == mark else {"hash": mark, "rows": rows}
    with ThreadPoolExecutor(max_workers=8) as pool:
        return json.dumps(dict(zip(databases, pool.map(one, databases))), ensure_ascii=False)


MAX_SEARCH = 50
SEARCH_CUTOFF = 0.7


def search(ws: Workspace, text: str, databases: list[str] | None = None, limit: int = 15) -> str:
    """Titles and IDs matching `text` across the whole workspace (or the given databases)."""
    text = text.strip()
    if not text:
        raise QueryError("Give some text to search for.")
    reg = ws.registry()
    dbs = [resolve_database(reg, name) for name in databases] if databases else reg.databases
    limit = max(1, min(limit, MAX_SEARCH))
    hits: list[tuple[float, int, str]] = []
    for db in dbs:
        for found, score in ws.names.match(db, text, cutoff=SEARCH_CUTOFF):
            label = f"{found.label} · " if found.label else ""
            fuzzy = f"  (match {int(score * 100)}%)" if score < 0.9 else ""
            hits.append((score, db.order, f"- {label}{found.title}  [{db.name}]{fuzzy}"))
    if not databases:
        q = text.lower()
        for page in reg.pages:
            name = page.name.lower()
            score = 1.0 if q == name else 0.9 if q in name else difflib.SequenceMatcher(None, q, name).ratio()
            if score >= SEARCH_CUTOFF:
                hits.append((round(score, 2), page.order, f"- {page.name}  [page]"))
    hits.sort(key=lambda h: (-h[0], h[1]))
    scope = f" in {', '.join(db.name for db in dbs)}" if databases else ""
    if not hits:
        return (f"Search '{text}'{scope}: no title or ID matches. Try another spelling or a shorter word. "
                "Search covers titles and IDs only; text inside notes is not searched.")
    plural = "es" if len(hits) != 1 else ""
    out = [f"Search '{text}'{scope}: {len(hits)} match{plural}", *[h[2] for h in hits[:limit]]]
    if len(hits) > limit:
        out.append(f"\nShowing the first {limit} of {len(hits)}. Narrow with `databases` or a more specific text.")
    out.append("\nTitles and IDs only. Open an item with get(<ID>) to read its content.")
    return "\n".join(out)


def person(ws: Workspace, name: str) -> str:
    """Find a person by name, tolerating misspellings; full details if clear."""
    reg = ws.registry()
    people = next((d for d in reg.databases if d.name.lower() in ("people", "contacts")), None)
    if people is None:
        raise QueryError("No People database in the workspace.")
    matches = ws.names.match(people, name, cutoff=0.5)
    if not matches:
        return f"No person matches '{name}'. Use find('{people.name}', search=...) to browse."
    best, score = matches[0]
    others = [m for m in matches[1:4] if m[1] >= 0.6]
    # Clear if it's a strong match, or a fair one with no rival close behind.
    rival = others[0][1] if others else 0.0
    clear = (score >= 0.85 and rival < score - 0.05) or (score >= 0.65 and rival < score - 0.15)
    if not clear:
        lines = [f"'{name}' is not a clear match. Closest people (ask the user which one):"]
        lines += [f"- {i.label + ' · ' if i.label else ''}{i.title} (match {int(s * 100)}%)" for i, s in matches[:5]]
        return "\n".join(lines)
    note = "" if score == 1.0 else f"Note: '{name}' matched {best.title} ({int(score * 100)}%). Use this spelling.\n\n"
    also = ("\n\nOther possible matches: " + ", ".join(f"{i.title} ({i.label})" for i, _ in others)) if others else ""
    return note + get(ws, best.page_id) + also


def _date_props(db: Database) -> list[str]:
    return [p.name for p in db.properties
            if p.type == "date" and not any(w in p.name.lower() for w in ("review", "created", "edited"))]


def _open_filter(db: Database) -> tuple[str, str, list[str]] | None:
    """A Status property (name, type, closed options), if the database has one."""
    for prop in db.properties:
        if prop.type in ("select", "status") and prop.name.lower() == "status":
            closed = [o.name for o in prop.options if o.name.lower() in CLOSED_STATES]
            if closed:
                return prop.name, prop.type, closed
    return None


def agenda(ws: Workspace, start: str = "today", end: str = "+7d") -> str:
    """Everything dated in a period across the workspace, plus overdue items."""
    reg = ws.registry()
    tz = ws.settings.timezone
    first, last = parse_date(start, tz), parse_date(end, tz)
    if last < first:
        first, last = last, first
    by_day: dict[str, list[str]] = {}
    overdue: list[str] = []
    capped: list[str] = []
    for db in reg.databases:
        props = _date_props(db)
        if not props:
            continue
        status = _open_filter(db)
        in_range = [{"and": [{"property": p, "date": {"on_or_after": first}},
                             {"property": p, "date": {"on_or_before": last}}]} for p in props]
        rows = ws.api.query(db.data_source_id, filter=in_range[0] if len(in_range) == 1 else {"or": in_range}, limit=100)
        late = []
        if status:
            not_closed = [{"property": status[0], status[1]: {"does_not_equal": c}} for c in status[2]]
            late_conds = [{"and": [{"property": p, "date": {"before": first}}, *not_closed]} for p in props]
            late = ws.api.query(db.data_source_id, filter=late_conds[0] if len(late_conds) == 1 else {"or": late_conds}, limit=50)
        if len(rows) >= 100 or len(late) >= 50:
            capped.append(db.name)
        for rows_, bucket in ((rows, "range"), (late, "late")):
            for row in rows_:
                values = {n: decode(p) for n, p in row["properties"].items()}
                values = _resolve_relations(ws, reg, db, values)
                title = next((values[p.name] for p in db.properties if p.type == "title"), "") or "Untitled"
                label = next((values[p.name] for p in db.properties if p.type == "unique_id" and values.get(p.name)), "")
                state = f" · {status[0]}: {values.get(status[0])}" if status and values.get(status[0]) else ""
                people = next((format_value(values[p.name]) for p in db.properties
                               if p.type == "relation" and p.name.lower() == "people" and values.get(p.name)), "")
                for prop in props:
                    day = (values.get(prop) or {}).get("start") if isinstance(values.get(prop), dict) else None
                    if not day:
                        continue
                    day = day[:10]
                    line = f"{label + ' · ' if label else ''}{title} [{db.name}, {prop}]{state}{' · with ' + people if people else ''}"
                    is_range = bool((values.get(prop) or {}).get("end"))
                    if bucket == "late" and day < first and not is_range:   # periods aren't deadlines
                        overdue.append(f"  - {day}: {line}")
                    elif bucket == "range" and first <= day <= last:
                        by_day.setdefault(day, []).append(f"  - {line}")
    out = [f"Agenda {first} → {last} ({tz})"]
    if overdue:
        out += ["", "Overdue (date passed, not closed)"] + sorted(set(overdue))
    for day in sorted(by_day):
        weekday = date.fromisoformat(day).strftime("%a")
        out += ["", f"{day} ({weekday})"] + by_day[day]
    if len(out) == 1:
        out.append("Nothing dated in this period and nothing overdue.")
    if capped:
        out += ["", f"Note: {', '.join(capped)} may have more items than shown (row cap reached). "
                    "Use a shorter period, or find(...) with a date filter."]
    return "\n".join(out)
