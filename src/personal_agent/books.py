"""Books: details by ISBN, books added and updated as proposals, and what to read next.

    lookup("978-0-684-80122-3")              → {title, authors, year, pages, subjects, cover, …}
    search("Siddharta", "Hesse", "ITALIAN")  → editions with their ISBN, to pick the one you own
    propose_book(ws, isbn=…)                 → a new book, or the details an existing one lacks
    propose_book(ws, book="Siddharta", page=120)   → reading progress (Started, Finished, Status)
    fill_books(ws)                           → details for every book with an ISBN that lacks them
    suggestions(ws)                          → {"rows": [...]}: what to read next

The ISBN is the reliable key: the one printed on the back (the barcode is the ISBN-13) names
your edition, with its cover, page count and language. Details come from Open Library, then from
SBN, the catalogue of the Italian libraries (both free, no key), and covers from Google Books.
Google's own details need a free key (GOOGLE_BOOKS_API_KEY in .env): without one it mostly refuses,
because everyone without a key shares one daily quota. Everything written to Notion goes through the Assistant
Queue: details fill only empty fields, except an ISBN the user gives, which is theirs.

Progress: a page number sets Current Page; the first one also sets Started (and Status Reading);
reaching the last page sets Finished and Status Finished.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import proposals
from .query import QueryError, resolve_database
from .registry import Database
from .values import decode
from .rows import rows_of
from .workspace import Workspace

OPENLIBRARY = "https://openlibrary.org"
GOOGLE = "https://www.googleapis.com/books/v1/volumes"
GOOGLE_COVER = "https://books.google.com/books/content"
SBN = "https://opac.sbn.it/opacmobilegw"        # what ICCU's own app uses; not documented
PROPOSED_BY = "books"
LANGUAGES = {"ita": "ITALIAN", "it": "ITALIAN", "eng": "ENGLISH", "en": "ENGLISH", "fre": "FRENCH", "fr": "FRENCH",
             "ger": "GERMAN", "de": "GERMAN", "spa": "SPANISH", "es": "SPANISH", "por": "PORTUGUESE",
             "pt": "PORTUGUESE", "chi": "CHINESE", "zh": "CHINESE", "jpn": "JAPANESE", "ja": "JAPANESE",
             "rus": "RUSSIAN", "ru": "RUSSIAN", "lat": "LATIN", "la": "LATIN"}
SBN_LANGUAGES = {"ITALIANO": "ITALIAN", "INGLESE": "ENGLISH", "FRANCESE": "FRENCH", "TEDESCO": "GERMAN",
                 "SPAGNOLO": "SPANISH", "PORTOGHESE": "PORTUGUESE", "CINESE": "CHINESE", "GIAPPONESE": "JAPANESE",
                 "RUSSO": "RUSSIAN", "LATINO": "LATIN"}
CODES = {"ITALIAN": "ita", "ENGLISH": "eng", "FRENCH": "fre", "GERMAN": "ger", "SPANISH": "spa"}
VERDICTS = {"essential": 3, "good": 2, "medium": 1}
# Open Library's subjects mix in library housekeeping and other languages; these never help
NOISE = re.compile(r"open library|staff pick|accessible book|protected daisy|lending library|in library|"
                   r"large type|nyt:|long now|reading level|award|translations? into|juvenile|"
                   r"^(autographs|bibliography|books and reading|concordances|criticism and interpretation)$|"
                   r"^fiction, general$|open_syllabus|^general$|^literature$|internet archive", re.I)
FIELDS = {"isbn": ("ISBN",), "cover": ("Cover",), "year": ("Year",), "pages": ("Pages",),
          "subjects": ("Subjects", "Topics"), "author": ("Author", "Authors"), "language": ("Language",),
          "started": ("Started",), "finished": ("Finished",), "page": ("Current Page", "Page"),
          "status": ("Status",), "verdict": ("Verdict", "Rating")}


# -- ISBN ---------------------------------------------------------------------------------------
def isbn13(text: str) -> str:
    """The ISBN-13 of an ISBN-10 or ISBN-13 (dashes and spaces allowed), checksum checked."""
    raw = re.sub(r"[\s\-‐–]", "", str(text or "")).upper()
    if re.fullmatch(r"\d{9}[\dX]", raw):
        total = sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(raw))
        if total % 11:
            raise QueryError(f"{text} isn't a valid ISBN (its check digit doesn't match).")
        core = "978" + raw[:9]
    elif re.fullmatch(r"97[89]\d{10}", raw):
        core = raw[:12]
        if _check13(core) != raw[12]:
            raise QueryError(f"{text} isn't a valid ISBN (its check digit doesn't match).")
        return raw
    else:
        raise QueryError(f"'{text}' isn't an ISBN: it has 10 or 13 digits, and a book's barcode starts with 978 or 979.")
    return core + _check13(core)


def _isbn_language(isbn: str) -> str:
    """The language an ISBN's registration group mostly means: 978-88 Italian, 978-0/1 English…"""
    body = isbn[3:]
    if isbn.startswith("979"):
        return {"10": "FRENCH", "12": "ITALIAN"}.get(body[:2], "")
    for prefix, language in (("88", "ITALIAN"), ("84", "SPANISH"), ("0", "ENGLISH"), ("1", "ENGLISH"),
                             ("2", "FRENCH"), ("3", "GERMAN")):
        if body.startswith(prefix):
            return language
    return ""


