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

import asyncio
import json
import re
import os
import time
import uuid
from weakref import WeakKeyDictionary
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
    "network": {"rows": ["Opportunities", "People", "Organizations", "Commitments", "Interactions", "Reference Letters", "Supervisors", "Papers"]},
    "direction": {"rows": ["Open Questions", "Goals", "Areas"]},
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


class _Link:
    """One connection to the server, kept open between calls: opening one takes several trips over
    the internet, more than most calls. It reopens by itself after a pause or a dropped network, and
    then sends the call again if that is safe: a read, or a change with a `request_id` (the server
    writes that once, however often it arrives)."""
    IDLE = 75           # seconds: an older connection is probably gone (the computer slept, the network changed)
    TRIES = 3

    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        self.client = None
        self.owner: asyncio.Task | None = None
        self.stop: asyncio.Event | None = None
        self.used = 0.0
        self.running = 0
        self.address: tuple[str, str] = ("", "")

    async def _hold(self, url: str, token: str, ready: asyncio.Future, stop: asyncio.Event) -> None:
        """Owns the connection: the library wants it opened and closed by the same task."""
        import httpx2
        from mcp.client.client import Client
        from mcp.client.streamable_http import streamable_http_client
        try:
            async with httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {token}"}, follow_redirects=True,
                    timeout=httpx2.Timeout(300, connect=8), limits=httpx2.Limits(keepalive_expiry=self.IDLE)) as http:
                async with Client(streamable_http_client(url, http_client=http)) as client:
                    ready.set_result(client)
                    await stop.wait()
        except BaseException as err:
            if not ready.done():
                ready.set_exception(_leaf(err) if isinstance(_leaf(err), Exception) else ConnectionError(str(err)))
            elif isinstance(err, asyncio.CancelledError):
                raise
            # after that, the calls that were waiting get the error themselves

    async def _open(self):
        address = settings()
        if not all(address):
            raise ServerError("Not set up: add the server address and token to .env")
        async with self.lock:
            stale = time.monotonic() - self.used > self.IDLE and not self.running
            if self.client is None or self.owner is None or self.owner.done() or stale or address != self.address:
                self.close()
                ready: asyncio.Future = asyncio.get_running_loop().create_future()
                self.stop, self.address = asyncio.Event(), address
                self.owner = asyncio.create_task(self._hold(*address, ready, self.stop))
                self.client = await asyncio.wait_for(ready, 12)
            self.used = time.monotonic()
            return self.client, self.owner

    def close(self) -> None:
        if self.stop is not None:
            self.stop.set()
        self.client = self.owner = self.stop = None

    async def call_tool(self, tool: str, args: dict, tell=None):
        """tell: told (text) when the server doesn't answer and the call is sent again."""
        again = tool in READS or bool(args.get("request_id"))
        # A read that got no answer for this long is on a dead connection more often than still being
        # worked out, and asking again is cheap: the server goes on from what it had already read.
        # Applying a proposal that rewrites a long page takes a minute or two: Notion removes one line at a time.
        patience = 120 if tool == "apply" else 45 if args.get("request_id") else 25 if again else 300       # (an import takes minutes)
        for attempt in range(1, self.TRIES + 1):
            owner = None
            try:
                client, owner = await self._open()
                self.running += 1
                call = asyncio.create_task(client.call_tool(tool, args))
                try:
                    done, _ = await asyncio.wait({call, owner}, timeout=patience, return_when=asyncio.FIRST_COMPLETED)
                    if call not in done:
                        raise ConnectionError("The connection was lost" if done else "timed out")
                    return call.result()
                finally:
                    self.running -= 1
                    self.used = time.monotonic()
                    if not call.done():
                        call.cancel()
            except ServerError:
                raise
            except Exception as err:
                if owner is self.owner:                 # (another call may have reopened it already)
                    self.close()
                refused = "401" in str(_leaf(err)) or "403" in str(_leaf(err))
                if attempt == self.TRIES or refused or (owner is not None and not again):
                    raise
                if tell:
                    await tell(f"No answer yet, trying again ({attempt + 1} of {self.TRIES})…")
                await asyncio.sleep(0.4 * attempt)


READS = {"data", "change", "snapshot", "queue", "find", "get", "overview", "book_lookup", "book_suggestions", "movie_watchlist",
         "letterboxd_status", "habits_status"}
_links: WeakKeyDictionary = WeakKeyDictionary()


def _link() -> _Link:
    return _links.setdefault(asyncio.get_running_loop(), _Link())


async def _failed(err: BaseException) -> ServerError:
    """What to tell the user about a call that didn't get through."""
    leaf = _leaf(err)
    if isinstance(leaf, ServerError):
        return leaf
    hint = await _probe(*settings()) if getattr(leaf, "code", None) in (-32603, -32601) else ""
    return ServerError(hint or _short(leaf))


