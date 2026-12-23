"""Live data from the personal-agent MCP server.

Connection settings, in this order (the first that has them wins):
  1. environment variables PA_SERVER_URL and PA_SERVER_TOKEN
  2. a `.env` file in this repo's folder (git-ignored)
  3. ~/.config/personal-agent/.env

PA_SERVER_URL is the server's MCP address, e.g. https://jetson.example.ts.net/mcp
PA_SERVER_TOKEN is the server's PERSONAL_AGENT_TOKEN (sent as a bearer token).
The server's own names (PERSONAL_AGENT_PUBLIC_URL, PERSONAL_AGENT_TOKEN) work too;
an address without a path gets /mcp added.

What the app fetched last is kept in ~/.cache/personal-agent-app/, so it opens
instantly and still shows your data when the server can't be reached.
"""
from __future__ import annotations

import json
import re
import os
import time
from pathlib import Path
from urllib.parse import urlparse

REPO = Path(__file__).resolve().parents[1]

# What each part of the app fetches: databases (rows), databases read in full by
# date (more rows than one request returns), and pages (by title).
# Each bundle is saved on its own, so one missing database never hides the rest.
BUNDLES: dict[str, dict] = {
    "about": {"rows": ["Priorities", "Constraints", "Preferences", "Operating Rules"],
              "pages": ["Profile", "Personal Direction", "Professional Direction",
                        "Academic Direction", "Financial Direction"]},
    "habits": {"rows": ["Habits", "Habit Categories", "Journaling", "Interactions", "Movies"],
               "dated": {"Habits Log": "Date", "Daily Check-In": "Date"}},
    "hobbies": {"rows": ["Hobbies", "Books", "Movies", "Experiences", "Countries", "Cities", "People"]},
    # the Assistant Queue: what's waiting (rows, and the server's own preview of each), and
    # what was applied lately
    "review": {"queries": {"pending": {"database": "Assistant Queue", "where": {"Status": "PENDING"}},
                           "done": {"database": "Assistant Queue", "where": {"Status": "APPLIED"},
                                    "sort": "-Applied At", "limit": 60}},
               "texts": {"queue": ("queue", {"status": "PENDING", "limit": 100})}},
}
PAGE_ROWS = 200          # the server's most per request
MAX_PAGES = 40


# ── settings ────────────────────────────────────────────────────────────────

def _read_env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            out[key.strip()] = value.strip().strip('"').strip("'")
    except OSError:
        pass
    return out


def settings() -> tuple[str, str]:
    """(url, token); empty strings when not configured."""
    files = [REPO / ".env", Path.cwd() / ".env",
             Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "personal-agent" / ".env"]
    merged: dict[str, str] = {}
    for f in reversed(files):            # earlier files win
        merged.update(_read_env(f))
    def pick(*names: str) -> str:
        for name in names:
            value = os.environ.get(name) or merged.get(name, "")
            if value.strip():
                return value.strip()
        return ""

    # The server's own names work too, so its .env lines can be pasted as they are.
    url = pick("PA_SERVER_URL", "PERSONAL_AGENT_PUBLIC_URL")
    token = pick("PA_SERVER_TOKEN", "PERSONAL_AGENT_TOKEN")
    if url and not urlparse(url).path.strip("/"):
        url = url.rstrip("/") + "/mcp"      # the bare server address: the endpoint is /mcp
    return url, token


def configured() -> bool:
    url, token = settings()
    return bool(url and token and "example" not in url)


# ── cache ───────────────────────────────────────────────────────────────────

def cache_file(name: str) -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "personal-agent-app"
    return base / f"{name}.json"


def load_cache(name: str) -> dict | None:
    try:
        return json.loads(cache_file(name).read_text())
    except (OSError, ValueError):
        return None


def save_cache(name: str, payload: dict) -> None:
    path = cache_file(name)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False))
        tmp.replace(path)
    except OSError:
        pass


# ── fetching ────────────────────────────────────────────────────────────────

class ServerError(Exception):
    """The server answered with an error, or could not be reached."""


