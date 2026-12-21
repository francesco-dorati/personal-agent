"""What to watch next: films from your Letterboxd watchlist and new ones from TMDB, ranked by
what your own ratings say you like. Read-only: nothing is written to Notion.

    suggestions(ws)                          → {"watchlist": [...], "new": [...], "taste": [...]}
    suggestions(ws, mood="intense", max_runtime=120)

Your taste comes from Movies (Rating, Genres, Country, Director, Original Language, Year,
Runtime): for each genre, country, director, language, decade and length, how far your average
is from your overall average, shrunk toward zero when few films back it. A candidate scores your
average plus those deviations (and a little of TMDB's own rating); "why" names what helped most.

Candidates: the watchlist (from Letterboxd's export, kept on the server by import_letterboxd)
and new films: TMDB's recommendations for your best-rated films, and other films by the
directors you rate highest. Films already in Movies are left out. TMDB answers are cached on
the server for a week, so only the first run is slow. Data from TMDB (themoviedb.org).
"""
from __future__ import annotations

import json
import re
import time
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any, Callable

from . import letterboxd
from .query import QueryError, resolve_database
from .values import decode
from .workspace import Workspace

SHRINK = 3.0                      # a feature backed by n films counts n / (n + SHRINK) of its deviation
CACHE_DAYS = 7
MOODS = {                         # mood → genres it leans toward (and away from)
    "intense": ({"War", "Thriller", "Crime", "Horror"}, {"Comedy", "Family", "Animation"}),
    "light": ({"Comedy", "Animation", "Family", "Romance", "Adventure"}, {"War", "Horror", "Thriller"}),
    "mind-bending": ({"Mystery", "Science Fiction", "Fantasy", "Thriller"}, {"Family"}),
    "romantic": ({"Romance", "Drama"}, {"Horror", "War"}),
    "scary": ({"Horror", "Thriller"}, {"Comedy", "Family"}),
    "funny": ({"Comedy"}, {"War", "Horror"}),
}


# -- storage on the server ------------------------------------------------------------------
def _folder(ws: Workspace) -> Path:
    folder = Path(getattr(ws.settings, "state_dir", "") or ".state")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def save_watchlist(ws: Workspace, watchlist_csv: str) -> int:
    """Keep the watchlist from Letterboxd's export (watchlist.csv: Date, Name, Year, Letterboxd URI)."""
    import csv
    import io
    rows = list(csv.DictReader(io.StringIO((watchlist_csv or "").lstrip("\ufeff"))))
    films = [{"title": r["Name"], "year": r.get("Year", ""), "link": r.get("Letterboxd URI", ""),
              "added": r.get("Date", "")} for r in rows if r.get("Name")]
    (_folder(ws) / "letterboxd-watchlist.json").write_text(json.dumps(films, ensure_ascii=False))
    return len(films)


def load_watchlist(ws: Workspace) -> list[dict]:
    try:
        return json.loads((_folder(ws) / "letterboxd-watchlist.json").read_text())
    except (OSError, ValueError):
        return []


class Cache:
    """TMDB answers by request, kept for a week (a JSON file in the state folder)."""

    def __init__(self, ws: Workspace, get: Callable[..., dict]):
        self.path = _folder(ws) / "tmdb-cache.json"
        try:
            self.data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            self.data = {}
        self.get, self.dirty = get, False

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
            try:
                self.path.write_text(json.dumps(self.data))
            except OSError:
                pass


# -- your taste -------------------------------------------------------------------------------
def _decade(year) -> str:
    try:
        return f"{int(float(year)) // 10 * 10}s"
    except (TypeError, ValueError):
        return ""


def _length(minutes) -> str:
    if not minutes:
        return ""
    return "short" if minutes < 105 else "long" if minutes >= 135 else ""


def films_seen(ws: Workspace) -> list[dict]:
    reg = ws.registry()
    movies = resolve_database(reg, "Movies")
    out = []
    for page in ws.api.query(movies.data_source_id, limit=2000):
        v = {name: decode(prop) for name, prop in page["properties"].items()}
        title = next((decode(p) for p in page["properties"].values() if p["type"] == "title"), "") or ""
        out.append({"title": title, "rating": v.get("Rating"), "genres": v.get("Genres") or [],
                    "countries": v.get("Country") or [], "directors": v.get("Director") or [],
                    "language": v.get("Original Language") or "", "year": v.get("Year"),
                    "runtime": v.get("Runtime")})
    return out