def _databases(spec: dict) -> list[str]:
    return [*spec.get("rows", []), *spec.get("dated", {}), *({q["database"] for q in spec.get("queries", {}).values()})]


RECENT = 900                # seconds: the server looks at Notion by itself more often than this
# What changes during a day is looked up in Notion on every update; for the rest the server's own look
# (every 3 minutes) is recent enough. Six requests fit in Notion's burst, so nothing has to wait.
LIVELY = {"Habits", "Habits Log", "Daily Check-In", "Movies", "Books", "Assistant Queue"}
PAGES_FOR = 3600            # a page's text is read again after this long


async def fetch_all(names: list[str] | None = None, specs: dict[str, dict] | None = None,
                    max_age: float | None = None, tell=None) -> dict[str, dict]:
    """Every bundle (or the ones named, or other `specs`): {bundle: {fetched_at, rows, pages, missing}}.
    All the databases come in one answer, without the ones that didn't change since the last time.
    Fetching everything looks at Notion now; a few bundles (after a change made here) take the
    server's copy, which already has the change. max_age: how many seconds behind Notion is fine
    (RECENT: the server answers at once from its copy). Raises ServerError."""
    wanted = {b: s for b, s in (specs or BUNDLES).items() if not names or b in names}
    saved = {b: load_cache(b) or {} for b in BUNDLES}
    have: dict[str, tuple[str, list]] = {}
    for bundle in saved.values():
        for name, mark in (bundle.get("hashes") or {}).items():
            if name in (bundle.get("rows") or {}):
                have[name] = (mark, bundle["rows"][name])
    databases = list(dict.fromkeys(n for s in wanted.values() for n in _databases(s)))
    link = _link()
    try:
        age = max_age if max_age is not None else 600 if names or specs else 5
        groups = [([n for n in databases if n in LIVELY], age), ([n for n in databases if n not in LIVELY], RECENT)]
        if age >= 600:
            groups = [(databases, age)]
        answers = await asyncio.gather(*[link.call_tool(
            "snapshot", {"databases": group, "known": {n: have[n][0] for n in group if n in have}, "max_age": old},
            tell if i == 0 else None) for i, (group, old) in enumerate(groups) if group])
        found: dict = {}
        for res in answers:
            text = "".join(getattr(c, "text", "") for c in res.content)
            if res.is_error:
                if "Unknown tool" in text:
                    return await _fetch_one_by_one(link, wanted)        # a server from before snapshot
                raise ServerError(text.strip().splitlines()[0][:160] if text.strip() else "Server error")
            found.update(json.loads(text))
        out = {b: {"fetched_at": time.time(), "rows": {}, "hashes": {}, "pages": {}, "missing": [], "problems": []}
               for b in wanted}

        async def page(bundle: str, title: str) -> None:
            old = ((saved.get(bundle) or {}).get("pages") or {}).get(title)
            read_at = saved[bundle].get("pages_at", 0) if old else 0
            if old and time.time() - read_at < PAGES_FOR:
                out[bundle]["pages"][title] = old
                out[bundle]["pages_at"] = read_at
                return
            out[bundle].setdefault("pages_at", time.time())
            data = await _call(link, {"item": title})
            if data is None:
                out[bundle]["missing"].append(title)
            else:
                out[bundle]["pages"][title] = data

        async def words(bundle: str, key: str, tool: str, args: dict) -> None:
            res = await link.call_tool(tool, args)
            if not res.is_error:
                out[bundle].setdefault("texts", {})[key] = "".join(getattr(c, "text", "") for c in res.content)
        await asyncio.gather(*[page(b, t) for b, s in wanted.items() for t in s.get("pages", [])],
                             *[words(b, k, *v) for b, s in wanted.items() for k, v in s.get("texts", {}).items()])
    except ValueError:
        raise ServerError("The server's answer was not JSON") from None
    except Exception as err:            # network, auth, protocol: say what happened, briefly
        raise await _failed(err) from None
    for bundle, spec in wanted.items():
        result = out[bundle]
        for name in _databases(spec):
            got = found.get(name) or {"missing": True}
            if got.get("missing"):
                result["missing"].append(name)
                continue
            if got.get("problem"):
                result["problems"].append(f"{name}: {got['problem']}")
                old = (saved.get(bundle) or {}).get("rows", {})
                if name in old:
                    result["rows"][name] = old[name]        # better yesterday's than none
                continue
            rows = have[name][1] if got.get("same") else got["rows"]
            if name in spec.get("dated", {}):
                prop = spec["dated"][name]
                rows = sorted(rows, key=lambda r: ((r.get("properties", {}).get(prop) or {}).get("start") or ""))
            for key, query in spec.get("queries", {}).items():
                if query["database"] == name:
                    status = query["where"]["Status"]
                    result["rows"][key] = [r for r in rows if r["properties"].get("Status") == status]
            if not spec.get("queries"):
                result["rows"][name], result["hashes"][name] = rows, got["hash"]
    return out