async def fetch_all(names: list[str] | None = None, specs: dict[str, dict] | None = None) -> dict[str, dict]:
    """Every bundle (or the ones named, or other `specs`), in one connection: {bundle: {fetched_at,
    rows, pages, missing}}. Raises ServerError."""
    from mcp.client.client import Client
    from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

    url, token = settings()
    if not url or not token:
        raise ServerError("Not set up: add the server address and token to .env")
    out: dict[str, dict] = {}
    try:
        async with create_mcp_http_client(headers={"Authorization": f"Bearer {token}"}) as http:
            async with Client(streamable_http_client(url, http_client=http)) as client:
                for bundle, spec in (specs or BUNDLES).items():
                    if names and bundle not in names:
                        continue
                    result: dict = {"fetched_at": time.time(), "rows": {}, "pages": {}, "missing": [],
                                    "problems": []}
                    for name in spec.get("rows", []):
                        data = await _guarded(result, name, _call(client, {"database": name, "limit": PAGE_ROWS}))
                        if data is not None:
                            result["rows"][name] = data.get("rows", [])
                    for name, date_prop in spec.get("dated", {}).items():
                        rows = await _guarded(result, name, _all_by_date(client, name, date_prop))
                        if rows is not None:
                            result["rows"][name] = rows
                    for key, query in spec.get("queries", {}).items():
                        data = await _guarded(result, key, _call(client, {"limit": PAGE_ROWS, **query}))
                        if data is not None:
                            result["rows"][key] = data.get("rows", [])
                    for key, (tool, args) in spec.get("texts", {}).items():
                        res = await client.call_tool(tool, args)
                        if not res.is_error:
                            result.setdefault("texts", {})[key] = "".join(getattr(c, "text", "") for c in res.content)
                    for title in spec.get("pages", []):
                        data = await _call(client, {"item": title})
                        if data is None:
                            result["missing"].append(title)
                        else:
                            result["pages"][title] = data
                    out[bundle] = result
    except BaseException as err:        # network, auth, protocol: say what happened, briefly
        if isinstance(err, (KeyboardInterrupt, SystemExit)):
            raise
        leaf = _leaf(err)
        if isinstance(leaf, ServerError):
            raise ServerError(str(leaf)) from None
        hint = await _probe(url, token) if getattr(leaf, "code", None) in (-32603, -32601) else ""
        raise ServerError(hint or _short(leaf)) from None
    return out


async def _write(tool: str, args: dict, refused: str) -> str:
    """One call to a writing tool. Returns the server's message; raises ServerError."""
    from mcp.client.client import Client
    from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

    url, token = settings()
    if not url or not token:
        raise ServerError("Not set up: add the server address and token to .env")
    try:
        async with create_mcp_http_client(headers={"Authorization": f"Bearer {token}"}) as http:
            async with Client(streamable_http_client(url, http_client=http)) as client:
                res = await client.call_tool(tool, args)
    except BaseException as err:
        if isinstance(err, (KeyboardInterrupt, SystemExit)):
            raise
        raise ServerError(_short(_leaf(err))) from None
    text = "".join(getattr(c, "text", "") for c in res.content).strip()
    if res.is_error:
        if "Unknown tool" in text:
            raise ServerError(f"The server has no `{tool}` yet: update it (git pull on main) and restart it")
        first = text.splitlines()[0] if text else refused
        raise ServerError(first.removeprefix("Error executing tool " + tool + ": ")[:200])
    return text


async def log_habit(habit: str, day: str = "now", notes: str = "") -> str:
    """Log a habit through the server's log_habit. It's the user's own tick, so the server
    writes it at once (source "me"), not as a proposal. day: "now" or YYYY-MM-DD."""
    args = {"habit": habit, "date": day, "source": "me",
            "reason": "Ticked in the app" if day == "now" else f"Added in the app for {day}"}
    if notes.strip():
        args["notes"] = notes.strip()
    return await _write("log_habit", args, "The server refused the log")


