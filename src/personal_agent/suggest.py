"""What to watch next: films from your Letterboxd watchlist and new ones from TMDB, ranked by a
model of your taste that learns from your own ratings. Read-only toward Notion.

    suggestions(ws)                          → {"rows": [...], "model": {...}, ...}
    suggestions(ws, mood="intense", max_runtime=120)
    feedback(ws, tmdb_id, "not-for-me")      → that film is left out and counts as a dislike

The model. Every film becomes a weighted bag of what it's made of: genres, TMDB keywords (its
themes: "loneliness", "neo-noir"...), director, writers, the first five actors, cinematographer
and composer, countries, language, decade and length. Two films are as similar as their bags
(cosine). A kernel ridge regression on your ratings then predicts how you'd rate any film: your
average, plus how much it resembles films you rated above or below it. The regularisation and
how much each kind of thing counts (themes, people or style) are chosen again on every run by
leave-one-out validation on your ratings, so the model leans on what actually predicts you.

It learns: every film you rate refits it; "not for me" on a suggestion counts as a low rating;
and each suggestion's prediction is kept, so when you later rate a suggested film, its error
shows how well the model has been doing (`model.track`).

Candidates: your watchlist, TMDB's recommendations for your best-rated films and other films by
the directors you rate highest; films already in Movies (and dismissed ones) are left out. They
come back in rows: your watchlist, the best matches, "Because you loved …", "More from …", your
best genre, hidden gems and classics. TMDB answers are cached for a week on the server, so only
the first run is slow. Data from TMDB (themoviedb.org).
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Any, Callable

from . import letterboxd
from .query import QueryError, resolve_database
from .values import decode
from .workspace import Workspace

CACHE_DAYS = 7
MAX_TRAIN = 150                   # most recent rated films the model fits on (pure Python: keep it quick)
LAMBDAS = (0.3, 1.0, 3.0)
PRESETS = {                       # how much each kind of thing counts
    "balanced": {"g": 1.0, "k": 1.0, "d": 1.4, "a": 0.6, "w": 0.8, "p": 0.5, "m": 0.4, "c": 0.8, "l": 0.6,
                 "dec": 0.5, "len": 0.4},
    "themes": {"g": 1.0, "k": 1.8, "d": 0.8, "a": 0.3, "w": 0.5, "p": 0.2, "m": 0.2, "c": 0.5, "l": 0.4,
               "dec": 0.3, "len": 0.3},
    "people": {"g": 0.6, "k": 0.5, "d": 2.0, "a": 1.2, "w": 1.2, "p": 0.8, "m": 0.6, "c": 0.4, "l": 0.4,
               "dec": 0.3, "len": 0.2},
    "style": {"g": 1.6, "k": 0.4, "d": 0.8, "a": 0.2, "w": 0.3, "p": 0.6, "m": 0.4, "c": 1.4, "l": 1.0,
              "dec": 1.0, "len": 0.8},
}
SPECIFIC = ["d", "a", "w", "p", "m", "k", "c", "l", "g", "dec", "len"]   # the most telling reasons first
MOODS = {                         # mood → (genres it leans toward, genres it leans away from)
    "intense": ({"War", "Thriller", "Crime", "Horror"}, {"Comedy", "Family", "Animation"}),
    "light": ({"Comedy", "Animation", "Family", "Romance", "Adventure"}, {"War", "Horror", "Thriller"}),
    "mind-bending": ({"Mystery", "Science Fiction", "Fantasy", "Thriller"}, {"Family"}),
    "romantic": ({"Romance"}, {"Horror", "War"}),
    "scary": ({"Horror", "Thriller"}, {"Comedy", "Family"}),
    "funny": ({"Comedy"}, {"War", "Horror"}),
}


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


def feedback(ws: Workspace, tmdb_id: int, verdict: str, title: str = "") -> str:
    """'not-for-me' (left out, counts as a dislike), 'seen' (left out) or 'clear' (undo)."""
    verdict = (verdict or "").strip().lower()
    if verdict not in ("not-for-me", "seen", "clear"):
        raise QueryError("`verdict` must be not-for-me, seen or clear.")
    data = _read(ws, "movie-feedback.json", {})
    key = str(int(tmdb_id))
    if verdict == "clear":
        data.pop(key, None)
    else:
        data[key] = {"verdict": verdict, "title": title, "at": time.strftime("%Y-%m-%d")}
    _write(ws, "movie-feedback.json", data)
    return f"Noted: {title or key} → {verdict}."


class Cache:
    """TMDB answers by request, kept for a week (a JSON file in the state folder)."""

    def __init__(self, ws: Workspace, get: Callable[..., dict]):
        self.ws, self.get, self.dirty = ws, get, False
        self.data = _read(ws, "tmdb-cache.json", {})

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
            _write(self.ws, "tmdb-cache.json", self.data)


# -- films as bags of features ----------------------------------------------------------------
def _decade(year) -> str:
    try:
        return f"{int(float(year)) // 10 * 10}s"
    except (TypeError, ValueError):
        return ""


def _length(minutes) -> str:
    if not minutes:
        return ""
    return "short" if minutes < 100 else "long" if minutes >= 135 else "medium"


def film_from_tmdb(d: dict) -> dict:
    """A TMDB movie (with credits and keywords) as a film: what the page shows and what the model reads."""
    year = (d.get("release_date") or "")[:4]
    lang = d.get("original_language") or ""
    language = next((x.get("english_name") for x in d.get("spoken_languages") or [] if x.get("iso_639_1") == lang),
                    "") or lang.upper()
    crew = (d.get("credits") or {}).get("crew") or []
    cast = (d.get("credits") or {}).get("cast") or []
    kw = (d.get("keywords") or {}).get("keywords") or []
    return {"tmdb": d.get("id"), "title": d.get("title") or "", "year": int(year) if year.isdigit() else None,
            "genres": [g["name"] for g in d.get("genres") or []],
            "countries": [c["name"] for c in d.get("production_countries") or []],
            "directors": [c["name"] for c in crew if c.get("job") == "Director"],
            "writers": [c["name"] for c in crew if c.get("job") in ("Screenplay", "Writer")][:3],
            "dop": [c["name"] for c in crew if c.get("job") == "Director of Photography"][:1],
            "composer": [c["name"] for c in crew if c.get("job") == "Original Music Composer"][:1],
            "cast": [c["name"] for c in sorted(cast, key=lambda c: c.get("order", 99))[:5]],
            "keywords": [k["name"] for k in kw][:15],
            "language": language, "runtime": d.get("runtime") or None, "vote": d.get("vote_average"),
            "votes": d.get("vote_count") or 0, "overview": (d.get("overview") or "")[:400],
            "poster": letterboxd.POSTER + d["poster_path"] if d.get("poster_path") else "",
            "link": f"https://www.themoviedb.org/movie/{d.get('id')}"}


def bag(film: dict) -> dict[str, float]:
    """The film's features: "g:Drama", "k:loneliness", "d:Wong Kar-wai"…; within a kind the values
    share one unit, so fifteen keywords don't outweigh one director."""
    out: dict[str, float] = {}
    for kind, values in (("g", film.get("genres")), ("k", film.get("keywords")), ("d", film.get("directors")),
                         ("a", film.get("cast")), ("w", film.get("writers")), ("p", film.get("dop")),
                         ("m", film.get("composer")), ("c", (film.get("countries") or [])[:2]),
                         ("l", [film.get("language")]), ("dec", [_decade(film.get("year"))]),
                         ("len", [_length(film.get("runtime"))])):
        values = [v for v in values or [] if v]
        for v in values:
            out[f"{kind}:{v}"] = 1.0 / math.sqrt(len(values))
    return out


