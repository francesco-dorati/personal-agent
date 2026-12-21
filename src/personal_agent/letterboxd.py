"""Letterboxd → Movies: read your public Letterboxd diary (its RSS feed) and propose the
films it has that your Movies database lacks or has differently. It only proposes: every
change waits in the Assistant Queue for your approval, like anything the assistant suggests.

    sync("francwscodorati")      → a batch of CREATE / UPDATE proposals for Movies, or "nothing new"

What is proposed, per film (one Movies row per film; a rewatch counts as the latest watch):
  - a film not in Movies              → CREATE with Name, Rating, Last Watched, Comment (the review)
  - a film in Movies (matched by name) → UPDATE of what differs: Rating, Last Watched when the
    diary has a later date (or Movies has none), Comment when Movies has none, Name when
    Letterboxd spells it differently ("The Odissey" → "The Odyssey")
Each diary entry is proposed once: the batch's reason lists the entries it covers
(`[letterboxd: <entry>@<rating>, ...]`), and entries already in any Letterboxd batch
(approved, applied or declined) are skipped. A new rating on Letterboxd is a new entry.

The feed holds your latest diary entries (Letterboxd keeps the recent ones there); only diary
entries are read, not lists. The username comes from the call or LETTERBOXD_USER.
"""
from __future__ import annotations

import difflib
import html
import os
import re
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import proposals
from .query import QueryError, resolve_database
from .registry import Database
from .values import decode
from .workspace import Workspace

FEED = "https://letterboxd.com/{user}/rss/"
PROPOSED_BY = "letterboxd"
MARK = re.compile(r"\[letterboxd: ([^\]]*)\]")
USER_OK = re.compile(r"^[A-Za-z0-9_]{1,40}$")


# -- the feed ----------------------------------------------------------------------------------
def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _review(description: str) -> str:
    """The review text from an item's description (its paragraphs joined, minus the poster and
    the 'Watched on …' line)."""
    paras = re.findall(r"<p>(.*?)</p>", description or "", re.S)
    out = []
    for p in paras:
        text = html.unescape(re.sub(r"<[^>]+>", "", p)).strip()
        if not text or re.match(r"^(Watched|Rewatched) on ", text) or "This review may contain spoilers" in text:
            continue
        out.append(text)
    return " ".join(out)                     # one line: queue rows keep values on one line


def parse(xml_text: str) -> list[dict]:
    """Diary entries in the feed: {key, title, year, date, rating, rewatch, review, link, tmdb}."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as err:
        raise QueryError(f"The Letterboxd feed could not be read ({err}).") from None
    entries = []
    for item in root.iter("item"):
        f = {_local(child.tag): (child.text or "").strip() for child in item}
        guid = f.get("guid", "")
        if not f.get("watchedDate") or not f.get("filmTitle") or "-list-" in guid:
            continue                                    # lists and anything that isn't a diary entry
        try:
            rating = float(f["memberRating"]) if f.get("memberRating") else None
        except ValueError:
            rating = None
        entries.append({"key": guid or f.get("link", ""), "title": f["filmTitle"], "year": f.get("filmYear", ""),
                        "date": f["watchedDate"][:10], "rating": rating,
                        "rewatch": f.get("rewatch", "").lower() == "yes", "review": _review(f.get("description", "")),
                        "link": f.get("link", ""), "tmdb": f.get("movieId", "")})
    return entries


def fetch(user: str) -> str:
    request = urllib.request.Request(FEED.format(user=user), headers={"User-Agent": "personal-agent (Letterboxd sync)"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.read(5_000_000).decode("utf-8", "replace")
    except OSError as err:
        raise QueryError(f"Couldn't read the Letterboxd feed for '{user}' ({err}). Is the profile public?") from None


# -- matching ----------------------------------------------------------------------------------
def _key(title: str) -> str:
    text = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"^(the|a|an)\s+", "", text.strip())
    return re.sub(r"[^a-z0-9]", "", text)


def _match(title: str, rows: list[dict]) -> dict | None:
    key = _key(title)
    exact = [r for r in rows if _key(r["name"]) == key]
    if exact:
        return exact[0]
    scored = sorted(((difflib.SequenceMatcher(None, key, _key(r["name"])).ratio(), i) for i, r in enumerate(rows)),
                    reverse=True)
    if scored and scored[0][0] >= 0.85 and len(key) >= 4:
        return rows[scored[0][1]]
    return None


def _prop(db: Database, *names: str) -> str | None:
    wanted = {re.sub(r"[^a-z]", "", n.lower()) for n in names}
    return next((p.name for p in db.properties if re.sub(r"[^a-z]", "", p.name.lower()) in wanted), None)


def _rating_text(rating: float | None) -> str:
    return "" if rating is None else f"{rating:g}"


# -- the sync ----------------------------------------------------------------------------------
def _configured_user() -> str:
    """LETTERBOXD_USER from the environment, else from the server's .env file."""
    if os.environ.get("LETTERBOXD_USER"):
        return os.environ["LETTERBOXD_USER"]
    from .config import REPO_ROOT, _read_env_file
    path = Path(os.environ.get("PERSONAL_AGENT_ENV", REPO_ROOT / ".env"))
    return _read_env_file(path).get("LETTERBOXD_USER", "")