async def unlog_habit(habit: str, day: str) -> str:
    """Un-tick a day: the server moves that habit's log for the day to Notion's trash
    (restorable there for 30 days). day: YYYY-MM-DD."""
    return await _write("unlog_habit", {"habit": habit, "date": day, "source": "me",
                                        "reason": "Un-ticked in the app"}, "The server refused to remove the log")


async def log_checkin(day: str, fields: dict) -> str:
    """Write a day's Daily Check-In through the server's log_checkin (only the fields given).
    It's the user's own entry, so the server writes it at once (source "me"). day: YYYY-MM-DD."""
    args = {"date": day, "source": "me", "reason": f"Check-in entered in the app for {day}",
            **{k: v for k, v in fields.items() if v is not None}}
    return await _write("log_checkin", args, "The server refused the check-in")


async def approve(ids: list[int], confirmed: bool = False) -> str:
    """Approve Assistant Queue rows. The user clicked Approve on exactly what the preview showed."""
    args = {"ids": ids, "approved_by": "Approved in the Personal Agent app, after reading the preview"}
    if confirmed:
        args["confirmed"] = True
    return await _write("approve", args, "The server refused to approve")


async def apply(ids: list[int]) -> str:
    """Carry out approved Assistant Queue rows."""
    return await _write("apply", {"ids": ids}, "The server couldn't apply it")


async def reject(ids: list[int], reason: str = "") -> str:
    """Decline Assistant Queue rows: nothing is written."""
    return await _write("reject", {"ids": ids, "reason": reason or "Declined in the Personal Agent app"},
                        "The server refused to decline")


async def fetch_item(item: str) -> dict | None:
    """One page with its content (the `data` tool's item=...). Raises ServerError."""
    from mcp.client.client import Client
    from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

    url, token = settings()
    if not url or not token:
        raise ServerError("Not set up: add the server address and token to .env")
    try:
        async with create_mcp_http_client(headers={"Authorization": f"Bearer {token}"}) as http:
            async with Client(streamable_http_client(url, http_client=http)) as client:
                return await _call(client, {"item": item})
    except ServerError:
        raise
    except BaseException as err:
        if isinstance(err, (KeyboardInterrupt, SystemExit)):
            raise
        raise ServerError(_short(_leaf(err))) from None


async def movie_watchlist() -> dict:
    """Your unseen Letterboxd watchlist: {films, size}."""
    return await _read_json("movie_watchlist", {}, "The server couldn't get the watchlist")


# ── books ─────────────────────────────────────────────────────────────

async def _read_json(tool: str, args: dict, refused: str):
    text = await _write(tool, args, refused)
    try:
        return json.loads(text)
    except ValueError:
        raise ServerError(text[:300] or refused) from None


async def book_lookup(isbn: str = "", title: str = "", author: str = "", language: str = ""):
    """An edition's details by ISBN (a dict), or editions matching a title (a list)."""
    args = {"isbn": isbn} if isbn else {k: v for k, v in (("title", title), ("author", author),
                                                          ("language", language)) if v}
    return await _read_json("book_lookup", args, "The server couldn't look that book up")


def queue_ids(text: str) -> list[int]:
    """The queue rows a proposal made ('#12 · CREATE · Books · …')."""
    return [int(n) for n in re.findall(r"^#(\d+) ·", text or "", re.M)]


async def save_book(**fields) -> str:
    """Your own change to Books, from this app: proposed, then approved and applied at once,
    because you pressed Save on exactly what the window showed. Returns the server's words."""
    args = {k: v for k, v in fields.items() if v not in (None, "")}
    text = await _write("propose_book", args, "The server refused the book")
    ids = queue_ids(text)
    if not ids:
        return text.strip()                       # "Nothing to change: …"
    await approve(ids)
    return await apply(ids)


async def save_changes(changes: list[dict], reason: str) -> str:
    """Your own change from a form of this app: proposed, approved and applied at once, because
    you pressed Save on exactly what the form showed."""
    text = await _write("propose", {"changes": changes, "reason": reason, "source": "me"}, "The server refused it")
    ids = queue_ids(text)
    if not ids:
        raise ServerError(text.strip()[:300] or "The server refused it")
    await approve(ids)
    done = await apply(ids)
    failed = re.search(r"^#\d+ FAILED: (.+)$", done, re.M)
    if failed:
        raise ServerError(failed.group(1)[:300])
    return done


