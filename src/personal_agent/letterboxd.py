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

It also keeps each film's First Watched and Times Watched (diary entries for it; more than one
is a rewatch), and for a first watch proposes a log of your film habit ("Watch a new movie",
or LETTERBOXD_HABIT) on that day, unless that day already has one.

With a TMDB key (TMDB_API_KEY in .env: the v3 API key or the v4 read access token), each film
also gets what Movies has room for, filled only where it's empty: Year, Director, Country,
Runtime, Genres, Original Language and Poster (new select options are created as needed).
Films in Movies that aren't in the diary are looked up on TMDB by name and year; those
proposals say so, so you can check the match. Data from TMDB (themoviedb.org).

The feed holds your latest diary entries (Letterboxd keeps the recent ones there); only diary
entries are read, not lists. The username comes from the call or LETTERBOXD_USER.
"""
from __future__ import annotations

import csv
import difflib
import io
import html
import json
import os
import re
import unicodedata
import urllib.error
import urllib.parse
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
TMDB = "https://api.themoviedb.org/3"
POSTER = "https://image.tmdb.org/t/p/w500"
# Movies property → candidate names in the database
HABIT_WORDS = re.compile(r"movie|film|cinema", re.I)
FIELDS = {"year": ("Year",), "director": ("Director", "Directors"), "country": ("Country", "Countries"),
          "runtime": ("Runtime", "Duration"), "genres": ("Genres", "Genre"),
          "language": ("Original Language", "Language"), "poster": ("Poster",)}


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
        poster = re.search(r'<img src="([^"]+)"', f.get("description", ""))
        entries.append({"key": guid or f.get("link", ""), "title": f["filmTitle"], "year": f.get("filmYear", ""),
                        "poster": poster.group(1) if poster else "",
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


def parse_export(diary_csv: str, reviews_csv: str | None = None) -> list[dict]:
    """Diary entries from Letterboxd's data export (diary.csv, and reviews.csv for the reviews).
    The export has no TMDB ids: films are found on TMDB by name and year."""
    def rows(text: str) -> list[dict]:
        return list(csv.DictReader(io.StringIO((text or "").lstrip("\ufeff"))))

    diary = rows(diary_csv)
    if diary and not {"Name", "Year"} <= set(diary[0]):
        raise QueryError("That doesn't look like Letterboxd's diary.csv (it needs Name, Year and Watched Date).")
    reviews = {}
    for r in rows(reviews_csv or ""):
        day = (r.get("Watched Date") or r.get("Date") or "")[:10]
        reviews[(r.get("Name", ""), r.get("Year", ""), day)] = " ".join((r.get("Review") or "").split())
    entries = []
    for r in diary:
        day = (r.get("Watched Date") or r.get("Date") or "")[:10]
        if not day or not r.get("Name"):
            continue
        try:
            rating = float(r["Rating"]) if r.get("Rating") else None
        except ValueError:
            rating = None
        uri = r.get("Letterboxd URI") or ""
        entries.append({"key": uri or f"export:{_key(r['Name'])}-{r.get('Year', '')}-{day}", "title": r["Name"],
                        "year": r.get("Year", ""), "date": day, "rating": rating,
                        "rewatch": (r.get("Rewatch") or "").strip().lower() == "yes",
                        "review": reviews.get((r["Name"], r.get("Year", ""), day), ""), "link": uri, "tmdb": "",
                        "poster": ""})
    return entries


# -- TMDB --------------------------------------------------------------------------------------
def _env(name: str) -> str:
    if os.environ.get(name):
        return os.environ[name]
    from .config import REPO_ROOT, _read_env_file
    return _read_env_file(Path(os.environ.get("PERSONAL_AGENT_ENV", REPO_ROOT / ".env"))).get(name, "")


def tmdb_get(path: str, params: dict | None = None, key: str | None = None) -> dict:
    """One TMDB request. The key is the v3 API key or the v4 read access token (a long eyJ… token)."""
    key = key if key is not None else _env("TMDB_API_KEY")
    params = dict(params or {})
    headers = {"Accept": "application/json", "User-Agent": "personal-agent (Letterboxd sync)"}
    if key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {key}"
    else:
        params["api_key"] = key
    url = f"{TMDB}{path}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=15) as response:
            return json.loads(response.read(2_000_000))
    except urllib.error.HTTPError as err:
        if err.code == 401:
            raise QueryError("TMDB refused the key (401): check TMDB_API_KEY in the server's .env.") from None
        raise QueryError(f"TMDB answered {err.code} for {path}.") from None
    except (OSError, ValueError) as err:
        raise QueryError(f"Couldn't reach TMDB ({err}).") from None


def details(tmdb_id: str, get: Callable[..., dict]) -> dict:
    """What Movies keeps of a TMDB film: {year, director, country, runtime, genres, language, poster}."""
    d = get(f"/movie/{tmdb_id}", {"append_to_response": "credits"})
    year = (d.get("release_date") or "")[:4]
    lang = d.get("original_language") or ""
    language = next((x.get("english_name") for x in d.get("spoken_languages") or [] if x.get("iso_639_1") == lang),
                    "") or lang.upper()
    return {"year": int(year) if year.isdigit() else None,
            "director": [c["name"] for c in (d.get("credits") or {}).get("crew", []) if c.get("job") == "Director"],
            "country": [c["name"] for c in d.get("production_countries") or []],
            "runtime": d.get("runtime") or None,
            "genres": [g["name"] for g in d.get("genres") or []],
            "language": language,
            "poster": POSTER + d["poster_path"] if d.get("poster_path") else "",
            "title": d.get("title") or ""}


def search(title: str, year: Any, get: Callable[..., dict]) -> str:
    """The TMDB id of the film with this title (and year, when known), or ""."""
    params = {"query": title, "include_adult": "false"}
    try:
        year = int(float(year)) if year else None          # Notion numbers come back as 2016.0
    except (TypeError, ValueError):
        year = None
    if year:
        params["year"] = str(year)
    results = get("/search/movie", params).get("results") or []
    if not results and year:
        results = get("/search/movie", {"query": title, "include_adult": "false"}).get("results") or []
    return str(results[0]["id"]) if results else ""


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


# -- the film habit ----------------------------------------------------------------------------
def _film_habit(ws: Workspace, reg) -> tuple[str, str, Database, set[str]] | None:
    """(habit page id, its name, Habits Log, days it's logged) for LETTERBOXD_HABIT or the habit
    whose name mentions movies or films; None when there's none."""
    try:
        habits_db, logs_db = resolve_database(reg, "Habits"), resolve_database(reg, "Habits Log")
    except QueryError:
        return None
    if not _prop(logs_db, "Habit") or not _prop(logs_db, "Date"):
        return None
    wanted = _env("LETTERBOXD_HABIT").strip().lower()
    title_p = next((p.name for p in habits_db.properties if p.type == "title"), "Name")
    found = None
    for page in ws.api.query(habits_db.data_source_id, limit=200):
        name = decode(page["properties"].get(title_p, {"type": "title", "title": []})) or ""
        if (wanted and name.lower() == wanted) or (not wanted and HABIT_WORDS.search(name)):
            found = (page["id"], name)
            break
    if found is None:
        return None
    rel = _prop(logs_db, "Habit")
    date_p = _prop(logs_db, "Date")
    logged = set()
    for row in ws.api.query(logs_db.data_source_id, filter={"property": rel, "relation": {"contains": found[0]}},
                            limit=1000):
        when = decode(row["properties"].get(date_p, {"type": "date", "date": None})) or {}
        if when.get("start"):
            logged.add(when["start"][:10])
    return found[0], found[1], logs_db, logged


# -- the sync ----------------------------------------------------------------------------------
def _configured_user() -> str:
    """LETTERBOXD_USER from the environment, else from the server's .env file."""
    if os.environ.get("LETTERBOXD_USER"):
        return os.environ["LETTERBOXD_USER"]
    from .config import REPO_ROOT, _read_env_file
    path = Path(os.environ.get("PERSONAL_AGENT_ENV", REPO_ROOT / ".env"))
    return _read_env_file(path).get("LETTERBOXD_USER", "")


def sync(ws: Workspace, user: str | None = None, dry_run: bool = False,
         fetcher: Callable[[str], str] | None = None, tmdb: Callable[..., dict] | None = None,
         entries: list[dict] | None = None, progress: Callable[[str], None] | None = None) -> str:
    """The Movies changes your Letterboxd diary implies. For your own diary (LETTERBOXD_USER) they
    are written at once, with their history in the queue, except the uncertain ones (a film
    matched by a similar title, another year, or by name only), which are proposed. Everything is
    only proposed for the whole-diary import, for another user's diary, and with
    LETTERBOXD_AUTO=0. `tmdb`
    replaces the TMDB requests (tests); without it, TMDB is used when TMDB_API_KEY is set.
    `entries` (from parse_export) replaces the feed: the whole diary from Letterboxd's export."""
    auto = entries is None and not proposals.worker_mode() and _automatic()
    if entries is None:
        own = _configured_user().strip().strip("/")
        user = (user or own).strip().strip("/")
        user = re.sub(r"^https?://(www\.)?letterboxd\.com/", "", user).split("/")[0]
        if not user:
            raise QueryError("No Letterboxd username: pass `user`, or set LETTERBOXD_USER in the server's .env.")
        if not USER_OK.match(user):
            raise QueryError(f"'{user}' doesn't look like a Letterboxd username.")
        auto = auto and user.lower() == re.sub(r"^https?://(www\.)?letterboxd\.com/", "", own).split("/")[0].lower()
        entries = parse((fetcher or fetch)(user))
        where = f"letterboxd.com/{user}"
    else:
        user, where = "your", "your Letterboxd export"
    key = _env("TMDB_API_KEY")
    get = tmdb or ((lambda path, params=None: tmdb_get(path, params, key)) if key else None)

    reg = ws.registry()
    movies = resolve_database(reg, "Movies")
    title_p = next((p.name for p in movies.properties if p.type == "title"), "Name")
    first_p = _prop(movies, "First Watched")
    times_p = _prop(movies, "Times Watched", "Watches")
    rating_p = _prop(movies, "Rating")
    date_p = _prop(movies, "Last Watched", "Watched", "Date")
    comment_p = _prop(movies, "Comment", "Review", "Notes")
    fields = {f: _prop(movies, *names) for f, names in FIELDS.items()}
    fields = {f: name for f, name in fields.items() if name}
    if not date_p:
        raise QueryError("Movies has no 'Last Watched' (date) property to put the diary date in.")

    # entries (and fills) already proposed in an earlier Letterboxd batch, whatever was decided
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
        val = lambda name: decode(props[name]) if name and name in props else None   # noqa: E731
        when = val(date_p)
        rows.append({"id": page["id"], "name": val(title_p) or "", "rating": val(rating_p),
                     "date": (when or {}).get("start", "")[:10] if isinstance(when, dict) else "",
                     "comment": val(comment_p) or "", "year": val(fields.get("year")),
                     "first": ((val(first_p) or {}).get("start") or "")[:10] if first_p else "",
                     "times": val(times_p) if times_p else None,
                     "empty": [f for f, name in fields.items() if val(name) in (None, "", [])]})

    def meta_for(tmdb_id: str, entry: dict | None) -> dict:
        out: dict[str, Any] = {}
        if get and not tmdb_id and entry:                  # the export has no TMDB ids
            try:
                tmdb_id = search(entry["title"], entry.get("year"), get)
            except QueryError:
                tmdb_id = ""
        if get and tmdb_id:
            try:
                out = details(tmdb_id, get)
            except QueryError:
                out = {}
        if entry:                                   # the feed's own year and poster when TMDB has none
            if not out.get("year") and str(entry.get("year", "")).isdigit():
                out["year"] = int(entry["year"])
            if not out.get("poster") and entry.get("poster"):
                out["poster"] = entry["poster"]
        return out

    def fill(props: dict, meta: dict, only: list[str] | None) -> None:
        for f, name in fields.items():
            if only is not None and f not in only:
                continue
            value = meta.get(f)
            if value in (None, "", []):
                continue
            props[name] = [value] if f == "poster" else value

    history: dict[str, list[dict]] = {}
    for e in entries:
        history.setdefault(e["tmdb"] or f"{_key(e['title'])}-{e['year']}", []).append(e)

    def watch_props(props: dict, film: str, row: dict | None, keys: list[str]) -> None:
        """First Watched and Times Watched from the diary, where they differ (each count proposed once)."""
        group = sorted(history.get(film, []), key=lambda e: e["date"])
        if not group:
            return
        before = group[0]["rewatch"]                # the first diary entry is a rewatch: seen before the diary
        count = len(group) + (1 if before else 0)
        first = "" if before else group[0]["date"]
        mark = f"watch:{row['id'] if row else film}@{count}"
        if row is not None and mark in seen:
            return
        if first_p and first and (row is None or not row["first"] or first < row["first"]):
            props[first_p] = first
        elif first_p and not first and row is not None and row["first"]:
            props[first_p] = None                   # the real first watch is before the diary: unknown
        if times_p and (row is None or row["times"] != count):
            props[times_p] = count
        keys.append(mark)

    # one change per film: the latest diary entry decides the date and the rating
    fresh = [e for e in entries if f"{e['key']}@{_rating_text(e['rating'])}" not in seen]
    films: dict[str, list[dict]] = {}
    for e in sorted(fresh, key=lambda e: e["date"]):
        films.setdefault(e["tmdb"] or f"{_key(e['title'])}-{e['year']}", []).append(e)
    items: list[tuple[dict, str, list[str]]] = []          # (change, reason line, keys it covers)
    touched: set[str] = set()
    for group in films.values():
        last = group[-1]
        rating = next((e["rating"] for e in reversed(group) if e["rating"] is not None), None)
        review = next((e["review"] for e in reversed(group) if e["review"]), "")
        row = _match(last["title"], rows)
        props: dict[str, Any] = {}
        keys = [f"{e['key']}@{_rating_text(e['rating'])}" for e in group]
        film = last["tmdb"] or f"{_key(last['title'])}-{last['year']}"
        watch_props(props, film, row, keys)
        made = f"film:{_key(last['title'])}-{last['year']}"
        if row is None and made in seen:
            items.append(({}, "", keys))
            continue
        if row is None:
            keys.append(made)
            props[title_p] = last["title"]
            props[date_p] = last["date"]
            if rating_p and rating is not None:
                props[rating_p] = rating
            if comment_p and review:
                props[comment_p] = review
            fill(props, meta_for(last["tmdb"], last), None)
            change = {"operation": "CREATE", "database": movies.name, "properties": props, "new_options": True}
            line = (f"- {last['title']} ({last['year']}): new, watched {last['date']}"
                    + (f", {_rating_text(rating)}★" if rating is not None else ""))
        else:
            touched.add(row["id"])
            if row["name"] != last["title"] and row["name"].lower() != last["title"].lower():
                props[title_p] = last["title"]
            if rating_p and rating is not None and row["rating"] != rating:
                props[rating_p] = rating
            if not row["date"] or last["date"] > row["date"]:
                props[date_p] = last["date"]
            if comment_p and review and not row["comment"]:
                props[comment_p] = review
            if row["empty"] and f"fill:{row['id']}" not in seen:
                fill(props, meta_for(last["tmdb"], last), row["empty"])
                keys.append(f"fill:{row['id']}")
            change = {"operation": "UPDATE", "database": movies.name, "item": row["id"], "properties": props,
                      "new_options": True}
            line = f"- {row['name']}: " + ", ".join(sorted(props))
        if props:
            items.append((change, line, keys))
        else:
            items.append(({}, "", keys))              # nothing differs: remembered all the same

    done_films = set(films)
    for film, group in history.items():
        if film in done_films:
            continue
        row = _match(group[-1]["title"], rows)
        if row is None:
            continue
        props, keys = {}, []
        watch_props(props, film, row, keys)
        if props:
            items.append(({"operation": "UPDATE", "database": movies.name, "item": row["id"], "properties": props},
                          f"- {row['name']}: " + ", ".join(sorted(props)), keys))
        elif keys:
            items.append(({}, "", keys))

    # a first watch logs your film habit that day (as a proposal), unless the day has a log already
    habit = _film_habit(ws, reg)
    if habit is not None:
        habit_id, habit_name, logs_db, logged = habit
        for e in sorted(entries, key=lambda e: e["date"]):
            mark = f"habit:{e['key']}"
            if e["rewatch"] or mark in seen:
                continue
            if e["date"] in logged or f"habitday:{e['date']}" in seen:
                items.append(({}, "", [mark]))
                continue
            logged.add(e["date"])
            log = {_prop(logs_db, "Habit"): habit_id, _prop(logs_db, "Date"): e["date"]}
            notes = _prop(logs_db, "Notes", "Note")
            if notes:
                log[notes] = f"{e['title']} ({e['year']}), from Letterboxd"
            items.append(({"operation": "CREATE", "database": logs_db.name, "properties": log},
                          f"- {habit_name} on {e['date']}: {e['title']} (first watch)",
                          [mark, f"habitday:{e['date']}"]))

    # films in Movies the diary doesn't cover (or covered earlier): fill what's empty from TMDB
    in_diary = {}
    for e in entries:
        row = _match(e["title"], rows)
        if row is not None:
            in_diary.setdefault(row["id"], e)
    if get:
        for row in rows:
            if row["id"] in touched or not row["empty"] or f"fill:{row['id']}" in seen or not row["name"]:
                continue
            entry = in_diary.get(row["id"])
            try:
                tmdb_id = entry["tmdb"] if entry and entry.get("tmdb") else search(row["name"], row["year"], get)
            except QueryError:
                continue
            meta = meta_for(tmdb_id, entry)
            props = {}
            fill(props, meta, row["empty"])
            if not props:
                continue
            how = "from your diary" if entry else f"matched by name on TMDB: {meta.get('title') or '?'}" \
                                                  f" ({meta.get('year') or '?'}), check it"
            items.append(({"operation": "UPDATE", "database": movies.name, "item": row["id"], "properties": props,
                           "new_options": True},
                          f"- {row['name']}: " + ", ".join(sorted(props)) + f" ({how})", [f"fill:{row['id']}"]))

    if auto and not dry_run:
        return _write(ws, items, rows, entries, where, bool(get))
    real = [(c, line, k) for c, line, k in items if c]
    if not real:
        if not entries:
            return f"Letterboxd: no diary entries in {where}, and nothing to fill in Movies."
        return f"Letterboxd: Movies already matches {where} ({len(entries)} diary entries)."
    if not dry_run:                                 # entries with nothing to change ride along in the first batch
        quiet = [k for c, line, ks in items if not c for k in ks]
        real[0] = (real[0][0], real[0][1], real[0][2] + quiet)
    outputs = []
    size = proposals.MAX_CHANGES
    for start in range(0, len(real), size):
        chunk = real[start:start + size]
        reason = (f"From your Letterboxd diary ({where})"
                  + (" and TMDB (themoviedb.org)" if get else "") + f": {len(chunk)} film(s) to add or update.\n"
                  + "\n".join(line for _, line, _ in chunk)
                  + f"\n[letterboxd: {', '.join(k for _, _, ks in chunk for k in ks)}]")
        outputs.append(proposals.propose(ws, [c for c, _, _ in chunk], reason, source="import",
                                         proposed_by=PROPOSED_BY, dry_run=dry_run))
        if progress:
            progress(f"{min(start + size, len(real))} of {len(real)} changes proposed")
    return "\n\n".join(outputs)


def _automatic() -> bool:
    return (_env("LETTERBOXD_AUTO") or "1").strip().lower() not in ("0", "false", "no", "off")


def _write(ws: Workspace, items: list[tuple[dict, str, list[str]]], rows: list[dict], entries: list[dict],
           where: str, tmdb: bool) -> str:
    """Write the sure changes, propose the uncertain ones. First line: "Synced N, M to review."."""
    names = {r["id"]: r for r in rows}
    years: dict[str, set[int]] = {}
    for e in entries:
        if str(e.get("year", "")).isdigit():
            years.setdefault(_key(e["title"]), set()).add(int(e["year"]))

    def sure(change: dict, line: str) -> bool:
        row = names.get(change.get("item"))
        if row is None:
            return True                                    # a new film, or a habit log
        found = years.get(_key(row["name"]))
        if not found or line.endswith("check it)"):
            return False                                   # only a similar title, or not in the diary
        try:
            return row["year"] in (None, "") or any(abs(int(row["year"]) - y) <= 1 for y in found)
        except (TypeError, ValueError):
            return True

    quiet = [k for c, _, ks in items if not c for k in ks]
    groups = {True: [], False: []}
    for c, line, ks in items:
        if c:
            groups[sure(c, line)].append((c, line, ks))
    first = groups[True] or groups[False]
    if not first:
        return f"Letterboxd: Movies already matches {where} ({len(entries)} diary entries)."
    first[0] = (first[0][0], first[0][1], first[0][2] + quiet)
    written, tried, details_ = 0, len(groups[True]), []
    for is_sure in (True, False):
        for start in range(0, len(groups[is_sure]), proposals.MAX_CHANGES):
            chunk = groups[is_sure][start:start + proposals.MAX_CHANGES]
            reason = (f"From your Letterboxd diary ({where})" + (" and TMDB (themoviedb.org)" if tmdb else "")
                      + (":\n" if is_sure else ", to check: is it the same film?\n")
                      + "\n".join(line for _, line, _ in chunk)
                      + f"\n[letterboxd: {', '.join(k for _, _, ks in chunk for k in ks)}]")
            changes = [c for c, _, _ in chunk]
            if is_sure:
                n, text = proposals.write_synced(ws, changes, reason, PROPOSED_BY)
                written += n
            else:
                text = proposals.propose(ws, changes, reason, source="import", proposed_by=PROPOSED_BY)
            details_.append(text)
    head = f"Synced {written}, {len(groups[False])} to review" + (f", {tried - written} failed" if tried > written else "")
    return "\n\n".join([head + ".", *details_])


# -- the background import's status ------------------------------------------------------------
def _status_file(ws: Workspace) -> Path:
    folder = Path(getattr(ws.settings, "state_dir", "") or ".state")
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "letterboxd-import.json"


def write_status(ws: Workspace, **values: Any) -> None:
    import time
    try:
        path = _status_file(ws)
        old = json.loads(path.read_text()) if path.exists() else {}
        path.write_text(json.dumps({**old, **values, "updated": time.strftime("%Y-%m-%d %H:%M")}))
    except (OSError, ValueError):
        pass


def status(ws: Workspace) -> str:
    """The last whole-diary import: running, done (with what it proposed) or failed (with why)."""
    try:
        data = json.loads(_status_file(ws).read_text())
    except (OSError, ValueError):
        return "No Letterboxd import has run yet."
    return json.dumps(data, ensure_ascii=False)


def import_in_background(ws: Workspace, entries: list[dict]) -> None:
    """Run the import, recording its progress and outcome for `status` (and the server log)."""
    import logging
    import traceback
    log = logging.getLogger("personal-agent")
    write_status(ws, state="running", entries=len(entries), message="Reading your Movies and the queue…", error="")
    try:
        result = sync(ws, entries=entries, progress=lambda text: write_status(ws, message=text))
        first = result.splitlines()[0] if result else ""
        proposed = sum(int(m) for m in re.findall(r"^Proposed (\d+) change", result, re.M))
        write_status(ws, state="done", message=first, proposed=proposed)
        log.info("import_letterboxd: %s", first)
    except Exception as err:                           # noqa: BLE001 - a background job: keep the reason
        log.exception("import_letterboxd failed")
        write_status(ws, state="failed", message=str(err)[:500] or type(err).__name__,
                     error="".join(traceback.format_exception_only(type(err), err))[-800:])