def _vector(b: dict[str, float], weights: dict[str, float]) -> dict[str, float]:
    v = {t: x * weights.get(t.split(":", 1)[0], 0.0) for t, x in b.items()}
    norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
    return {t: x / norm for t, x in v.items() if x}


def _cos(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(t, 0.0) for t, x in a.items())


def _solve(matrix: list[list[float]], rhs: list[list[float]]) -> list[list[float]]:
    """Gauss–Jordan elimination: solves matrix · X = rhs for several right-hand sides at once."""
    n = len(matrix)
    k = len(rhs[0])
    a = [row[:] + r[:] for row, r in zip(matrix, rhs)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(a[r][col]))
        a[col], a[piv] = a[piv], a[col]
        inv = 1.0 / (a[col][col] or 1e-12)
        rowc = a[col]
        for j in range(col, n + k):
            rowc[j] *= inv
        for r in range(n):
            f = a[r][col]
            if r != col and f:
                rr = a[r]
                for j in range(col, n + k):
                    rr[j] -= f * rowc[j]
    return [row[n:] for row in a]


class Model:
    """Kernel ridge regression on your ratings. Which kind of things count most (`PRESETS`) and
    how strongly to regularise are chosen by leave-one-out error, again whenever your ratings
    change (the choice is kept in `settings` between runs while they don't)."""

    def __init__(self, films: list[dict], settings: dict | None = None):
        self.films = films[-MAX_TRAIN:]
        ys = [f["rating"] for f in self.films]
        self.mean = mean(ys) if ys else 3.5
        self.preset, self.lam, self.alpha, self.vectors = "balanced", 1.0, [], []
        self.loo_mae, self.base_mae = None, None
        self.key = hashlib.sha1(json.dumps([(f.get("tmdb"), f["rating"]) for f in self.films]).encode()).hexdigest()
        if len(self.films) < 4:
            return
        self.bags = [bag(f) for f in self.films]
        self.y = [v - self.mean for v in ys]
        self.base_mae = mean(abs(v) for v in self.y)
        if settings and settings.get("key") == self.key and settings.get("preset") in PRESETS:
            self.preset, self.lam, self.loo_mae = settings["preset"], settings["lam"], settings.get("error")
        else:
            # first the kind of things (at a middle λ), then λ for that kind
            scores = {p: self._loo(p, 1.0) for p in PRESETS}
            self.preset = min(scores, key=scores.get)
            by_lam = {lam: (scores[self.preset] if lam == 1.0 else self._loo(self.preset, lam)) for lam in LAMBDAS}
            self.lam = min(by_lam, key=by_lam.get)
            self.loo_mae = by_lam[self.lam]
        self.vectors = [_vector(b, PRESETS[self.preset]) for b in self.bags]
        kernel = [[_cos(a, b) for b in self.vectors] for a in self.vectors]
        n = len(self.y)
        reg = [[kernel[i][j] + (self.lam if i == j else 0.0) for j in range(n)] for i in range(n)]
        self.alpha = [c[0] for c in _solve(reg, [[v] for v in self.y])]

    def _loo(self, preset: str, lam: float) -> float:
        """Leave-one-out mean absolute error, from one solve (the hat matrix's diagonal)."""
        vecs = [_vector(b, PRESETS[preset]) for b in self.bags]
        kernel = [[_cos(a, b) for b in vecs] for a in vecs]
        n, y = len(self.y), self.y
        reg = [[kernel[i][j] + (lam if i == j else 0.0) for j in range(n)] for i in range(n)]
        cols = _solve(reg, [[y[i]] + [1.0 if i == j else 0.0 for j in range(n)] for i in range(n)])
        errs = []
        for i in range(n):
            fitted = sum(kernel[i][j] * cols[j][0] for j in range(n))
            h = sum(kernel[i][j] * cols[j][1 + i] for j in range(n))
            errs.append(abs((y[i] - fitted) / max(1e-6, 1 - h)))
        return mean(errs)

    def settings(self) -> dict:
        return {"key": self.key, "preset": self.preset, "lam": self.lam, "error": self.loo_mae}

    def predict(self, film: dict) -> tuple[float, list[tuple[float, int]]]:
        """(your likely rating, the films you rated that pull it up, strongest first)."""
        if not self.alpha:
            return self.mean, []
        v = _vector(bag(film), PRESETS[self.preset])
        pulls = [(self.alpha[i] * _cos(v, u), i) for i, u in enumerate(self.vectors)]
        score = self.mean + sum(p for p, _ in pulls)
        if isinstance(film.get("vote"), (int, float)) and film.get("vote"):
            score += (film["vote"] - 7.0) * 0.06            # a little of everyone else's opinion
        return score, sorted((p for p in pulls if p[0] > 0.02), reverse=True)

    def why(self, film: dict, pulls: list[tuple[float, int]]) -> list[str]:
        """'Like Happy Together (5★): Wong Kar-wai, Hong Kong'."""
        out = []
        mine = bag(film)
        weights = PRESETS[self.preset]
        for _, i in pulls[:3]:
            other = self.films[i]
            if other["rating"] < self.mean or len(out) == 2:
                continue
            shared = sorted((t for t in set(mine) & set(bag(other)) if not t.startswith(("dec:", "len:"))),
                            key=lambda t: (SPECIFIC.index(t.split(":", 1)[0]), -weights.get(t.split(":", 1)[0], 0)))
            names = ", ".join(t.split(":", 1)[1] for t in shared[:2])
            out.append(f"Like {other['title']} ({other['rating']:g}★)" + (f": {names}" if names else ""))
        return out

    def describe(self) -> dict:
        return {"films": len(self.films), "mean": round(self.mean, 2), "leans_on": self.preset,
                "error": round(self.loo_mae, 2) if self.loo_mae is not None else None,
                "baseline_error": round(self.base_mae, 2) if self.base_mae is not None else None}