async def remove_place(item: str, is_country: bool) -> str:
    """Your own removal: the server moves the place to Notion's trash (restorable for 30 days)."""
    return await _write("remove_place", {"place": item, "database": "Countries" if is_country else "Cities",
                                         "source": "me"}, "The server refused to remove it")


async def refresh_places() -> None:
    """Only what a change to a place touches, into the saved hobbies data (quicker than all of it)."""
    got = (await fetch_all(specs={"places": {"rows": ["Countries", "Cities", "Experiences"]}}))["places"]
    saved = load_cache("hobbies")
    if saved:
        saved.setdefault("rows", {}).update(got["rows"])
        save_cache("hobbies", saved)


def patch_row(database: str, item: str, values: dict) -> None:
    """A change that was just saved in Notion, into the saved hobbies data."""
    saved = load_cache("hobbies") or {}
    for row in (saved.get("rows") or {}).get(database, []):
        if item in (row.get("page_id"), row.get("id")):
            row.setdefault("properties", {}).update(values)
            save_cache("hobbies", saved)


async def fill_books() -> str:
    """Details for every book with an ISBN that lacks them: proposals, in To review."""
    return await _write("fill_books", {}, "The server couldn't fill the books")


async def book_suggestions(limit: int = 12) -> dict:
    return await _read_json("book_suggestions", {"limit": limit}, "The server couldn't suggest books")


async def import_letterboxd(diary_csv: str, reviews_csv: str = "", watchlist_csv: str = "") -> str:
    """Send Letterboxd's export (diary.csv, reviews.csv, watchlist.csv) to the server: the diary as
    proposals, in the background; the watchlist is kept there for suggestions."""
    args = {"diary_csv": diary_csv}
    if reviews_csv:
        args["reviews_csv"] = reviews_csv
    if watchlist_csv:
        args["watchlist_csv"] = watchlist_csv
    return await _write("import_letterboxd", args, "The server couldn't import the export")


async def letterboxd_status() -> dict:
    """How the last whole-diary import is going: {state, message, proposed, error} ({} if none)."""
    text = await _write("letterboxd_status", {}, "The server couldn't say")
    try:
        return json.loads(text)
    except ValueError:
        return {}


async def sync_letterboxd() -> str:
    """Ask the server to propose Movies changes from your Letterboxd diary (proposals only)."""
    return await _write("sync_letterboxd", {}, "The server couldn't read Letterboxd")


async def _guarded(result: dict, name: str, call):
    """Run one database's request: a missing database or a problem with it (say, a renamed
    property) is noted in the bundle instead of failing the whole refresh."""
    try:
        data = await call
    except ServerError as err:
        if "no `data` tool" in str(err):
            raise
        result["problems"].append(f"{name}: {err}")
        return None
    if data is None:
        result["missing"].append(name)
    return data


async def _all_by_date(client, database: str, date_prop: str) -> list[dict] | None:
    """Every row of a database that may hold more than one request's worth: read in date
    order, each request starting on the last day the previous one reached. None if missing."""
    rows: list[dict] = []
    seen: set[str] = set()
    start = ""
    for _ in range(MAX_PAGES):
        args: dict = {"database": database, "sort": date_prop, "limit": PAGE_ROWS}
        if start:
            args["where"] = {date_prop: f">={start}"}
        data = await _call(client, args)
        if data is None:
            return None
        batch = data.get("rows", [])
        fresh = [r for r in batch if r.get("page_id") not in seen]
        for r in fresh:
            seen.add(r.get("page_id"))
            rows.append(r)
        if not data.get("more") or not fresh:
            break
        days = [((r.get("properties", {}).get(date_prop) or {}).get("start") or "")[:10] for r in batch]
        last = max((d for d in days if d), default="")
        if not last or last == start:        # a single day with more rows than one request: stop here
            break
        start = last
    return rows


