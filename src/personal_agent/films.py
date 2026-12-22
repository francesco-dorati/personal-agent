"""Films to watch, as data: your Letterboxd watchlist and the all-time top list, with what you've
already seen marked. Nothing is ranked or predicted here: which one to watch tonight is for you,
or for an assistant that knows your ratings and what you're in the mood for. Read-only.

    lists(ws)  → {"watchlist": [...], "watchlist_size": n, "top": {"name", "size", "seen", "films"}}

The watchlist comes from Letterboxd's data export (its public feed has only the diary), so it is as
recent as the last import. The top list is TMDB's 500 highest-rated films with at least 1000
votes: Letterboxd has no public access to its Top 500. TMDB answers are kept for a week on the
server, so only the first run takes a while. Data from TMDB (themoviedb.org).
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import letterboxd
from .query import QueryError, resolve_database
from .values import decode
from .workspace import Workspace

CACHE_DAYS = 7
TOP_SIZE = 500
TOP_PAGES = 60                    # 20 films a page; many have too few votes
TOP_MIN_VOTES = 1000              # a film many people have rated, not a niche favourite


# -- storage on the server ----------------------------------------------------------------------
def _folder(ws: Workspace) -> Path:
    folder = Path(getattr(ws.settings, "state_dir", "") or ".state")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _read(ws: Workspace, name: str, default: Any) -> Any:
    try:
        return json.loads((_folder(ws) / name).read_text())
    except (OSError, ValueError):
        return default


def _write(ws: Workspace, name: str, value: Any) -> None:
    try:
        (_folder(ws) / name).write_text(json.dumps(value, ensure_ascii=False))
    except OSError:
        pass


def save_watchlist(ws: Workspace, watchlist_csv: str) -> int:
    """Keep the watchlist from Letterboxd's export (watchlist.csv: Date, Name, Year, Letterboxd URI)."""
    import csv
    import io
    rows = list(csv.DictReader(io.StringIO((watchlist_csv or "").lstrip("\ufeff"))))
    films = [{"title": r["Name"], "year": r.get("Year", ""), "link": r.get("Letterboxd URI", ""),
              "added": r.get("Date", "")} for r in rows if r.get("Name")]
    _write(ws, "letterboxd-watchlist.json", films)
    return len(films)


def load_watchlist(ws: Workspace) -> list[dict]:
    return _read(ws, "letterboxd-watchlist.json", [])


class Cache:
    """Answers by request, kept for a week (a JSON file in the state folder): TMDB's, or Open
    Library's with name="openlibrary-cache.json"."""

    def __init__(self, ws: Workspace, get: Callable[..., dict], name: str = "tmdb-cache.json"):
        self.ws, self.get, self.dirty, self.name = ws, get, False, name
        self.data = _read(ws, name, {})

    def __call__(self, path: str, params: dict | None = None) -> dict:
        key = path + "?" + json.dumps(params or {}, sort_keys=True)
        hit = self.data.get(key)
        if hit and time.time() - hit["at"] < CACHE_DAYS * 86400:
            return hit["value"]
        value = self.get(path, params)
        self.data[key] = {"at": time.time(), "value": value}
        self.dirty = True
        return value

    def save(self) -> None:
        if self.dirty:
            now = time.time()
            self.data = {k: v for k, v in self.data.items() if now - v["at"] < CACHE_DAYS * 86400}
            _write(self.ws, self.name, self.data)


# -- films from TMDB ----------------------------------------------------------------------------
def film_from_tmdb(d: dict) -> dict:
    """A TMDB movie (with its credits) as a film."""
    year = (d.get("release_date") or "")[:4]
    lang = d.get("original_language") or ""
    language = next((x.get("english_name") for x in d.get("spoken_languages") or [] if x.get("iso_639_1") == lang),
                    "") or lang.upper()
    crew = (d.get("credits") or {}).get("crew") or []
    cast = (d.get("credits") or {}).get("cast") or []
    return {"tmdb": d.get("id"), "title": d.get("title") or "", "year": int(year) if year.isdigit() else None,
            "genres": [g["name"] for g in d.get("genres") or []],
            "countries": [c["name"] for c in d.get("production_countries") or []],
            "directors": [c["name"] for c in crew if c.get("job") == "Director"],
            "cast": [c["name"] for c in sorted(cast, key=lambda c: c.get("order", 99))[:5]],
            "language": language, "runtime": d.get("runtime") or None, "vote": d.get("vote_average"),
            "votes": d.get("vote_count") or 0, "overview": (d.get("overview") or "")[:400],
            "poster": letterboxd.POSTER + d["poster_path"] if d.get("poster_path") else "",
            "link": f"https://www.themoviedb.org/movie/{d.get('id')}"}