def _check13(core: str) -> str:
    return str((10 - sum((3 if i % 2 else 1) * int(c) for i, c in enumerate(core)) % 10) % 10)


# -- the catalogues -----------------------------------------------------------------------------
def _env(name: str) -> str:
    if os.environ.get(name):
        return os.environ[name]
    from .config import REPO_ROOT, _read_env_file
    return _read_env_file(Path(os.environ.get("PERSONAL_AGENT_ENV", REPO_ROOT / ".env"))).get(name, "")


def _http_json(url: str, what: str) -> dict:
    request = urllib.request.Request(url, headers={"Accept": "application/json",
                                                    "User-Agent": "personal-agent (books; personal use)"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.loads(response.read(3_000_000))
    except urllib.error.HTTPError as err:
        raise QueryError(f"{what} answered {err.code}.") from None
    except (OSError, ValueError) as err:
        raise QueryError(f"Couldn't reach {what} ({err}).") from None


def ol_get(path: str, params: dict | None = None) -> dict:
    """One Open Library request (path like /search.json)."""
    return _http_json(f"{OPENLIBRARY}{path}?{urllib.parse.urlencode(params or {})}", "Open Library")


def google_get(params: dict) -> dict:
    """One Google Books request; the key is optional."""
    params = dict(params)
    key = _env("GOOGLE_BOOKS_API_KEY")
    if key:
        params["key"] = key
    return _http_json(f"{GOOGLE}?{urllib.parse.urlencode(params)}", "Google Books")


def sbn_get(path: str, params: dict) -> dict:
    """One request to SBN, the Italian libraries' catalogue (path /search.json or /full.json)."""
    return _http_json(f"{SBN}{path}?{urllib.parse.urlencode(params)}", "SBN")


def google_cover(isbn: str) -> str:
    """The cover Google Books has for an ISBN, or "": it answers with a small "image not
    available" PNG when it has none. (For a number nobody uses it may show another book, so ask
    only for a book a catalogue knows.)"""
    url = f"{GOOGLE_COVER}?{urllib.parse.urlencode({'vid': f'ISBN{isbn}', 'printsec': 'frontcover', 'img': 1, 'zoom': 1})}"
    request = urllib.request.Request(url, headers={"User-Agent": "personal-agent (books; personal use)"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            kind, size = response.headers.get("Content-Type", ""), len(response.read(500_000))
    except OSError:
        return ""
    return url if kind == "image/jpeg" and size > 2000 else ""


def _sbn_title(text: str) -> str:
    """'Così parlò Zarathustra : un libro per tutti / F. Nietzsche ; a cura di …' → the title."""
    title = re.sub(r"[<>*]", "", str(text or "")).split(" / ")[0]
    return re.sub(r"\s+", " ", re.sub(r"\s+:\s+", ": ", title)).strip()


def _sbn_author(text: str) -> str:
    """'Petrarca, Francesco <1304-1374>' → 'Francesco Petrarca'."""
    last, _, first = re.sub(r"<.*?>", "", str(text or "")).partition(",")
    return re.sub(r"\s+", " ", f"{first.strip()} {last.strip()}").strip()


def _sbn_book(isbn: str) -> dict:
    """What SBN knows of an ISBN, in lookup's fields ({} if nothing). A reprint has a record of its
    own: the year is the first one's, and the title the one written with its accents."""
    records = [r for r in sbn_get("/search.json", {"isbn": isbn}).get("briefRecords") or [] if r.get("titolo")]
    if not records:
        return {}
    exact = [r for r in records if re.sub(r"\D", "", r.get("isbn") or "") == isbn] or records
    best = max(exact, key=lambda r: sum(ord(c) > 127 for c in _sbn_title(r["titolo"])))
    years = [y for y in (_year(str(r.get("pubblicazione") or "").rsplit(",", 1)[-1].replace("c", " ")) for r in records) if y]
    try:
        full = sbn_get("/full.json", {"bid": best.get("codiceIdentificativo") or ""})
    except QueryError:
        full = {}
    pages = [int(n) for n in re.findall(r"(\d+)\]?\s*p\b", str(full.get("descrizioneFisica") or ""))]
    language = str(full.get("linguaPubblicazione") or "").strip().upper()
    return {"title": _sbn_title(best["titolo"]), "authors": [a] if (a := _sbn_author(best.get("autorePrincipale"))) else [],
            "year": min(years) if years else None, "pages": max(pages) if pages else None,
            "publisher": str(best.get("pubblicazione") or "").rsplit(",", 1)[0].split(" : ")[-1].strip()[:80],
            "language": SBN_LANGUAGES.get(language, "")}


def _year(text: Any) -> int | None:
    found = re.search(r"\b(1[0-9]{3}|20[0-9]{2})\b", str(text or ""))
    return int(found.group(1)) if found else None


# subjects in other languages that are plain ASCII ("Asesinato", "Novelas francesas", "Budismo")
FOREIGN = re.compile(r"(ción|ciones|zione|zioni|ismo|idad|ità|ität)$|^(novelas?|relatos?|cuentos|romans?|nouvelles|"
                     r"ficci[oó]n|literatura|letteratura|narrativa|asesinato|pescadores|ancianos|poes[ií]a|"
                     r"filosofi[ae]|francesas?|americanas?|aventuras)$", re.I)


def clean_subjects(names: list[str], limit: int = 5) -> list[str]:
    """A few readable subjects: no housekeeping, no subdivisions, English, short, no repeats."""
    out: list[str] = []
    for name in names:
        name = str(name).strip().rstrip(".")
        if not name or NOISE.search(name) or "--" in name or "_" in name or len(name) > 32:
            continue
        if any(ord(c) > 127 for c in name) or any(FOREIGN.search(w) for w in name.split()):
            continue                                       # subjects in other languages
        name = name[0].upper() + name[1:]
        if name.lower() not in (o.lower() for o in out):
            out.append(name.replace(",", ""))
        if len(out) == limit:
            break
    return out


def lookup(isbn: str, get: Callable[..., dict] = ol_get, google: Callable[[dict], dict] | None = google_get) -> dict:
    """What the catalogues know of one edition: {isbn, title, authors, year, pages, publisher,
    subjects, cover, language, link, source}. Raises QueryError when nobody knows it."""
    isbn = isbn13(isbn)
    found: dict[str, Any] = {"isbn": isbn, "title": "", "authors": [], "year": None, "pages": None, "publisher": "",
                             "subjects": [], "cover": "", "language": "", "link": "", "source": []}
    silent: list[str] = []                         # catalogues that didn't answer
    try:
        data = get("/api/books", {"bibkeys": f"ISBN:{isbn}", "format": "json", "jscmd": "data"}).get(f"ISBN:{isbn}")
    except QueryError:
        data, silent = None, ["Open Library"]
    if data:
        found.update(title=": ".join(x for x in (data.get("title"), data.get("subtitle")) if x),
                     authors=[a["name"] for a in data.get("authors") or [] if a.get("name")],
                     year=_year(data.get("publish_date")), pages=data.get("number_of_pages"),
                     publisher=", ".join(p["name"] for p in data.get("publishers") or [] if p.get("name"))[:80],
                     subjects=clean_subjects([s["name"] for s in data.get("subjects") or [] if s.get("name")]),
                     cover=(data.get("cover") or {}).get("large") or (data.get("cover") or {}).get("medium") or "",
                     link=(data.get("url") or "").replace("http://", "https://"))
        found["source"].append("Open Library")
        try:                                       # the edition record: language, and pages more often
            edition = get(f"/isbn/{isbn}.json", {})
            langs = [lang.get("key", "").rsplit("/", 1)[-1] for lang in edition.get("languages") or []]
            if langs:
                found["language"] = LANGUAGES.get(langs[0], langs[0].upper())
            if not found["pages"] and edition.get("number_of_pages"):
                found["pages"] = edition["number_of_pages"]
        except QueryError:
            pass
    if not all(found[k] for k in ("title", "authors", "year", "pages", "language")):
        try:
            known = _sbn_book(isbn)
        except QueryError:
            known, silent = {}, [*silent, "SBN"]
        for k, value in known.items():
            if not found[k] and value:
                found[k] = value
        if known.get("title", "").isascii() is False and _key(known["title"].split(":")[0]) == _key(found["title"]):
            found["title"] = known["title"]        # "Cosi parlo Zarathustra" with its accents
        if known:
            found["source"].append("SBN")
    if google is not None and not all(found[k] for k in ("title", "pages", "cover", "language", "subjects")):
        try:
            items = google({"q": f"isbn:{isbn}"}).get("items") or []
        except QueryError:
            items, silent = [], [*silent, "Google Books"]
        if items:
            v = items[0].get("volumeInfo") or {}
            image = (v.get("imageLinks") or {})
            image = image.get("thumbnail") or image.get("smallThumbnail") or ""
            image = image.replace("http://", "https://").replace("&edge=curl", "")
            fill = {"title": " ".join(x for x in (v.get("title"), v.get("subtitle")) if x),
                    "authors": v.get("authors") or [], "year": _year(v.get("publishedDate")),
                    "pages": v.get("pageCount") or None, "publisher": v.get("publisher") or "",
                    "subjects": clean_subjects(v.get("categories") or []), "cover": image,
                    "language": LANGUAGES.get(v.get("language") or "", (v.get("language") or "").upper()),
                    "link": v.get("infoLink") or ""}
            for k, value in fill.items():
                if not found[k] and value:
                    found[k] = value
            found["source"].append("Google Books")
    if not found["language"]:                       # the ISBN's group says where it was published
        found["language"] = _isbn_language(isbn)
    if not found["title"]:
        asked = [c for c in ("Open Library", "SBN", "Google Books") if c not in silent and (c != "Google Books" or google)]
        raise QueryError((f"Not found: ISBN {isbn} isn't in {' or '.join(asked)}. " if asked else f"ISBN {isbn}: ")
                         + (f"{' and '.join(silent)} didn't answer. " if silent else "")
                         + "Check the number, or add the book by hand in Notion."
                         + (" A free key for Google Books (GOOGLE_BOOKS_API_KEY in the server's .env) adds one more place to look."
                            if "Google Books" in silent and not _env("GOOGLE_BOOKS_API_KEY") else ""))
    if not found["cover"]:
        found["cover"] = google_cover(isbn)
    if not found["subjects"]:                       # they belong to the work: another edition's will do
        found["subjects"] = _work_subjects(found["title"], found["authors"], get)
    found["title"] = found["title"][:1].upper() + found["title"][1:]
    return found


def _work_subjects(title: str, authors: list[str], get: Callable[..., dict]) -> list[str]:
    surname = _surname(authors[0]) if authors else ""
    if not surname:
        return []
    try:
        docs = get("/search.json", {"q": f"{title.split(':')[0]} {surname}", "limit": 3, "fields": "author_name,subject"}).get("docs")
    except QueryError:
        return []
    for doc in docs or []:
        if any(_key(_surname(a)) == _key(surname) for a in doc.get("author_name") or []):
            return clean_subjects(doc.get("subject") or [])
    return []


def _sbn_search(title: str, surname: str, limit: int) -> list[dict]:
    """Italian editions of a title, one per ISBN."""
    data = sbn_get("/search.json", {"any": f"{title} {surname}".strip(), "type": 0, "start": 0, "rows": 40})
    out: dict[str, dict] = {}
    for r in data.get("briefRecords") or []:
        if r.get("tipo") != "Testo a stampa" or (surname and _key(surname) not in _key(r.get("autorePrincipale"))):
            continue
        try:
            isbn = isbn13(r.get("isbn") or "")
        except QueryError:
            continue
        place, _, year = str(r.get("pubblicazione") or "").rpartition(",")
        out.setdefault(isbn, {"isbn": isbn, "title": _sbn_title(r.get("titolo")),
                              "authors": [a] if (a := _sbn_author(r.get("autorePrincipale"))) else [],
                              "year": _year(year.replace("c", " ")), "first_year": None,
                              "publisher": place.split(" : ")[-1].strip()[:60], "language": _isbn_language(isbn), "cover": ""})
    return list(out.values())[:limit]


def search(title: str, author: str = "", language: str = "", get: Callable[..., dict] = ol_get,
           limit: int = 6) -> list[dict]:
    """Editions that match a title (and author, and language): one per work, each with an ISBN,
    so the user can pick the edition they own. Authors may be given as "A. Camus"."""
    surname = _surname(author)
    params = {"q": f"{title} {surname}".strip(), "limit": limit,
              "fields": "key,title,author_name,first_publish_year,cover_i,editions,editions.key,editions.title,"
                        "editions.isbn,editions.language,editions.publish_date,editions.publisher,"
                        "editions.cover_i,editions.number_of_pages_median"}
    if language:
        params["lang"] = CODES.get(language.upper(), language.lower())[:3]
    italian = language.upper() in ("ITALIAN", "ITA", "IT")
    try:
        docs = get("/search.json", params).get("docs") or []
    except QueryError:
        if not italian:
            raise
        docs = []
    out = []
    for doc in docs:
        for ed in (doc.get("editions") or {}).get("docs") or []:
            isbns = [i for i in ed.get("isbn") or [] if re.fullmatch(r"97[89]\d{10}|\d{9}[\dX]", i)]
            if not isbns:
                continue
            try:
                isbn = isbn13(next((i for i in isbns if len(i) == 13), isbns[0]))
            except QueryError:
                continue
            cover = ed.get("cover_i") or doc.get("cover_i")
            out.append({"isbn": isbn, "title": ed.get("title") or doc.get("title") or "",
                        "authors": doc.get("author_name") or [], "year": _year((ed.get("publish_date") or [""])[0]),
                        "first_year": doc.get("first_publish_year"),
                        "publisher": ", ".join(ed.get("publisher") or [])[:60],
                        "language": LANGUAGES.get((ed.get("language") or [""])[0], ""),
                        "cover": f"https://covers.openlibrary.org/b/id/{cover}-M.jpg" if cover else ""})
    if italian or not out:                          # Open Library has few Italian editions
        try:
            covers = {e["isbn"]: e["cover"] for e in out}
            # the title as given first; what Open Library has after
            editions = sorted(_sbn_search(title, surname, 40), key=lambda e: not _key(e["title"]).startswith(_key(title)))
            out = [e | {"cover": covers.get(e["isbn"], "")} for e in editions[:limit]] + out
        except QueryError:
            pass
    return list({e["isbn"]: e for e in reversed(out)}.values())[::-1]


# -- Books in Notion ----------------------------------------------------------------------------
def _prop(db: Database, *names: str) -> str | None:
    wanted = {re.sub(r"[^a-z]", "", n.lower()) for n in names}
    return next((p.name for p in db.properties if re.sub(r"[^a-z]", "", p.name.lower()) in wanted), None)


def _key(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _surname(author: str) -> str:
    """'A. Camus' → 'Camus'; 'Albert Camus' → 'Camus'."""
    parts = [p for p in re.split(r"[\s.]+", str(author or "").split(",")[0]) if len(p) > 1]
    return parts[-1] if parts else ""


def _books(ws: Workspace) -> tuple[Database, dict[str, str], list[dict]]:
    """(Books, property names by role, its rows with their values)."""
    db = resolve_database(ws.registry(), "Books")
    names = {role: _prop(db, *cands) for role, cands in FIELDS.items()}
    names = {role: n for role, n in names.items() if n}
    names["title"] = next((p.name for p in db.properties if p.type == "title"), "Name")
    rows = []
    for page in rows_of(ws, db):
        props = page["properties"]
        row: dict[str, Any] = {"id": page["id"]}
        for role, name in names.items():
            value = decode(props[name]) if name in props else None
            if isinstance(value, dict):                 # dates
                value = (value.get("start") or "")[:10]
            row[role] = value
        rows.append(row)
    return db, names, rows


def _find(rows: list[dict], book: str) -> dict | None:
    ref = str(book or "").strip()
    pid = ref.replace("-", "").lower()
    for row in rows:
        if row["id"].replace("-", "").lower() == pid:
            return row
    key = _key(ref)
    return next((r for r in rows if _key(r.get("title")) == key), None)


def _empty(value: Any) -> bool:
    return value in (None, "", [])


def _detail_props(names: dict[str, str], row: dict | None, d: dict) -> dict:
    """Notion values from catalogue details, only where the book has none."""
    out: dict[str, Any] = {}
    wanted = {"cover": [d["cover"]] if d.get("cover") else None, "year": d.get("year"),
              "pages": int(d["pages"]) if d.get("pages") else None, "subjects": d.get("subjects") or None,
              "author": ", ".join(d.get("authors") or []) or None, "language": d.get("language") or None}
    for role, value in wanted.items():
        if value is not None and role in names and (row is None or _empty(row.get(role))):
            out[names[role]] = value
    return out


def propose_book(ws: Workspace, isbn: str = "", book: str = "", page: int | None = None, status: str = "",
                 verdict: str = "", date: str = "", dry_run: bool = False, reason: str = "",
                 get: Callable[..., dict] = ol_get, google: Callable[[dict], dict] | None = google_get,
                 save: bool = False) -> str:
    """Propose a book (by ISBN) or changes to one: the catalogue's details where it has none, an
    ISBN, a page reached, a status or a verdict. Nothing is written until approved, or at
    once with `save` (the user pressed Save in an app)."""
    if not isbn and not book:
        raise QueryError("Give an `isbn` (to add a book or fill its details) or a `book` to update.")
    db, names, rows = _books(ws)
    when = date or dt.date.today().isoformat()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", when):
        raise QueryError("`date` must be YYYY-MM-DD.")
    details = lookup(isbn, get, google) if isbn else None
    row = _find(rows, book) if book else None
    if book and row is None:
        raise QueryError(f"No book called '{book}' in Books.")
    if row is None and details:
        row = next((r for r in rows if r.get("isbn") and _isbn_or_none(r["isbn"]) == details["isbn"]), None)
    props: dict[str, Any] = {}
    notes = []
    if details:
        if row is None:
            props[names["title"]] = details["title"]
            if "status" in names:
                props[names["status"]] = "Want to read"
        if "isbn" in names and (row is None or _isbn_or_none(row.get("isbn") or "") != details["isbn"]):
            props[names["isbn"]] = details["isbn"]
        props.update(_detail_props(names, row, details))
        notes.append(f"details from {' and '.join(details['source'])} for ISBN {details['isbn']}")
    current_status = (row or {}).get("status") or props.get(names.get("status", ""), "")
    pages = (row or {}).get("pages") or (details or {}).get("pages")
    if page is not None:
        if "page" not in names:
            raise QueryError("Books has no 'Current Page' (number) property.")
        page = max(0, int(page))
        if pages and page >= pages:
            page = int(pages)
            status = status or "Finished"
        props[names["page"]] = page
        if page > 0 and "started" in names and _empty((row or {}).get("started")):
            props[names["started"]] = when
        if page > 0 and not status and current_status in ("", "Want to read", None):
            status = "Reading"
        notes.append(f"page {page}" + (f" of {int(pages)}" if pages else ""))
    if status and status != current_status:          # dates only move with a change of status
        if "status" not in names:
            raise QueryError("Books has no Status property.")
        props[names["status"]] = status
        if status == "Finished" and "finished" in names and _empty((row or {}).get("finished")):
            props[names["finished"]] = when
        if status == "Reading" and "started" in names and _empty((row or {}).get("started")) \
                and names["started"] not in props:
            props[names["started"]] = when
        notes.append(status.lower())
    if verdict:
        if "verdict" not in names:
            raise QueryError("Books has no Verdict property.")
        props[names["verdict"]] = verdict
        notes.append(f"verdict {verdict}")
    if not props:
        return f"Nothing to change: {(row or {}).get('title') or details['title']} already has all of that."
    title = (row or {}).get("title") or details["title"]
    why = (reason.strip() + " — " if reason.strip() else "") + f"{title}: " + ", ".join(notes)
    change = {"operation": "CREATE", "database": db.name, "properties": props} if row is None else \
        {"operation": "UPDATE", "database": db.name, "item": row["id"], "properties": props}
    if details:                                    # catalogue values may need new options (Subjects, Language)
        change["new_options"] = True
    if save:
        return proposals.save(ws, [change], why, source="import" if details else "me", proposed_by=PROPOSED_BY)
    return proposals.propose(ws, [change], why, source="import" if details else "me",
                             proposed_by=PROPOSED_BY, dry_run=dry_run)


def _isbn_or_none(text: str) -> str | None:
    try:
        return isbn13(text)
    except QueryError:
        return None


def fill_books(ws: Workspace, dry_run: bool = False, get: Callable[..., dict] = ol_get,
               google: Callable[[dict], dict] | None = google_get) -> str:
    """Propose the details every book with an ISBN lacks (cover, year, pages, subjects, author,
    language), one batch. Books without an ISBN are listed so the user can add theirs."""
    db, names, rows = _books(ws)
    changes, lines, missing = [], [], []
    for row in rows:
        isbn = _isbn_or_none(row.get("isbn") or "")
        if not isbn:
            missing.append(row.get("title") or "Untitled")
            continue
        try:
            d = lookup(isbn, get, google)
        except QueryError:
            lines.append(f"- {row.get('title')}: no catalogue knows ISBN {isbn}")
            continue
        props = _detail_props(names, row, d)
        if props:
            changes.append({"operation": "UPDATE", "database": db.name, "item": row["id"], "properties": props,
                            "new_options": True})
            lines.append(f"- {row.get('title')}: " + ", ".join(props))
    out = []
    if changes:
        out.append(proposals.propose(ws, changes, "Book details from Open Library / Google Books, by ISBN:\n"
                                     + "\n".join(lines), source="import", proposed_by=PROPOSED_BY, dry_run=dry_run))
    else:
        out.append("Every book with an ISBN already has its details." + ("\n" + "\n".join(lines) if lines else ""))
    if missing:
        out.append(f"No ISBN yet ({len(missing)}): " + ", ".join(missing))
    return "\n\n".join(out)


# -- what to read next --------------------------------------------------------------------------
GENERIC = {"fiction", "literature", "nonfiction", "non-fiction", "novel", "novels", "classics", "classic", "general",
           "literature and fiction (general)", "english literature", "american fiction", "english fiction",
           "fiction general", "french", "italian fiction", "early works to 1800", "new york times bestseller",
           "romans", "nouvelles", "translations", "large type books", "history and criticism"}
YOUNG = re.compile(r"juvenile|children|young adult|picture book|comic|manga|graphic novel|school stories|"
                   r"stories in rhyme|fantasy fiction", re.I)


def _work(doc: dict) -> dict:
    """A work from a search, titled as its English edition (empty when Open Library has none)."""
    cover = doc.get("cover_i")
    pages = doc.get("number_of_pages_median")
    edition = next(iter((doc.get("editions") or {}).get("docs") or []), {})
    title = edition.get("title") if "eng" in (edition.get("language") or []) else ""
    raw = [str(x) for x in doc.get("subject") or []]
    return {"key": doc.get("key") or "", "title": _tidy(title), "young": any(YOUNG.search(x) for x in raw),
            "raw_subjects": {x.lower().replace(",", "") for x in raw}, "authors": doc.get("author_name") or [],
            "year": doc.get("first_publish_year"), "pages": pages, "isbn": "",
            "subjects": clean_subjects(doc.get("subject") or [], 4),
            "cover": f"https://covers.openlibrary.org/b/id/{cover}-L.jpg" if cover else "",
            "rating": round(doc["ratings_average"], 2) if doc.get("ratings_average") else None,
            "ratings": doc.get("ratings_count") or 0,
            "link": f"{OPENLIBRARY}{doc['key']}" if doc.get("key") else ""}


WORK_FIELDS = "key,title,author_name,first_publish_year,cover_i,ratings_average,ratings_count,subject," \
              "number_of_pages_median,language,editions,editions.title,editions.language"


SMALL = {"a", "an", "and", "the", "of", "in", "on", "at", "to", "for", "by", "or", "nor", "but", "with", "from"}


def _tidy(title: str) -> str:
    """'the rebel;' → 'The Rebel' (catalogue titles are often lower-case, with trailing marks)."""
    title = re.sub(r"[\s;:/,.]+$", "", str(title or "").strip())
    if title and title == title.lower() or (title and sum(w[:1].isupper() for w in title.split()) <= 1):
        words = title.split()
        title = " ".join(w if (i and w.lower() in SMALL) or not w[:1].isalpha() else w[:1].upper() + w[1:]
                         for i, w in enumerate(words))
    return title


def _resolve(cache: Callable[..., dict], title: str, author: str) -> dict:
    """The Open Library work a book of yours is (whatever its language): {key, subjects}."""
    surname = _key(_surname(author))
    try:
        docs = cache("/search.json", {"q": f"{title} {_surname(author)}".strip(), "limit": 5,
                                      "fields": "key,title,author_name,subject"}).get("docs") or []
    except QueryError:
        return {}
    for doc in docs:
        first = _key((doc.get("author_name") or [""])[0])
        if not surname or surname in first:
            return {"key": doc.get("key") or "", "subjects": clean_subjects(doc.get("subject") or [], 8)}
    return {}


def suggestions(ws: Workspace, limit: int = 12, get: Callable[..., dict] | None = None) -> dict:
    """Three rows: your Want to read shelf, more by the authors you rated highest, and well-loved
    books in the subjects of the books you liked; each film-like entry with `why`."""
    from .films import Cache
    cache = Cache(ws, get or ol_get, name="openlibrary-cache.json")
    try:
        _, _, rows = _books(ws)
        read_keys = {_key(r.get("title")) for r in rows}
        # each of your books as an Open Library work: translations match, and subjects come along
        for r in rows:
            r["work"] = _resolve(cache, r.get("title") or "", r.get("author") or "")
            if not r.get("subjects"):
                r["subjects"] = r["work"].get("subjects") or []
        read_works = {r["work"]["key"] for r in rows if r["work"].get("key")}
        read_surnames = {}
        for r in rows:
            weight = VERDICTS.get(str(r.get("verdict") or "").lower(), 0)
            s = _surname(r.get("author") or "")
            if s and weight >= 2:
                read_surnames.setdefault(s, []).append(r)

        def unread(w: dict) -> bool:
            """Not in Books (in any language, typos and all), with an English edition, a cover
            and a sane title (works without these are mostly obscure editions)."""
            k = _key(w["title"])
            return bool(k) and bool(w["cover"]) and len(w["title"]) <= 70 and not w["young"] \
                and w["key"] not in read_works and not any(_like(r, k) for r in read_keys)

        # 1. the shelf
        shelf = []
        for r in rows:
            if r.get("status") != "Want to read":
                continue
            entry = {"key": r["id"], "title": r.get("title") or "", "authors": [r.get("author") or ""],
                     "year": r.get("year"), "pages": r.get("pages"), "isbn": r.get("isbn") or "",
                     "subjects": r.get("subjects") or [], "cover": (r.get("cover") or [""])[0]
                     if isinstance(r.get("cover"), list) else (r.get("cover") or ""),
                     "rating": None, "ratings": 0, "link": "", "why": ["On your Want to read shelf"], "score": 0}
            if not entry["cover"]:
                try:
                    hits = search(entry["title"], r.get("author") or "", "", cache, 1)
                    entry["cover"] = hits[0]["cover"].replace("-M.jpg", "-L.jpg") if hits else ""
                except QueryError:
                    pass
            shelf.append(entry)

        # 2. more by the authors you rated highest
        by_author = []
        for surname, liked in sorted(read_surnames.items(), key=lambda kv: -max(
                VERDICTS.get(str(b.get("verdict")).lower(), 0) for b in kv[1]))[:6]:
            best = max(liked, key=lambda b: VERDICTS.get(str(b.get("verdict")).lower(), 0))
            try:
                docs = cache("/search.json", {"author": surname, "sort": "rating", "limit": 15,
                                              "lang": "en", "fields": WORK_FIELDS}).get("docs") or []
            except QueryError:
                continue
            for doc in docs:
                w = _work(doc)
                if _key(surname) not in _key((w["authors"] or [""])[0]) or w["ratings"] < 10 or not unread(w):
                    continue
                verdict = str(best.get("verdict")).capitalize()
                w["why"] = [f"You rated {best.get('title')} {verdict}"]
                w["score"] = VERDICTS.get(str(best.get("verdict")).lower(), 0) + (w["rating"] or 3.5) / 5
                by_author.append(w)
        by_author = _dedupe(sorted(by_author, key=lambda w: -w["score"]), per_author=2)

        # 3. well-loved in your subjects: the subjects your liked books share, weighted by verdict
        profile: Counter = Counter()
        books_with: dict[str, list[str]] = {}
        names: dict[str, str] = {}
        for r in rows:
            weight = VERDICTS.get(str(r.get("verdict") or "").lower(), 0)
            if weight < 2:
                continue
            for subject in r.get("subjects") or []:
                low = subject.lower().replace(",", "")
                if low in GENERIC:
                    continue
                profile[low] += weight
                books_with.setdefault(low, []).append(r.get("title") or "")
                names.setdefault(low, subject)
        shared = sorted((s for s in profile if len(books_with[s]) >= 2), key=lambda s: (-profile[s], s))
        queries = (shared or sorted(profile, key=lambda s: (-profile[s], s)))[:4]
        shown = {w["key"] for w in by_author[:limit]}
        pool: dict[str, dict] = {}
        for subject in queries:
            try:
                docs = cache("/search.json", {"subject": subject, "sort": "rating", "limit": 40,
                                              "lang": "en", "fields": WORK_FIELDS}).get("docs") or []
            except QueryError:
                continue
            for doc in docs:
                w = _work(doc)
                if w["ratings"] < 40 or not unread(w) or w["key"] in shown or w["key"] in pool:
                    continue
                hits = sorted((s for s in w["raw_subjects"] if s in profile), key=lambda s: (-profile[s], s))
                if len(hits) < 2:                  # one shared subject is too thin a reason
                    continue
                w["score"] = sum(profile[s] for s in hits) / 3 + (w["rating"] or 3.5) / 5
                w["why"] = [f"{names[hits[0]]} and {names[hits[1]].lower()}, like {books_with[hits[0]][0]}"]
                pool[w["key"]] = w
        in_subjects = _dedupe(sorted(pool.values(), key=lambda w: -w["score"]), per_author=1)
        weights = profile
    finally:
        cache.save()
    for w in by_author + in_subjects:                 # internal: not for the answer
        w.pop("raw_subjects", None)
        w.pop("young", None)
    rows_out = [{"title": "Up next on your shelf", "kind": "shelf", "books": shelf[:limit]},
                {"title": "More by authors you love", "kind": "authors", "books": by_author[:limit]},
                {"title": "Well-loved in your subjects", "kind": "subjects", "books": in_subjects[:limit]}]
    return {"rows": rows_out,
            "note": "" if weights else "Add ISBNs so your books get subjects: the third row needs them."}


def _like(a: str, b: str) -> bool:
    """The same title, give or take a typo or a subtitle ('the myth of sysyphus' ~ 'the myth of
    sisyphus and other essays')."""
    import difflib
    if not a or not b:
        return False
    short, long_ = sorted((a, b), key=len)
    return short == long_ or difflib.SequenceMatcher(None, short, long_[:len(short) + 2]).ratio() >= 0.86


def _dedupe(works: list[dict], per_author: int) -> list[dict]:
    out, seen, authors = [], set(), Counter()
    for w in works:
        k = w["key"] or _key(w["title"])
        a = _key((w["authors"] or [""])[0])
        if k in seen or _key(w["title"]) in seen or authors[a] >= per_author:
            continue
        seen.update({k, _key(w["title"])})
        authors[a] += 1
        out.append(w)
    return out