def taste(films: list[dict]) -> dict:
    """{"mean": m, "features": {(kind, value): (deviation, n, average)}} from your rated films."""
    rated = [f for f in films if isinstance(f.get("rating"), (int, float))]
    if not rated:
        return {"mean": 3.5, "features": {}}
    m = mean(f["rating"] for f in rated)
    groups: dict[tuple[str, str], list[float]] = defaultdict(list)
    for f in rated:
        for kind, values in (("genre", f["genres"]), ("country", f["countries"]), ("director", f["directors"]),
                             ("language", [f["language"]]), ("decade", [_decade(f["year"])]),
                             ("length", [_length(f["runtime"])])):
            for value in values:
                if value:
                    groups[(kind, value)].append(f["rating"])
    features = {}
    for key, ratings in groups.items():
        n = len(ratings)
        avg = mean(ratings)
        features[key] = ((avg - m) * n / (n + SHRINK), n, avg)
    return {"mean": m, "features": features}


WEIGHT = {"genre": 1.0, "country": 0.8, "director": 1.5, "language": 0.6, "decade": 0.5, "length": 0.6}
LABEL = {"genre": "{v} films", "country": "films from {v}", "director": "{v}", "language": "{v}-language films",
         "decade": "the {v}", "length": "{v} films"}


def score(film: dict, model: dict, mood: str = "") -> tuple[float, list[str]]:
    """Your likely rating for a film, and the reasons that raise it most."""
    feats = model["features"]
    parts: list[tuple[float, str]] = []
    genre_devs = [(feats[("genre", g)], g) for g in film.get("genres", []) if ("genre", g) in feats]
    if genre_devs:
        avg_dev = mean(d[0] for d, _ in genre_devs)
        parts.append((WEIGHT["genre"] * avg_dev, ""))
        best = max(genre_devs, key=lambda x: x[0][0])
        if best[0][0] > 0.05:
            parts.append((0.0, f"{best[1]} films: {best[0][2]:.1f}★ for you"))
    for kind, values in (("country", film.get("countries", [])[:1]), ("director", film.get("directors", [])),
                         ("language", [film.get("language", "")]), ("decade", [_decade(film.get("year"))]),
                         ("length", [_length(film.get("runtime"))])):
        for value in values:
            if value and (kind, value) in feats:
                dev, n, avg = feats[(kind, value)]
                reason = ""
                if dev > 0.05:
                    noun = f"{n} film{'s' if n != 1 else ''}"
                    reason = (f"{value}: {noun} of theirs, {avg:.1f}★" if kind == "director"
                              else f"{LABEL[kind].format(v=value).capitalize()}: {avg:.1f}★ for you")
                parts.append((WEIGHT[kind] * dev, reason))
    total = model["mean"] + sum(p for p, _ in parts)
    vote = film.get("vote")
    if isinstance(vote, (int, float)) and vote:
        total += (vote - 7.0) * 0.08
    if mood in MOODS:
        likes, dislikes = MOODS[mood]
        genres = set(film.get("genres", []))
        hits = len(genres & likes)                 # a mood asked for leads: films without it sink
        total += (0.6 * min(hits, 2) if hits else -0.6) - 0.8 * len(genres & dislikes)
    reasons = [r for p, r in sorted(((p, r) for p, r in parts if r), key=lambda x: -x[0])]
    reasons += [r for p, r in parts if r and not p and r not in reasons]
    return total, reasons[:2]


# -- candidates -------------------------------------------------------------------------------
def _norm(title: str) -> str:
    return letterboxd._key(title)


def _film(d: dict) -> dict:
    """A TMDB movie (with credits) as a suggestion."""
    year = (d.get("release_date") or "")[:4]
    lang = d.get("original_language") or ""
    language = next((x.get("english_name") for x in d.get("spoken_languages") or [] if x.get("iso_639_1") == lang),
                    "") or lang.upper()
    return {"tmdb": d.get("id"), "title": d.get("title") or "", "year": int(year) if year.isdigit() else None,
            "genres": [g["name"] for g in d.get("genres") or []],
            "countries": [c["name"] for c in d.get("production_countries") or []],
            "directors": [c["name"] for c in (d.get("credits") or {}).get("crew", []) if c.get("job") == "Director"],
            "language": language, "runtime": d.get("runtime") or None, "vote": d.get("vote_average"),
            "overview": (d.get("overview") or "")[:400],
            "poster": letterboxd.POSTER + d["poster_path"] if d.get("poster_path") else "",
            "link": f"https://www.themoviedb.org/movie/{d.get('id')}"}