# -- the candidates ---------------------------------------------------------------------------
def _norm(title: str) -> str:
    return letterboxd._key(title)


def _details(get: Callable[..., dict], tmdb_id) -> dict | None:
    try:
        return film_from_tmdb(get(f"/movie/{tmdb_id}", {"append_to_response": "credits,keywords"}))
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


def _mood_shift(film: dict, mood: str) -> float:
    if mood not in MOODS:
        return 0.0
    likes, dislikes = MOODS[mood]
    genres = set(film.get("genres") or [])
    hits = len(genres & likes)
    return (0.6 * min(hits, 2) if hits else -0.6) - 0.8 * len(genres & dislikes)


def suggestions(ws: Workspace, mood: str = "", max_runtime: int | None = None, limit: int = 12,
                tmdb: Callable[..., dict] | None = None) -> dict:
    key = letterboxd._env("TMDB_API_KEY")
    raw = tmdb or ((lambda path, params=None: letterboxd.tmdb_get(path, params, key)) if key else None)
    if raw is None:
        raise QueryError("Suggestions need TMDB: set TMDB_API_KEY in the server's .env.")
    get = Cache(ws, raw)
    mood = (mood or "").strip().lower()
    fb = _read(ws, "movie-feedback.json", {})
    try:
        # what you've seen, as TMDB films with your ratings
        seen_rows = _seen(ws)
        seen_titles = {_norm(f["title"]) for f in seen_rows}
        train, seen_ids, by_id = [], set(), {}
        for row in seen_rows:
            tmdb_id = _find(get, row["title"], row.get("year"))
            if not tmdb_id:
                continue
            seen_ids.add(int(tmdb_id))
            if isinstance(row.get("rating"), (int, float)):
                f = _details(get, tmdb_id)
                if f:
                    f.update(rating=float(row["rating"]), title=row["title"])
                    train.append(f)
                    by_id[f["tmdb"]] = f
        # "not for me" counts as a low rating; dismissed and seen ones are left out
        dismissed = {int(k) for k, v in fb.items() if v.get("verdict") in ("not-for-me", "seen")}
        base = mean(f["rating"] for f in train) if train else 3.5
        for k, v in fb.items():
            if v.get("verdict") == "not-for-me" and int(k) not in by_id:
                f = _details(get, k)
                if f:
                    train.append({**f, "rating": min(2.5, base - 1.2)})
        model = Model(train, _read(ws, "movie-model.json", {}))
        _write(ws, "movie-model.json", model.settings())

        def fits(f: dict | None) -> bool:
            return bool(f) and f["tmdb"] not in seen_ids and f["tmdb"] not in dismissed \
                and _norm(f["title"]) not in seen_titles \
                and (not max_runtime or not f.get("runtime") or f["runtime"] <= max_runtime)

        def rate(f: dict) -> dict:
            score, pulls = model.predict(f)
            return {**f, "score": round(score + _mood_shift(f, mood), 2), "base": round(score, 2),
                    "why": model.why(f, pulls)}

        # the watchlist
        watch = []
        for w in load_watchlist(ws)[:300]:
            tmdb_id = _find(get, w["title"], w.get("year"))
            f = _details(get, tmdb_id) if tmdb_id else None
            if fits(f):
                f["link"] = w.get("link") or f["link"]
                watch.append(rate(f))
        watch.sort(key=lambda f: -f["score"])
        watch_ids = {f["tmdb"] for f in watch}

        # new films: recommendations for your best, and your favourite directors' other films
        loved = sorted((f for f in train if f["rating"] >= 4.5 and f["tmdb"] in by_id),
                       key=lambda f: (-f["rating"], f["title"]))[:10]
        because: dict[int, list[int]] = {}
        pool: set[int] = set()
        for f in loved:
            try:
                recs = get(f"/movie/{f['tmdb']}/recommendations", {}).get("results") or []
            except QueryError:
                continue
            because[f["tmdb"]] = [r["id"] for r in recs[:10]]
            pool.update(because[f["tmdb"]])
        directors: Counter = Counter()
        for f in train:
            for d in f["directors"]:
                directors[d] += f["rating"] - model.mean
        top_dirs = [d for d, v in directors.most_common(4) if v > 0]
        by_director: dict[str, list[int]] = {}
        for name in top_dirs:
            try:
                people = get("/search/person", {"query": name}).get("results") or []
                credits = (get(f"/person/{people[0]['id']}/movie_credits", {}).get("crew") or []) if people else []
            except QueryError:
                continue
            by_director[name] = [c["id"] for c in credits
                                 if c.get("job") == "Director" and (c.get("vote_count") or 0) >= 50]
            pool.update(by_director[name])
        pool -= watch_ids
        films = {}
        for tmdb_id in pool:
            f = _details(get, tmdb_id)
            if fits(f):
                films[f["tmdb"]] = rate(f)
    finally:
        get.save()

    ranked = sorted(films.values(), key=lambda f: -f["score"])
    rows = [{"title": "From your watchlist", "kind": "watchlist", "films": watch[:limit]},
            {"title": "Best matches for you", "kind": "best", "films": ranked[:limit]}]
    for f in loved[:3]:
        picks = sorted((films[i] for i in because.get(f["tmdb"], []) if i in films), key=lambda x: -x["score"])
        if len(picks) >= 3:
            rows.append({"title": f"Because you loved {f['title']}", "kind": "because", "films": picks[:limit]})
    for name in top_dirs[:2]:
        picks = sorted((films[i] for i in by_director.get(name, []) if i in films), key=lambda x: -x["score"])
        if len(picks) >= 2:
            rows.append({"title": f"More from {name}", "kind": "director", "films": picks[:limit]})
    genre_ratings = defaultdict(list)
    for f in train:
        for g in f["genres"]:
            genre_ratings[g].append(f["rating"])
    best_genre = max((g for g, v in genre_ratings.items() if len(v) >= 3),
                     key=lambda g: mean(genre_ratings[g]), default="")
    if best_genre:
        picks = [f for f in ranked if best_genre in f["genres"]]
        if len(picks) >= 3:
            rows.append({"title": f"{best_genre} for you", "kind": "genre", "films": picks[:limit]})
    gems = [f for f in ranked if (f.get("votes") or 0) < 1500 and (f.get("vote") or 0) >= 7.2]
    if len(gems) >= 3:
        rows.append({"title": "Hidden gems", "kind": "gems", "films": gems[:limit]})
    classics = [f for f in ranked if f.get("year") and f["year"] < 1970]
    if len(classics) >= 3:
        rows.append({"title": "Classics", "kind": "classics", "films": classics[:limit]})

    # remember what was predicted, to see later how right it was
    log = _read(ws, "movie-predictions.json", {})
    for row in rows:
        for f in row["films"]:
            log.setdefault(str(f["tmdb"]), {"pred": f["base"], "title": f["title"], "at": time.strftime("%Y-%m-%d")})
    _write(ws, "movie-predictions.json", log)
    track = [(v["pred"], by_id[int(k)]["rating"]) for k, v in log.items() if int(k) in by_id]
    info = model.describe()
    info["track"] = {"rated": len(track), "error": round(mean(abs(p - r) for p, r in track), 2) if track else None}
    return {"rows": rows, "model": info, "watchlist_size": len(load_watchlist(ws)),
            "watchlist": watch[:limit], "new": ranked[:limit]}       # the last two for older apps