def sync(ws: Workspace, user: str | None = None, dry_run: bool = False,
         fetcher: Callable[[str], str] | None = None) -> str:
    """Propose the Movies changes your Letterboxd diary implies (nothing is written)."""
    user = (user or _configured_user()).strip().strip("/")
    user = re.sub(r"^https?://(www\.)?letterboxd\.com/", "", user).split("/")[0]
    if not user:
        raise QueryError("No Letterboxd username: pass `user`, or set LETTERBOXD_USER in the server's .env.")
    if not USER_OK.match(user):
        raise QueryError(f"'{user}' doesn't look like a Letterboxd username.")
    entries = parse((fetcher or fetch)(user))
    if not entries:
        return f"Letterboxd: no diary entries in {user}'s feed."

    reg = ws.registry()
    movies = resolve_database(reg, "Movies")
    title_p = next((p.name for p in movies.properties if p.type == "title"), "Name")
    rating_p = _prop(movies, "Rating")
    date_p = _prop(movies, "Last Watched", "Watched", "Date")
    comment_p = _prop(movies, "Comment", "Review", "Notes")
    if not date_p:
        raise QueryError("Movies has no 'Last Watched' (date) property to put the diary date in.")

    # entries already proposed in an earlier Letterboxd batch (any status)
    qdb = proposals._queue_db(ws)
    seen: set[str] = set()
    for row in ws.api.query(qdb.data_source_id,
                            filter={"property": "Proposed By", "rich_text": {"equals": PROPOSED_BY}}, limit=500):
        reason = decode(row["properties"].get("Reason / Evidence", {"type": "rich_text", "rich_text": []})) or ""
        for found in MARK.findall(reason):
            seen.update(k.strip() for k in found.split(",") if k.strip())

    rows = []
    for page in ws.api.query(movies.data_source_id, limit=1000):
        props = page["properties"]
        get = lambda name: decode(props[name]) if name and name in props else None   # noqa: E731
        when = get(date_p)
        rows.append({"id": page["id"], "name": get(title_p) or "", "rating": get(rating_p),
                     "date": (when or {}).get("start", "")[:10] if isinstance(when, dict) else "",
                     "comment": get(comment_p) or ""})

    fresh = [e for e in entries if f"{e['key']}@{_rating_text(e['rating'])}" not in seen]
    if not fresh:
        return f"Letterboxd: nothing new in {user}'s diary ({len(entries)} entries, all proposed before)."

    # one change per film: the latest diary entry decides the date and the rating
    films: dict[str, list[dict]] = {}
    for e in sorted(fresh, key=lambda e: e["date"]):
        films.setdefault(e["tmdb"] or f"{_key(e['title'])}-{e['year']}", []).append(e)
    changes, covered, lines = [], [], []
    for group in films.values():
        last = group[-1]
        rating = next((e["rating"] for e in reversed(group) if e["rating"] is not None), None)
        review = next((e["review"] for e in reversed(group) if e["review"]), "")
        row = _match(last["title"], rows)
        props: dict[str, Any] = {}
        if row is None:
            props[title_p] = last["title"]
            props[date_p] = last["date"]
            if rating_p and rating is not None:
                props[rating_p] = rating
            if comment_p and review:
                props[comment_p] = review
            changes.append({"operation": "CREATE", "database": movies.name, "properties": props})
            lines.append(f"- {last['title']} ({last['year']}): new, watched {last['date']}"
                         + (f", {_rating_text(rating)}★" if rating is not None else ""))
        else:
            if row["name"] != last["title"] and row["name"].lower() != last["title"].lower():
                props[title_p] = last["title"]
            if rating_p and rating is not None and row["rating"] != rating:
                props[rating_p] = rating
            if not row["date"] or last["date"] > row["date"]:
                props[date_p] = last["date"]
            if comment_p and review and not row["comment"]:
                props[comment_p] = review
            if props:
                changes.append({"operation": "UPDATE", "database": movies.name, "item": row["id"],
                                "properties": props})
                lines.append(f"- {row['name']}: " + ", ".join(sorted(props)))
        covered += [f"{e['key']}@{_rating_text(e['rating'])}" for e in group]

    if not changes:
        return f"Letterboxd: Movies already matches {user}'s diary ({len(fresh)} new entries, nothing to change)."
    reason = (f"From your Letterboxd diary (letterboxd.com/{user}): {len(changes)} film(s) to add or update.\n"
              + "\n".join(lines) + f"\n[letterboxd: {', '.join(covered)}]")
    return proposals.propose(ws, changes, reason, source="import", proposed_by=PROPOSED_BY, dry_run=dry_run)