def _details(get: Callable[..., dict], tmdb_id) -> dict | None:
    try:
        return film_from_tmdb(get(f"/movie/{tmdb_id}", {"append_to_response": "credits"}))
    except QueryError:
        return None


def _find(get: Callable[..., dict], title: str, year) -> str:
    try:
        return letterboxd.search(title, year, get)
    except QueryError:
        return ""


def _seen(ws: Workspace) -> list[dict]:
    """Your Movies rows: title, rating, year and last watch (oldest first)."""
    reg = ws.registry()
    movies = resolve_database(reg, "Movies")
    out = []
    for page in ws.api.query(movies.data_source_id, limit=2000):
        v = {name: decode(prop) for name, prop in page["properties"].items()}
        title = next((decode(p) for p in page["properties"].values() if p["type"] == "title"), "") or ""
        when = v.get("Last Watched") or {}
        out.append({"title": title, "rating": v.get("Rating"), "year": v.get("Year"),
                    "date": (when.get("start") or "") if isinstance(when, dict) else ""})
    return sorted(out, key=lambda f: f["date"])


# -- the lists -----------------------------------------------------------------------------------
def _top(get: Callable[..., dict]) -> list[dict]:
    """TMDB's highest-rated films, best first, each with its rank."""
    genres = {g["id"]: g["name"] for g in get("/genre/movie/list", {}).get("genres") or []}
    out: list[dict] = []
    known: set[int] = set()
    for page in range(1, TOP_PAGES + 1):
        found = get("/movie/top_rated", {"page": page}).get("results") or []
        for r in found:
            if (r.get("vote_count") or 0) < TOP_MIN_VOTES or r["id"] in known:
                continue
            known.add(r["id"])
            year = (r.get("release_date") or "")[:4]
            out.append({"rank": len(out) + 1, "tmdb": r["id"], "title": r.get("title") or "",
                        "year": int(year) if year.isdigit() else None,
                        "genres": [genres[g] for g in r.get("genre_ids") or [] if g in genres],
                        "vote": r.get("vote_average"), "overview": (r.get("overview") or "")[:400],
                        "poster": letterboxd.POSTER + r["poster_path"] if r.get("poster_path") else "",
                        "link": f"https://www.themoviedb.org/movie/{r['id']}"})
            if len(out) == TOP_SIZE:
                return out
        if not found:
            break
    return out


def lists(ws: Workspace, limit: int = 100, tmdb: Callable[..., dict] | None = None) -> dict:
    """Your unseen watchlist (latest added first) and the unseen films of the top list (by rank)."""
    key = letterboxd._env("TMDB_API_KEY")
    raw = tmdb or ((lambda path, params=None: letterboxd.tmdb_get(path, params, key)) if key else None)
    if raw is None:
        raise QueryError("The film lists need TMDB: set TMDB_API_KEY in the server's .env.")
    get = Cache(ws, raw)
    try:
        seen = {int(i) for i in (_find(get, f["title"], f.get("year")) for f in _seen(ws)) if i}
        saved = load_watchlist(ws)
        watch = []
        for w in sorted(saved, key=lambda w: w.get("added") or "", reverse=True):
            tmdb_id = _find(get, w["title"], w.get("year"))
            if tmdb_id and int(tmdb_id) in seen:
                continue
            film = (_details(get, tmdb_id) if tmdb_id else None) or {"title": w["title"], "year": w.get("year") or None}
            watch.append({**film, "link": w.get("link") or film.get("link", ""), "added": w.get("added") or ""})
        top = _top(get)
    finally:
        get.save()
    unseen = [f for f in top if f["tmdb"] not in seen]
    return {"watchlist": watch[:limit], "watchlist_size": len(watch),
            "top": {"name": f"TMDB top {len(top)}", "size": len(top), "seen": len(top) - len(unseen),
                    "films": unseen[:limit]}}
