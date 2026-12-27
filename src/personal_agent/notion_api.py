"""Thin Notion REST client: auth, pagination, rate limiting, retries.

Knows nothing about the personal-agent data model; see `registry.py` for that.
Uses the 2025-09-03 API, where a database holds one or more data sources.
"""
from __future__ import annotations

import copy
import logging
import threading
import time
from typing import Any, Iterator

import httpx

API_URL = "https://api.notion.com/v1"
API_VERSION = "2025-09-03"

logging.getLogger("httpx").setLevel(logging.WARNING)   # one log line per request is noise


class NotionError(RuntimeError):
    def __init__(self, status: int, code: str, message: str, path: str):
        super().__init__(f"Notion {status} {code} on {path}: {message}")
        self.status, self.code = status, code


class Throttle:
    """Notion allows about 3 requests a second on average, and short bursts. A click's few requests
    go through as a burst; background work (`low`) waits while the user's requests are waiting and
    never uses the burst up."""

    def __init__(self, per_second: float = 3.0, burst: int = 6):
        self.rate, self.burst = per_second, float(burst)
        self.tokens, self.at = float(burst), time.monotonic()
        self.lock = threading.Lock()
        self.waiting = 0                # the user's requests waiting now
        self.count = 0

    def take(self, low: bool = False) -> None:
        if not low:
            with self.lock:
                self.waiting += 1
        try:
            while True:
                with self.lock:
                    now = time.monotonic()
                    self.tokens = min(self.burst, self.tokens + (now - self.at) * self.rate)
                    self.at = now
                    need = self.burst / 2 + 1 if low else 1.0
                    if self.tokens >= need and not (low and self.waiting):
                        self.tokens -= 1
                        self.count += 1
                        return
                    pause = max((need - self.tokens) / self.rate, 0.05)
                time.sleep(min(pause, 0.5))
        finally:
            if not low:
                with self.lock:
                    self.waiting -= 1


