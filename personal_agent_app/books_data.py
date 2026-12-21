"""Books: every book in your Books database, with what its ISBN filled in, how far you are in
the ones you're reading, and a few numbers about your reading. Pure functions, tested in tests/."""
from __future__ import annotations

import datetime as dt
import re
from collections import Counter

from .movies_data import _date, _names, _num, _url, _when

SHELVES = [("Reading", "Reading now"), ("Want to read", "Want to read"), ("Finished", "Finished"),
           ("Abandoned", "Abandoned")]
VERDICTS = {"ESSENTIAL": ("Essential", "grass"), "GOOD": ("Good", "blue"), "MEDIUM": ("Medium", "gray"),
            "BAD": ("Bad", "red")}
READING_HABIT = re.compile(r"\bread(ing)?\b.*\bbooks?\b|\bbooks?\b|^read(ing)?$", re.I)


def is_reading_habit(name: str) -> bool:
    """"Read Book", "Reading", "Read books"… but not "Read papers"."""
    return bool(READING_HABIT.search(name or "")) and "paper" not in (name or "").lower()


def books(bundle: dict | None, today: dt.date | None = None) -> list[dict]:
    """Every book: the ones you're reading first (the most recently started first), then the rest
    by when they were finished, then by title."""
    today = today or dt.date.today()
    out = []
    for b in ((bundle or {}).get("rows", {}) or {}).get("Books", []) or []:
        p = b.get("properties", {}) or {}
        pages, page, year = _num(p.get("Pages")), _num(p.get("Current Page")), _num(p.get("Year"))
        started, finished = _date(p.get("Started")), _date(p.get("Finished"))
        status = str(p.get("Status") or "")
        verdict, scheme = VERDICTS.get(str(p.get("Verdict") or "").upper(), ("", "gray"))
        if status == "Finished" and pages:
            page = pages
        pct = int(round(100 * min(page, pages) / pages)) if page and pages else 0
        days = (today - started).days if started and status == "Reading" else None
        out.append({
            "id": b.get("page_id") or b.get("id") or "", "title": b.get("title") or "Untitled", "url": _url(b),
            "author": str(p.get("Author") or ""), "status": status, "verdict": verdict, "scheme": scheme,
            "verdict_raw": str(p.get("Verdict") or ""),
            "category": str(p.get("Category") or "").replace("-", " ").title(),
            "language": str(p.get("Language") or "").title(), "isbn": str(p.get("ISBN") or ""),
            "cover": next((u for u in _names(p.get("Cover")) if u.startswith("https://")), ""),
            "year": int(year) if year else None, "pages": int(pages) if pages else None,
            "page": int(page) if page else None, "pct": pct,
            "subjects": _names(p.get("Subjects")), "why": str(p.get("Why") or ""),
            "started": started.isoformat() if started else "", "finished": finished.isoformat() if finished else "",
            "started_text": _when(started, today), "finished_text": _when(finished, today),
            "days": days,
        })
    rank = {"Reading": 0}
    out.sort(key=lambda x: (rank.get(x["status"], 1), x["status"] != "Reading" and x["finished"] == "",
                            "" if x["status"] == "Reading" else x["title"].lower()))
    reading = sorted((x for x in out if x["status"] == "Reading"), key=lambda x: x["started"] or "0", reverse=True)
    done = sorted((x for x in out if x["status"] != "Reading" and x["finished"]), key=lambda x: x["finished"],
                  reverse=True)
    rest = sorted((x for x in out if x["status"] != "Reading" and not x["finished"]), key=lambda x: x["title"].lower())
    return reading + done + rest


def progress_text(b: dict) -> str:
    """'p. 120 of 340 · 35%', 'p. 120', '340 pages' or ''."""
    if b.get("status") == "Finished":
        return f"{b['pages']} pages" if b.get("pages") else ""
    if b.get("page") and b.get("pages"):
        return f"p. {b['page']} of {b['pages']} · {b['pct']}%"
    if b.get("page"):
        return f"p. {b['page']}"
    return f"{b['pages']} pages" if b.get("pages") else ""


def analyze(bundle: dict | None, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    all_books = books(bundle, today)
    if not all_books:
        return {"has_data": False}
    by_status = Counter(b["status"] for b in all_books)
    finished = [b for b in all_books if b["status"] == "Finished"]
    pages_read = sum(b["pages"] or 0 for b in finished) + sum(b["page"] or 0 for b in all_books
                                                              if b["status"] in ("Reading", "Abandoned"))
    years = Counter(b["finished"][:4] for b in finished if b["finished"])
    span = sorted(years)
    per_year = ([{"year": str(y), "books": years.get(str(y), 0)} for y in range(int(span[0]), today.year + 1)]
                if span else [])
    with_pages = [b["pages"] for b in all_books if b["pages"]]
    days = [(dt.date.fromisoformat(b["finished"]) - dt.date.fromisoformat(b["started"])).days
            for b in finished if b["started"] and b["finished"]]
    tally = lambda key: [{"name": k, "books": v} for k, v in Counter(  # noqa: E731
        b[key] for b in all_books if b[key]).most_common(6)]
    subjects = Counter(s for b in all_books for s in b["subjects"])
    missing_isbn = sum(1 for b in all_books if not b["isbn"])
    missing_details = sum(1 for b in all_books if b["isbn"] and not (b["cover"] and b["pages"]))
    return {
        "has_data": True, "books": all_books, "count": len(all_books),
        "reading": by_status.get("Reading", 0), "finished": len(finished),
        "abandoned": by_status.get("Abandoned", 0), "want": by_status.get("Want to read", 0),
        "this_year": years.get(str(today.year), 0), "pages_read": pages_read,
        "avg_pages": int(round(sum(with_pages) / len(with_pages))) if with_pages else 0,
        "avg_days": int(round(sum(days) / len(days))) if days else 0,
        "per_year": per_year, "categories": tally("category"), "languages": tally("language"),
        "verdicts": [{"name": label, "books": sum(1 for b in all_books if b["verdict"] == label)}
                     for label, _ in VERDICTS.values() if any(b["verdict"] == label for b in all_books)],
        "subjects": [{"name": k, "books": v} for k, v in subjects.most_common(8)],
        "missing_isbn": missing_isbn, "missing_details": missing_details,
    }