def changed_here(saved: dict, database: str) -> None:
    """The app wrote into its own copy of a database: ask for it whole next time."""
    (saved.get("hashes") or {}).pop(database, None)


async def _fetch_one_by_one(client, wanted: dict[str, dict]) -> dict[str, dict]:
    """The same bundles from a server without `snapshot`: one request per database."""
    out: dict[str, dict] = {}
    for bundle, spec in wanted.items():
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
    return out


async def _write(tool: str, args: dict, refused: str) -> str:
    """One call to a writing tool. Returns the server's message; raises ServerError."""
    try:
        res = await _link().call_tool(tool, args)
    except Exception as err:
        raise await _failed(err) from None
    text = "".join(getattr(c, "text", "") for c in res.content).strip()
    if res.is_error:
        if "Unknown tool" in text:
            raise ServerError(f"The server has no `{tool}` yet: update it (git pull on main) and restart it")
        first = text.splitlines()[0] if text else refused
        raise ServerError(first.removeprefix("Error executing tool " + tool + ": ")[:200])
    return text


def _id() -> dict:
    """Names one click: if the connection drops and it's sent again, the server writes it once."""
    return {"request_id": uuid.uuid4().hex}


async def log_habit(habit: str, day: str = "now", notes: str = "") -> str:
    """Log a habit through the server's log_habit. It's the user's own tick, so the server
    writes it at once (source "me"), not as a proposal. day: "now" or YYYY-MM-DD."""
    args = {"habit": habit, "date": day, "source": "me",
            "reason": "Ticked in the app" if day == "now" else f"Added in the app for {day}", **_id()}
    if notes.strip():
        args["notes"] = notes.strip()
    return await _write("log_habit", args, "The server refused the log")


async def unlog_habit(habit: str, day: str) -> str:
    """Un-tick a day: the server moves that habit's log for the day to Notion's trash
    (restorable there for 30 days). day: YYYY-MM-DD."""
    return await _write("unlog_habit", {"habit": habit, "date": day, "source": "me",
                                        "reason": "Un-ticked in the app", **_id()}, "The server refused to remove the log")


async def set_logged(day: str, logged: bool) -> str:
    """Tick or un-tick "this day is logged" (Log Complete). day: YYYY-MM-DD."""
    return await _write("set_logged", {"days": day, "logged": logged, "source": "me", **_id()}, "The server refused to mark the day")


async def set_app_category(app: str, category: str) -> str:
    """Which category an app's screen time counts as, from now on and for the days behind."""
    return await _write("set_app_category", {"app": app, "category": category, **_id()}, "The server refused the category")


async def save_day_types(day: str, kinds: list[str]) -> None:
    """What kind of day it was (Day type). Saying it marks the day as logged, which also makes the
    day's row when there's none; the row is named after its day."""
    if kinds:
        await set_logged(day, True)
    await save_changes([{"operation": "UPDATE", "database": "Daily Check-In", "item": day,
                         "properties": {"Day type": kinds}}], f"Day type set in the app for {day}")


async def log_checkin(day: str, fields: dict) -> str:
    """Write a day's Daily Check-In through the server's log_checkin (only the fields given).
    It's the user's own entry, so the server writes it at once (source "me"). day: YYYY-MM-DD."""
    args = {"date": day, "source": "me", "reason": f"Check-in entered in the app for {day}", **_id(),
            **{k: v for k, v in fields.items() if v is not None}}
    return await _write("log_checkin", args, "The server refused the check-in")


async def change(n: int) -> dict:
    """One waiting change as the page it's about, before and after."""
    return await _read_json("change", {"id": n}, "The server couldn't show it")


async def approve(ids: list[int], confirmed: bool = False) -> str:
    """Approve Assistant Queue rows. The user clicked Approve on exactly what the preview showed."""
    args = {"ids": ids, "approved_by": "Approved in the Personal Agent app, after reading the preview", **_id()}
    if confirmed:
        args["confirmed"] = True
    return await _write("approve", args, "The server refused to approve")


async def apply(ids: list[int]) -> str:
    """Carry out approved Assistant Queue rows."""
    return await _write("apply", {"ids": ids, **_id()}, "The server couldn't apply it")


async def reject(ids: list[int], reason: str = "") -> str:
    """Decline Assistant Queue rows: nothing is written."""
    return await _write("reject", {"ids": ids, "reason": reason or "Declined in the Personal Agent app"},
                        "The server refused to decline")


