"""Run a click once, even if it arrives twice.

An app that loses the connection after pressing Save can't tell whether it worked. It sends the
same request again with the same `request_id`, and gets the first one's answer instead of a second
write (or waits for it, if it's still running). Answers are kept for ten minutes, in memory."""
from __future__ import annotations

import threading
import time
from typing import Callable

from .query import QueryError

KEEP = 600
_lock = threading.Lock()
_calls: dict[str, dict] = {}


def once(request_id: str | None, work: Callable[[], str]) -> str:
    if not request_id:
        return work()
    with _lock:
        now = time.time()
        for key in [k for k, c in _calls.items() if now - c["at"] > KEEP]:
            del _calls[key]
        call = _calls.get(request_id)
        first = call is None
        if first:
            call = _calls[request_id] = {"at": now, "done": threading.Event(), "answer": None}
    if not first:
        call["done"].wait(120)
        if call["answer"] is not None:
            return call["answer"]
        if call["done"].is_set():                       # the first try failed
            return once(request_id, work)
        raise QueryError("This change is still being saved. Look again in a moment.")
    try:
        call["answer"] = work()
        return call["answer"]
    except BaseException:
        with _lock:
            _calls.pop(request_id, None)                # it failed: trying again is a new try
        raise
    finally:
        call["done"].set()