def _details(get: Callable[..., dict], tmdb_id) -> dict | None:
    try:
        return _film(get(f"/movie/{tmdb_id}", {"append_to_response": "credits"}))
    except QueryError:
        return None


def _find(get: Callable[..., dict], title: str, year) -> str:
    try:
        return letterboxd.search(title, year, get)
    except QueryError:
        return ""


def suggestions(ws: Workspace, mood: str = "", max_runtime: int | None = None, limit: int = 12,
                tmdb: Callable[..., dict] | None = None) -> dict:
    key = letterboxd._env("TMDB_API_KEY")
    raw = tmdb or ((lambda path, params=None: letterboxd.tmdb_get(path, params, key)) if key else None)
    if raw is None:
        raise QueryError("Suggestions need TMDB: set TMDB_API_KEY in the server's .env.")
    get = Cache(ws, raw)
    mood = (mood or "").strip().lower()
    try:
        seen = films_seen(ws)
        model = taste(seen)
        seen_titles = {_norm(f["title"]) for f in seen}

        def fits(f: dict | None) -> bool:
            return bool(f) and (not max_runtime or not f.get("runtime") or f["runtime"] <= max_runtime)

        def ranked(films: list[dict]) -> list[dict]:
            out = []
            for f in films:
                s, why = score(f, model, mood)
                out.append({**f, "score": round(s, 2), "why": why})
            return sorted(out, key=lambda f: -f["score"])

        # the watchlist
        wl = []
        for w in load_watchlist(ws)[:300]:
            if _norm(w["title"]) in seen_titles:
                continue
            tmdb_id = _find(get, w["title"], w.get("year"))
            f = _details(get, tmdb_id) if tmdb_id else None
            if f is None:
                continue
            f["link"] = w.get("link") or f["link"]
            if fits(f):
                wl.append(f)
        watchlist = ranked(wl)[:limit]
        wl_ids = {f["tmdb"] for f in wl}

        # new films: recommendations for your best, and your favourite directors' other films
        rated = sorted((f for f in seen if isinstance(f.get("rating"), (int, float))),
                       key=lambda f: -f["rating"])
        seeds = [f for f in rated if f["rating"] >= 4.5][:12]
        seen_ids: set = set()
        pool: dict[int, dict] = {}
        for f in seeds:
            tmdb_id = _find(get, f["title"], f.get("year"))
            if not tmdb_id:
                continue
            seen_ids.add(int(tmdb_id))
            try:
                recs = get(f"/movie/{tmdb_id}/recommendations", {}).get("results") or []
            except QueryError:
                continue
            for r in recs[:12]:
                pool.setdefault(r["id"], r)
        top_directors = sorted(((k[1], v) for k, v in model["features"].items() if k[0] == "director" and v[0] > 0),
                               key=lambda kv: -kv[1][0])[:5]
        for name, _ in top_directors:
            try:
                people = get("/search/person", {"query": name}).get("results") or []
                if not people:
                    continue
                credits = get(f"/person/{people[0]['id']}/movie_credits", {}).get("crew") or []
            except QueryError:
                continue
            for c in credits:
                if c.get("job") == "Director" and c.get("vote_count", 0) >= 50:
                    pool.setdefault(c["id"], c)
        genre_names = {}
        try:
            genre_names = {g["id"]: g["name"] for g in get("/genre/movie/list", {}).get("genres") or []}
        except QueryError:
            pass
        rough = []
        for r in pool.values():
            if r["id"] in seen_ids or r["id"] in wl_ids or _norm(r.get("title", "")) in seen_titles:
                continue
            light = {"genres": [genre_names.get(g, "") for g in r.get("genre_ids") or []],
                     "year": (r.get("release_date") or "")[:4] or None, "vote": r.get("vote_average"),
                     "language": ""}
            rough.append((score(light, model, mood)[0], r["id"]))
        rough.sort(reverse=True)
        new = [f for f in (_details(get, i) for _, i in rough[:30]) if fits(f)]
        fresh = ranked(new)[:limit]
    finally:
        get.save()
    best = sorted(((k, v) for k, v in model["features"].items() if v[1] >= 3), key=lambda kv: -kv[1][0])
    return {"watchlist": watchlist, "new": fresh, "mean": round(model["mean"], 2),
            "taste": [f"{k[1]} ({k[0]}): {v[2]:.1f}★ over {v[1]} films" for k, v in best[:5]],
            "watchlist_size": len(load_watchlist(ws))}