async def fetch_item(item: str) -> dict | None:
    """One page with its content (the `data` tool's item=...). Raises ServerError."""
    try:
        return await _call(_link(), {"item": item})
    except Exception as err:
        raise await _failed(err) from None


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


def _the_long_way(err: ServerError) -> bool:
    """A server without the one-step save, or a change it only takes as an approved proposal."""
    return "has no `save" in str(err) or "propose it" in str(err)


async def save_book(**fields) -> str:
    """Your own change to Books, from this app: proposed, then approved and applied at once,
    because you pressed Save on exactly what the window showed. Returns the server's words."""
    args = {k: v for k, v in fields.items() if v not in (None, "")}
    try:
        return await _write("save_book", {**args, **_id()}, "The server refused the book")
    except ServerError as err:
        if not _the_long_way(err):
            raise
    text = await _write("propose_book", args, "The server refused the book")
    ids = queue_ids(text)
    if not ids:
        return text.strip()                       # "Nothing to change: …"
    await approve(ids)
    return await apply(ids)


async def save_changes(changes: list[dict], reason: str, confirmed: bool = False) -> str:
    """Your own change from a form of this app: proposed, approved and applied at once, because
    you pressed Save on exactly what the form showed. `confirmed`: it closes or moves a goal or a
    decision, and the form said so."""
    try:
        return await _write("save", {"changes": changes, "reason": reason, **_id()}, "The server refused it")
    except ServerError as err:
        if not _the_long_way(err):
            raise
    text = await _write("propose", {"changes": changes, "reason": reason, "source": "me"}, "The server refused it")
    ids = queue_ids(text)
    if not ids:
        raise ServerError(text.strip()[:300] or "The server refused it")
    await approve(ids, confirmed)
    done = await apply(ids)
    failed = re.search(r"^#\d+ FAILED: (.+)$", done, re.M)
    if failed:
        raise ServerError(failed.group(1)[:300])
    return done


async def write_page(item: str, database: str, content: str, was: str) -> str:
    """The text of an item's page in Notion, as you edited it. `was`: the text you started from."""
    return await _write("write_page", {"item": item, "database": database, "content": content, "was": was, "source": "me", **_id()},
                        "The server refused it")


async def remove_place(item: str, is_country: bool) -> str:
    """Your own removal: the server moves the place to Notion's trash (restorable for 30 days)."""
    return await _write("remove_place", {"place": item, "database": "Countries" if is_country else "Cities",
                                         "source": "me", **_id()}, "The server refused to remove it")


async def remove_opportunity(item: str) -> str:
    """Your own removal: the server moves it to Notion's trash (restorable for 30 days)."""
    return await _write("remove_opportunity", {"item": item, "source": "me", **_id()}, "The server refused to delete it")


async def remove_paper(item: str) -> str:
    """Your own removal: the server moves it to Notion's trash (restorable for 30 days)."""
    return await _write("remove_paper", {"item": item, "source": "me", **_id()}, "The server refused to delete it")


async def remove_item(item: str, database: str) -> str:
    """Your own removal: the server moves it to Notion's trash (restorable for 30 days)."""
    return await _write("remove_item", {"item": item, "database": database, "source": "me", **_id()}, "The server refused to delete it")


def drop_row(database: str, item: str, bundle: str) -> None:
    """Something that was just deleted in the app, out of the saved data."""
    saved = load_cache(bundle) or {}
    found = (saved.get("rows") or {}).get(database)
    if found:
        saved["rows"][database] = [r for r in found if item not in (r.get("page_id"), r.get("id"))]
        changed_here(saved, database)
        save_cache(bundle, saved)


async def refresh_places() -> None:
    """Only what a change to a place touches, into the saved hobbies data (quicker than all of it)."""
    got = (await fetch_all(specs={"places": {"rows": ["Countries", "Cities", "Experiences"]}}))["places"]
    saved = load_cache("hobbies")
    if saved:
        saved.setdefault("rows", {}).update(got["rows"])
        saved.setdefault("hashes", {}).update(got.get("hashes") or {})
        save_cache("hobbies", saved)


def patch_row(database: str, item: str, values: dict, bundle: str = "hobbies") -> None:
    """A change that was just made in the app, into the saved data."""
    saved = load_cache(bundle) or {}
    for row in (saved.get("rows") or {}).get(database, []):
        if item in (row.get("page_id"), row.get("id")):
            row.setdefault("properties", {}).update(values)
            changed_here(saved, database)
            save_cache(bundle, saved)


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
    if text == "timed out":
        return "The server didn't answer in time"
    for hint in ("ConnectError", "ReadError", "WriteError", "RemoteProtocol", "Name or service", "nodename", "timed out", "Timeout",
                 "connection was lost", "Connection closed"):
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