class NotionAPI:
    is_low = False

    def __init__(self, token: str, *, requests_per_second: float = 3.0, timeout: float = 30.0):
        self._client = httpx.Client(
            base_url=API_URL,
            timeout=httpx.Timeout(timeout, connect=10.0),
            headers={
                "Authorization": f"Bearer {token}",
                "Notion-Version": API_VERSION,
                "Content-Type": "application/json",
            },
        )
        self._throttle = Throttle(requests_per_second)
        self.watchers: list = []        # told every page we create, change or remove (rows.py)

    @property
    def request_count(self) -> int:
        return self._throttle.count

    @property
    def low(self) -> "NotionAPI":
        """The same client for background work: it gives way to the user's requests."""
        view = copy.copy(self)
        view.is_low = True
        return view

    def _tell(self, page: dict) -> dict:
        for watch in self.watchers:
            watch(page)
        return page

    # -- core -------------------------------------------------------------
    def request(self, method: str, path: str, *, json: dict | None = None,
                params: dict | None = None, retries: int = 4, retry_server_errors: bool = True) -> dict:
        """`retry_server_errors=False` for requests that must not run twice (creating a page)."""
        for attempt in range(retries + 1):
            self._throttle.take(self.is_low)
            try:
                resp = self._client.request(method, path, json=json, params=params)
            except httpx.TransportError as err:        # a dropped or slow connection: again, if it can't run twice
                unsent = isinstance(err, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout))
                if attempt < retries and (unsent or retry_server_errors):
                    time.sleep(min(0.5 * 2 ** attempt, 4))
                    continue
                raise NotionError(0, "network", f"couldn't reach Notion ({type(err).__name__})", path) from err
            if resp.status_code in (409, 429) or (resp.status_code >= 500 and retry_server_errors):
                if attempt < retries:
                    time.sleep(float(resp.headers.get("Retry-After", 2 ** attempt)))
                    continue
            if resp.status_code >= 400:
                body = resp.json() if resp.content else {}
                raise NotionError(resp.status_code, body.get("code", ""), body.get("message", resp.text), path)
            return resp.json()
        raise AssertionError("unreachable")

    def paginate(self, method: str, path: str, *, json: dict | None = None,
                 params: dict | None = None, limit: int | None = None) -> Iterator[dict]:
        """Yield results across pages, stopping after `limit` items if given."""
        cursor, seen = None, 0
        while True:
            page_params = dict(params or {})
            page_body = dict(json or {}) if method == "POST" else None
            size = min(100, limit - seen) if limit else 100
            if method == "POST":
                page_body["page_size"] = size
                if cursor:
                    page_body["start_cursor"] = cursor
            else:
                page_params["page_size"] = size
                if cursor:
                    page_params["start_cursor"] = cursor
            data = self.request(method, path, json=page_body, params=page_params)
            for item in data.get("results", []):
                yield item
                seen += 1
                if limit and seen >= limit:
                    return
            if not data.get("has_more"):
                return
            cursor = data.get("next_cursor")

    # -- endpoints ----------------------------------------------------------
    def block_children(self, block_id: str) -> list[dict]:
        return list(self.paginate("GET", f"/blocks/{block_id}/children"))

    def page(self, page_id: str) -> dict:
        return self.request("GET", f"/pages/{page_id}")

    def database(self, database_id: str) -> dict:
        return self.request("GET", f"/databases/{database_id}")

    def data_source(self, data_source_id: str) -> dict:
        return self.request("GET", f"/data_sources/{data_source_id}")

    def create_page(self, data_source_id: str, properties: dict, children: list[dict] | None = None) -> dict:
        """Create a row, with its first 100 content blocks (append the rest with `append_blocks`).
        A 5xx is not retried: the page may exist already, and a retry would duplicate it."""
        body: dict[str, Any] = {"parent": {"type": "data_source_id", "data_source_id": data_source_id},
                                "properties": properties}
        if children:
            body["children"] = children[:100]
        return self._tell(self.request("POST", "/pages", json=body, retry_server_errors=False))

    def append_blocks(self, block_id: str, children: list[dict]) -> None:
        """Add blocks at the end of a page or block, 100 per request. Not retried on a 5xx (could duplicate)."""
        for i in range(0, len(children), 100):
            self.request("PATCH", f"/blocks/{block_id}/children", json={"children": children[i:i + 100]},
                         retry_server_errors=False)

    def insert_blocks(self, page_id: str, children: list[dict], after: str = "") -> list[str]:
        """Add blocks after one of the page's blocks, or at its start. Returns their IDs. Not retried on a
        5xx (could duplicate)."""
        ids: list[str] = []
        for i in range(0, len(children), 100):
            where = {"type": "after_block", "after_block": {"id": after}} if after else {"type": "start"}
            made = self.request("PATCH", f"/blocks/{page_id}/children", json={"children": children[i:i + 100], "position": where},
                                retry_server_errors=False)
            new = [b["id"] for b in (made or {}).get("results", [])][:len(children[i:i + 100])]
            ids += new
            after = new[-1] if new else after
        return ids

    def delete_block(self, block_id: str) -> None:
        """To Notion's trash."""
        self.request("DELETE", f"/blocks/{block_id}")

    def update_block(self, block_id: str, content: dict) -> dict:
        return self.request("PATCH", f"/blocks/{block_id}", json=content)

    def update_page(self, page_id: str, properties: dict) -> dict:
        return self._tell(self.request("PATCH", f"/pages/{page_id}", json={"properties": properties}))

    def trash_page(self, page_id: str) -> dict:
        """Move a page to Notion's trash (the user can restore it there for 30 days)."""
        return self._tell(self.request("PATCH", f"/pages/{page_id}", json={"in_trash": True}))

    def query(self, data_source_id: str, *, filter: dict | None = None,
              sorts: list | None = None, limit: int | None = None) -> list[dict]:
        body: dict[str, Any] = {}
        if filter:
            body["filter"] = filter
        if sorts:
            body["sorts"] = sorts
        return list(self.paginate("POST", f"/data_sources/{data_source_id}/query", json=body, limit=limit))


def plain_text(rich: list[dict] | None) -> str:
    """Concatenate a Notion rich-text array into plain text."""
    return "".join(part.get("plain_text", "") for part in rich or []).strip()
