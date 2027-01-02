"""Movies: every film in your Movies database, with what the Letterboxd sync and TMDB filled
in, and a few numbers about your watching. Pure functions, tested in tests/."""
from __future__ import annotations

import datetime as dt
import re
from collections import Counter, defaultdict
from statistics import mean


def _url(r: dict) -> str:
    pid = (r.get("page_id") or "").replace("-", "")
    return f"https://www.notion.so/{pid}" if re.fullmatch(r"[0-9a-f]{32}", pid) else ""


def _names(value) -> list[str]:
    if isinstance(value, list):
        return [str(v) for v in value if v and not str(v).startswith("(unknown ")]             # (linked to something deleted)
    return [str(value)] if value else []


def _num(value) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _date(value) -> dt.date | None:
    start = value.get("start") if isinstance(value, dict) else value
    try:
        return dt.date.fromisoformat(str(start)[:10]) if start else None
    except ValueError:
        return None


def stars(rating) -> str:
    """4 → ★★★★, 3.5 → ★★★½."""
    r = _num(rating)
    if r is None:
        return ""
    return "★" * int(r) + ("½" if r - int(r) >= 0.5 else "")


def _when(day: dt.date | None, today: dt.date) -> str:
    if day is None:
        return ""
    return f"{day.day} {day:%b}" + (f" {day.year}" if day.year != today.year else "")


def films(bundle: dict | None, today: dt.date | None = None) -> list[dict]:
    """Every film, the latest watched first (films without a date at the end)."""
    today = today or dt.date.today()
    out = []
    for m in ((bundle or {}).get("rows", {}) or {}).get("Movies", []) or []:
        p = m.get("properties", {}) or {}
        last, first = _date(p.get("Last Watched")), _date(p.get("First Watched"))
        year, runtime, rating = _num(p.get("Year")), _num(p.get("Runtime")), _num(p.get("Rating"))
        times = _num(p.get("Times Watched"))
        directors = _names(p.get("Director"))
        out.append({
            "id": m.get("page_id") or m.get("id") or "", "title": m.get("title") or "Untitled", "url": _url(m),
            "poster": next((u for u in _names(p.get("Poster")) if u.startswith("https://")), ""),
            "year": int(year) if year else 0, "year_text": str(int(year)) if year else "",
            "directors": ", ".join(directors), "director_list": directors,
            "countries": ", ".join(_names(p.get("Country"))), "genres": ", ".join(_names(p.get("Genres"))),
            "genre_list": _names(p.get("Genres")), "language": str(p.get("Original Language") or ""),
            "runtime": int(runtime) if runtime else 0, "runtime_text": f"{int(runtime)} min" if runtime else "",
            "rating": rating or 0.0, "stars": stars(rating),
            "last": _when(last, today), "last_iso": last.isoformat() if last else "",
            "first": _when(first, today), "times": int(times) if times else (1 if last else 0),
            "rewatched": bool(times and times > 1),
            "comment": str(p.get("Comment") or ""),
            "meta": " · ".join(x for x in [str(int(year)) if year else "", ", ".join(directors),
                                           f"{int(runtime)} min" if runtime else ""] if x),
        })
    dated = sorted((f for f in out if f["last_iso"]), key=lambda f: f["last_iso"], reverse=True)
    return dated + sorted((f for f in out if not f["last_iso"]), key=lambda f: f["title"].lower())


def _bars(counter: Counter, top: int, key: str = "name") -> list[dict]:
    return [{key: k, "films": n} for k, n in counter.most_common(top)]


def analyze(bundle: dict | None, today: dt.date | None = None) -> dict:
    """The Movies page: the films and the numbers about them."""
    today = today or dt.date.today()
    fs = films(bundle, today)
    if not fs:
        return {"has_data": False, "films": []}
    rated = [f["rating"] for f in fs if f["rating"]]
    runtimes = [f["runtime"] for f in fs if f["runtime"]]
    watches = sum(f["times"] for f in fs)
    month = f"{today:%Y-%m}"
    per_month = Counter(f["last_iso"][:7] for f in fs if f["last_iso"])
    months, d = [], today.replace(day=1)
    for _ in range(12):
        months.append({"month": f"{d:%b}", "films": per_month.get(f"{d:%Y-%m}", 0)})
        d = (d - dt.timedelta(days=1)).replace(day=1)
    while months and months[-1]["films"] == 0:          # start at the first month with a film
        months.pop()
    genres = Counter(g for f in fs for g in f["genre_list"])
    decades = Counter(f"{f['year'] // 10 * 10}s" for f in fs if f["year"])
    by_director: dict[str, list[float]] = defaultdict(list)
    for f in fs:
        for who in f["director_list"]:
            by_director[who].append(f["rating"])
    directors = sorted(by_director.items(), key=lambda kv: (-len(kv[1]), -(mean(kv[1]) if kv[1] else 0), kv[0]))
    languages = Counter(f["language"] for f in fs if f["language"])
    best = sorted((f for f in fs if f["rating"]), key=lambda f: (-f["rating"], f["title"]))
    return {
        "has_data": True,
        "films": fs,
        "count": len(fs),
        "watches": watches,
        "rewatched": sum(1 for f in fs if f["rewatched"]),
        "avg": f"{mean(rated):.1f}" if rated else "–",
        "hours": f"{sum(runtimes) / 60:.0f}" if runtimes else "–",
        "avg_runtime": f"{mean(runtimes):.0f}" if runtimes else "–",
        "this_month": per_month.get(month, 0),
        "per_month": months[::-1],
        "ratings": [{"stars": "★" * s, "films": sum(1 for r in rated if int(r) == s)} for s in range(5, 0, -1)],
        "genres": _bars(genres, 8),
        "decades": [{"name": k, "films": decades[k]} for k in sorted(decades)],
        "directors": [{"name": who, "films": len(rs), "avg": stars(round(mean(rs) * 2) / 2) if any(rs) else ""}
                      for who, rs in directors[:6]],
        "languages": _bars(languages, 6),
        "favourites": [f["title"] for f in best[:3]],
    }