async def _probe(url: str, token: str) -> str:
    """The MCP library hides HTTP status codes: ask once ourselves to explain the failure."""
    try:
        import httpx2
        async with httpx2.AsyncClient(timeout=10) as http:
            r = await http.post(url, json={}, headers={"Authorization": f"Bearer {token}",
                                                         "Accept": "application/json, text/event-stream"})
        return {401: "The server refused the token (401): check the token in .env",
                403: "The server refused this request (403): check the token and address",
                404: "Nothing at that address (404): the address in .env should end in /mcp",
                421: "The server doesn't accept this host name: add it to PERSONAL_AGENT_ALLOWED_HOSTS"
                }.get(r.status_code, "")
    except Exception:
        return ""


def _leaf(err: BaseException) -> BaseException:
    """The connection library wraps errors in exception groups: find the one that matters."""
    while isinstance(err, BaseExceptionGroup) and err.exceptions:
        ours = [e for e in err.exceptions if isinstance(e, ServerError)]
        err = ours[0] if ours else err.exceptions[0]
    return err


async def _call(client, args: dict) -> dict | None:
    """One `data` call. None when that database/page doesn't exist; ServerError otherwise."""
    res = await client.call_tool("data", args)
    text = "".join(getattr(c, "text", "") for c in res.content)
    if res.is_error:
        if "Unknown tool" in text or "not found" in text.lower() and "tool" in text.lower():
            raise ServerError("The server has no `data` tool yet: update it (git pull on main) and restart it")
        if "Nothing called" in text or "No database" in text or "Unknown database" in text:
            return None
        raise ServerError(text.strip().splitlines()[0][:160] if text.strip() else "Server error")
    try:
        return json.loads(text)
    except ValueError:
        raise ServerError("The server's answer was not JSON") from None


def _short(err: BaseException) -> str:
    text = str(err) or type(err).__name__
    if "401" in text or "Unauthorized" in text:
        return "The server refused the token (401): check the token in .env"
    if "404" in text:
        return "Nothing at that address (404): the address in .env should end in /mcp"
    for hint in ("ConnectError", "Name or service", "nodename", "timed out", "Timeout"):
        if hint in text or hint in type(err).__name__:
            return "Can't reach the server: is it running, and is the address right?"
    return text.splitlines()[0][:160]


async def check() -> dict:
    """Connect once and report: response time, server name/version, its tools.
    Never raises: problems come back in "error"."""
    from mcp.client.client import Client
    from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

    url, token = settings()
    out: dict = {"at": time.time(), "ok": False, "error": "", "ms": None, "server": "", "version": "",
                 "tools": [], "has_data": False}
    if not url or not token:
        out["error"] = "Not set up: add the server address and token to .env"
        return out
    started = time.perf_counter()
    try:
        async with create_mcp_http_client(headers={"Authorization": f"Bearer {token}"}) as http:
            async with Client(streamable_http_client(url, http_client=http)) as client:
                tools = await client.list_tools()
                out["ms"] = round((time.perf_counter() - started) * 1000)
                info = getattr(client, "server_info", None)
                out["server"] = getattr(info, "name", "") or ""
                out["version"] = getattr(info, "version", "") or ""
                out["tools"] = sorted(t.name for t in tools.tools)
                out["has_data"] = "data" in out["tools"]
                out["ok"] = True
    except BaseException as err:
        if isinstance(err, (KeyboardInterrupt, SystemExit)):
            raise
        leaf = _leaf(err)
        hint = await _probe(url, token) if getattr(leaf, "code", None) in (-32603, -32601) else ""
        out["error"] = hint or _short(leaf)
    return out


def masked(token: str) -> str:
    return "not set" if not token else ("•" * 8 + token[-4:] if len(token) > 8 else "•" * len(token))


def settings_file() -> Path:
    """Where the settings are read from (the repo's .env), creating it from the template if missing."""
    path = REPO / ".env"
    if not path.exists():
        example = REPO / ".env.example"
        try:
            path.write_text(example.read_text() if example.exists() else "PA_SERVER_URL=\nPA_SERVER_TOKEN=\n")
            path.chmod(0o600)
        except OSError:
            pass
    return path
