"""A live copy of the databases' rows, so a click never waits for a re-read of everything.

- The first read of a database loads it whole; after that only the rows edited since the last look
  are asked for (one request).
- Every page this server creates, changes or removes updates the copy at once, from Notion's own
  answer. That matters beyond speed: Notion's *search* lags behind its writes, sometimes by many
  seconds, so asking it for a row just written can say it doesn't exist.
- Rows removed or restored directly in Notion are noticed by an occasional whole reload.
- `keep` (the running server) looks for changes every few minutes, so opening an app finds the copy
  recent, and saves it to disk, so a restart doesn't read everything again.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable

from .values import norm_id

FULL_SECONDS = 15 * 60         # a big database is reloaded whole this often (in the background)
SMALL = 100                    # up to this many rows, a whole reload is one request anyway
OVERLAP = dt.timedelta(minutes=5)   # look back further than the last look: the search lags
KEEP_SECONDS = 3 * 60          # `keep` looks this often …
KEEP_FOR = 7 * 24 * 3600       # … at the databases someone asked for in the last week
TRUST_OWN = 120                # seconds in which our own write beats what the search says


class _Copy:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.pages: dict[str, dict] = {}
        self.looked = 0.0       # when the last look started (time.time())
        self.whole = 0.0        # when it was last loaded whole
        self.reloading = False
        self.asked = 0.0        # when a user's request last read it


log = logging.getLogger("personal_agent.rows")


class Rows:
    def __init__(self, api: Any, file: Path | None = None):
        self.api = api
        self.file = Path(file) if file else None
        self._changed = False
        self.listeners: list[Callable[[str, str, dict | None], None]] = []      # (data source, page id, page or None)
        self._copies: dict[str, _Copy] = {}
        self._own: dict[str, tuple[float, str, dict | None]] = {}   # page id → (when, data source, page; None = removed)
        self._guard = threading.Lock()
        if hasattr(api, "watchers"):
            api.watchers.append(self._written)
        self._load()

    # -- on disk ----------------------------------------------------------------------
    def _load(self) -> None:
        if not self.file or not self.file.exists():
            return
        try:
            for ds, kept in json.loads(self.file.read_text()).items():
                copy = _Copy()
                copy.looked, copy.whole, copy.asked = kept["looked"], kept["whole"], kept["asked"]
                copy.pages = {norm_id(p["id"]): p for p in kept["pages"]}
                self._copies[ds] = copy
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self._copies = {}                           # a damaged file: read Notion as if there were none

    def save(self) -> None:
        if not self.file or not self._changed:
            return
        with self._guard:
            self._changed = False
            kept = {ds: {"looked": c.looked, "whole": c.whole, "asked": c.asked, "pages": list(c.pages.values())}
                    for ds, c in self._copies.items() if c.whole}
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            tmp = Path(str(self.file) + ".tmp")
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
                json.dump(kept, f, ensure_ascii=False)
            tmp.replace(self.file)
        except OSError as err:
            log.warning("the copy of Notion couldn't be saved: %s", err)

    def keep(self, stop: threading.Event | None = None) -> None:
        """Runs beside the server: look for changes in the databases in use, at low priority, and save."""
        stop = stop or threading.Event()
        while True:
            self.look_around()
            if stop.wait(KEEP_SECONDS):
                return

    def look_around(self) -> None:
        now = time.time()
        for ds in [ds for ds, c in list(self._copies.items()) if now - c.asked < KEEP_FOR]:
            try:
                self.all(ds, KEEP_SECONDS / 2, low=True)
            except Exception as err:                     # noqa: BLE001  (Notion or the network: next time)
                log.info("background look failed: %s", err)
        self.save()

    # -- our own writes ---------------------------------------------------------------
    def _written(self, page: dict) -> None:
        """Notion's answer to a page we created, changed or put in the trash."""
        ds = norm_id((page.get("parent") or {}).get("data_source_id") or "")
        if not ds or not page.get("id"):
            return
        pid = norm_id(page["id"])
        kept = None if page.get("in_trash") or page.get("archived") else page
        now = time.time()
        with self._guard:
            self._own = {k: v for k, v in self._own.items() if now - v[0] < TRUST_OWN}
            self._own[pid] = (now, ds, kept)
            copy = self._copies.get(ds)
            if copy:
                if kept is None:
                    copy.pages.pop(pid, None)
                else:
                    copy.pages[pid] = kept
                self._changed = True
        for tell in self.listeners:
            tell(ds, pid, kept)

    def _merge(self, copy: _Copy, ds: str, found: list[dict], whole: bool) -> None:
        now = time.time()
        with self._guard:
            pages = {} if whole else dict(copy.pages)
            for page in found:
                pages[norm_id(page["id"])] = page
            for pid, (when, source, page) in self._own.items():
                if source != ds or now - when >= TRUST_OWN:
                    continue
                if page is None:
                    pages.pop(pid, None)
                elif pid not in pages or (pages[pid].get("last_edited_time") or "") <= (page.get("last_edited_time") or ""):
                    pages[pid] = page
            if pages != copy.pages:
                self._changed = True
            copy.pages = pages

    # -- reading ----------------------------------------------------------------------
    def all(self, ds: str, max_age: float = 60, low: bool = False) -> list[dict]:
        """Every row, at most `max_age` seconds behind Notion (our own writes: never behind).
        `low`: background work, which lets the user's own requests go first."""
        ds = norm_id(ds)
        with self._guard:
            copy = self._copies.setdefault(ds, _Copy())
        api = getattr(self.api, "low", self.api) if low else self.api
        if not low:
            copy.asked = time.time()
        old = not copy.whole or time.time() - copy.looked > max_age
        if old and low:                                 # without the lock: a user's request never waits for this one
            self._look(api, copy, ds)
        elif old:
            with copy.lock:                             # several callers: one asks, the others use its answer
                if not copy.whole or time.time() - copy.looked > max_age:
                    self._look(api, copy, ds)
        if len(copy.pages) > SMALL and time.time() - copy.whole > FULL_SECONDS:
            self._reload_later(copy, ds)
        return list(copy.pages.values())

    def _look(self, api: Any, copy: _Copy, ds: str) -> None:
        started = time.time()
        if not copy.whole or len(copy.pages) < SMALL:
            self._merge(copy, ds, api.query(ds), whole=True)
            copy.whole = max(copy.whole, started)
        else:
            since = dt.datetime.fromtimestamp(copy.looked, dt.timezone.utc) - OVERLAP
            edited = api.query(ds, filter={"timestamp": "last_edited_time", "last_edited_time": {
                "on_or_after": since.strftime("%Y-%m-%dT%H:%M:00.000Z")}})
            self._merge(copy, ds, edited, whole=False)
        copy.looked = max(copy.looked, started)

    def _reload_later(self, copy: _Copy, ds: str) -> None:
        with self._guard:
            if copy.reloading:
                return
            copy.reloading = True

        def run() -> None:
            try:
                started = time.time()
                self._merge(copy, ds, getattr(self.api, "low", self.api).query(ds), whole=True)
                copy.whole = started
            except Exception:                            # noqa: BLE001  (keep the copy there is)
                pass
            finally:
                copy.reloading = False
        threading.Thread(target=run, daemon=True).start()


def rows_of(ws: Any, db: Any, max_age: float = 60) -> list[dict]:
    """A database's rows from the live copy."""
    return ws.rows.all(db.data_source_id, max_age)


def row_of(ws: Any, db: Any, page_id: str, max_age: float = 600) -> dict:
    """One row: from the live copy, or from Notion if it isn't there."""
    pid = norm_id(page_id)
    return next((p for p in rows_of(ws, db, max_age) if norm_id(p["id"]) == pid), None) or ws.api.page(pid)
