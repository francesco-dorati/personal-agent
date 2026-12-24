"""Offline tests for books: details by ISBN, proposals for Books, what to read next."""
from __future__ import annotations

import tempfile
import unittest
from unittest import mock

import test_proposals as tp
from personal_agent import books
from personal_agent.query import QueryError

BOOKS = "b0" * 16
if not any(d.data_source_id == BOOKS for d in tp.REGISTRY.databases):
    _types = {"Name": "title", "Author": "rich_text", "Status": "status", "Verdict": "select", "Category": "select",
              "Language": "select", "ISBN": "rich_text", "Cover": "files", "Year": "number", "Pages": "number",
              "Subjects": "multi_select", "Started": "date", "Finished": "date", "Current Page": "number"}
    _options = {"Status": ["Want to read", "Reading", "Finished", "Abandoned"], "Verdict": ["MEDIUM", "GOOD", "ESSENTIAL"],
                "Language": ["ENGLISH", "ITALIAN"], "Category": ["FICTION", "PHILOSOPHY"]}
    tp.REGISTRY.databases.append(tp.database("Books", ["Collections"], BOOKS,
                                             [tp.prop(n, k, _options.get(n, ())) for n, k in _types.items()]))
    tp.TYPES[BOOKS] = _types

OLD_MAN = {"title": "The old man and the sea", "authors": [{"name": "Ernest Hemingway"}], "number_of_pages": 127,
           "publish_date": "1995", "publishers": [{"name": "Simon & Schuster"}],
           "subjects": [{"name": "Fishers"}, {"name": "Open Library Staff Picks"}, {"name": "Ameriška književnost"},
                        {"name": "Fiction"}, {"name": "open_syllabus_project"}, {"name": "Male friendship"}],
           "cover": {"large": "https://covers.openlibrary.org/b/id/1-L.jpg"}, "url": "http://openlibrary.org/books/OL1M"}
SIDDHARTHA = {"title": "Siddhartha", "authors": [{"name": "Hermann Hesse"}], "publish_date": "1973",
              "subjects": [{"name": "Buddhism"}], "cover": {"large": "https://covers.openlibrary.org/b/id/2-L.jpg"}}


def ol(path, params=None):
    params = params or {}
    if path == "/api/books":
        isbn = params["bibkeys"][5:]
        found = {"9780684801223": OLD_MAN, "9788845901843": SIDDHARTHA}.get(isbn)
        return {params["bibkeys"]: found} if found else {}
    if path.startswith("/isbn/"):
        return {"9780684801223": {"languages": [{"key": "/languages/eng"}]},
                "9788845901843": {"number_of_pages": 197}}.get(path[6:-5], {})
    if path == "/search.json":
        if params.get("author") == "Camus":
            return {"docs": [work("/works/W1", "L’étranger", "Albert Camus", 4.1, 160, ["Existentialism"], "The Stranger"),
                             work("/works/W2", "La Peste", "Albert Camus", 4.2, 40, ["Plague", "Existentialism"],
                                  "The Plague"),
                             work("/works/W3", "La chute", "Albert Camus", 3.7, 66, ["Guilt"], "The Fall")]}
        if params.get("author") == "Hemingway":
            return {"docs": [work("/works/W4", "A Farewell to Arms", "Ernest Hemingway", 3.9, 90, ["War"],
                                  "a farewell to arms;"),
                             work("/works/W7", "Il vecchio e il mare", "Ernest Hemingway", 4.0, 90, ["Sea"])]}
        if params.get("subject") in ("existentialism", "absurdism"):
            return {"docs": [work("/works/W2", "La Peste", "Albert Camus", 4.2, 40, ["Existentialism", "Absurdism"],
                                  "The Plague"),
                             work("/works/W5", "La Nausée", "Jean-Paul Sartre", 4.0, 120, ["Existentialism", "Absurdism"],
                                  "Nausea"),
                             work("/works/W8", "Thin", "Someone", 4.5, 300, ["Existentialism"], "Thin"),
                             work("/works/W9", "Kids", "Someone Else", 4.9, 300,
                                  ["Existentialism", "Absurdism", "Juvenile fiction"], "Kids"),
                             work("/works/W6", "Obscure", "Nobody", 5.0, 3, ["Existentialism", "Absurdism"], "Obscure")]}
        if params.get("q", "").startswith("The Stranger"):
            return {"docs": [{"key": "/works/W1", "title": "L’étranger", "author_name": ["Albert Camus"],
                              "subject": ["Existentialism", "Absurdism", "Fiction"]}]}
        if params.get("q", "").startswith("The Myth of Sysyphus"):
            return {"docs": [{"title": "Le mythe de Sisyphe", "author_name": ["Albert Camus"], "cover_i": 9,
                              "editions": {"docs": [{"title": "The Myth of Sisyphus", "isbn": ["9780679733737"],
                                                     "language": ["eng"]}]}}]}
        return {"docs": []}
    raise AssertionError(path)


def work(key, title, author, rating, count, subjects, english=""):
    eds = {"docs": [{"title": english, "language": ["eng"]}]} if english else {"docs": []}
    return {"key": key, "title": title, "author_name": [author], "ratings_average": rating, "ratings_count": count,
            "subject": subjects, "cover_i": 7, "first_publish_year": 1947, "editions": eds}


def queued(ws):
    return [tp.decode_props(r) for r in ws.pages_of(tp.QUEUE)] if hasattr(tp, "decode_props") else ws.pages_of(tp.QUEUE)


ZARATHUSTRA = "Così parlò Zarathustra : un libro per tutti e per nessuno / Friedrich Nietzsche ; a cura di Susanna Mati"


def sbn(path, params):
    """Two printings of one ISBN (one without accents), as SBN answers."""
    if path == "/full.json":
        return {"descrizioneFisica": "XXIV, 386 p. ; 20 cm", "linguaPubblicazione": "ITALIANO"}
    base = {"codiceIdentificativo": "X", "autorePrincipale": "Nietzsche, Friedrich <1844-1900>", "tipo": "Testo a stampa"}
    if params.get("isbn") == "9788807902574" or "Zarathustra" in params.get("any", ""):
        return {"briefRecords": [
            {**base, "isbn": "978-88-07-90257-4", "titolo": "Cosi parlo Zarathustra / F. Nietzsche", "pubblicazione": "Milano : Feltrinelli, 2025"},
            {**base, "isbn": "978-88-07-90257-4", "titolo": ZARATHUSTRA, "pubblicazione": "Milano : Feltrinelli, c2017"},
            *([{**base, "titolo": "Without an ISBN", "pubblicazione": "Milano, 1950"}] if "any" in params else [])]}
    return {"briefRecords": []}


def setUpModule():
    """No test asks a real catalogue."""
    def silent(*_):
        raise QueryError("offline")
    for name, fake in (("sbn_get", silent), ("google_cover", lambda isbn: "")):
        patch = mock.patch.object(books, name, fake)
        patch.start()
        unittest.addModuleCleanup(patch.stop)


class SbnTests(unittest.TestCase):
    def test_an_italian_edition_open_library_lacks(self):
        with mock.patch.object(books, "sbn_get", sbn), mock.patch.object(books, "google_cover", lambda i: f"https://g/{i}"):
            d = books.lookup("9788807902574", ol, google=None)
        self.assertEqual((d["title"], d["authors"], d["year"], d["pages"], d["publisher"], d["language"], d["cover"], d["source"]),
                         ("Così parlò Zarathustra: un libro per tutti e per nessuno", ["Friedrich Nietzsche"], 2017, 386,
                          "Feltrinelli", "ITALIAN", "https://g/9788807902574", ["SBN"]))

    def test_editions_by_title(self):
        with mock.patch.object(books, "sbn_get", sbn):
            found = books.search("Così parlò Zarathustra", "F. Nietzsche", "ITALIAN", get=lambda *a: {})
        self.assertEqual([(e["isbn"], e["publisher"], e["year"]) for e in found], [("9788807902574", "Feltrinelli", 2025)])

    def test_not_found_says_who_answered(self):
        with mock.patch.object(books, "sbn_get", sbn), self.assertRaises(QueryError) as err:
            books.lookup("9780306406157", ol, google=lambda p: (_ for _ in ()).throw(QueryError("429")))
        self.assertIn("isn't in Open Library or SBN. Google Books didn't answer.", str(err.exception))

    def test_language_of_979(self):
        self.assertEqual([books._isbn_language(i) for i in ("9791259854902", "9791032305690", "9788807902574")],
                         ["ITALIAN", "FRENCH", "ITALIAN"])


class IsbnTests(unittest.TestCase):
    def test_isbn13(self):
        self.assertEqual(books.isbn13("0-684-80122-1"), "9780684801223")
        self.assertEqual(books.isbn13("978 0 684 80122 3"), "9780684801223")
        self.assertEqual(books.isbn13("884590184X"), "9788845901843")
        for bad in ("9780684801224", "12345", "0684801222"):
            with self.assertRaises(QueryError):
                books.isbn13(bad)

    def test_lookup_and_subjects(self):
        d = books.lookup("0684801221", ol, google=None)
        self.assertEqual((d["title"], d["authors"], d["year"], d["pages"], d["language"]),
                         ("The old man and the sea", ["Ernest Hemingway"], 1995, 127, "ENGLISH"))
        self.assertEqual(d["subjects"], ["Fishers", "Fiction", "Male friendship"])      # housekeeping left out
        s = books.lookup("9788845901843", ol, google=None)
        self.assertEqual((s["pages"], s["language"]), (197, "ITALIAN"))                  # edition record, ISBN group
        with self.assertRaises(QueryError):
            books.lookup("9780306406157", ol, google=None)

    def test_google_fills_the_gaps(self):
        def google(params):
            return {"items": [{"volumeInfo": {"title": "Siddhartha", "pageCount": 180, "categories": ["Fiction"]}}]}
        s = books.lookup("9788845901843", ol, google)
        self.assertEqual(s["pages"], 197)                     # Open Library's own stays
        self.assertEqual(s["subjects"], ["Buddhism"])
        self.assertIn("Google Books", s["source"]) if not s["subjects"] else None


class ProposeTests(unittest.TestCase):
    def setUp(self):
        self.ws = tp.FakeWS()
        self.ws.settings.state_dir = tempfile.mkdtemp()
        self.sidd = self.ws.seed(BOOKS, Name="Siddharta", Author="E. Hesse", Status="Want to read", Verdict="GOOD")
        self.stranger = self.ws.seed(BOOKS, Name="The Stranger", Author="A. Camus", Status="Finished",
                                     Verdict="ESSENTIAL", Subjects=[{"name": "Existentialism"}])

    def props(self):
        rows = self.ws.pages_of(tp.QUEUE)
        return rows[-1]

    def test_new_book_by_isbn(self):
        out = books.propose_book(self.ws, isbn="0-684-80122-1", get=ol, google=None)
        self.assertIn("Proposed 1 change", out)
        self.assertIn("CREATE", out)
        for bit in ("The old man and the sea", "Want to read", "9780684801223", "127", "Fishers", "ENGLISH"):
            self.assertIn(bit, out)
        self.assertEqual(len(self.ws.pages_of(BOOKS)), 2)                 # nothing written yet

    def test_isbn_for_an_existing_book_fills_only_empty_fields(self):
        out = books.propose_book(self.ws, isbn="884590184X", book="Siddharta", get=ol, google=None)
        self.assertIn("UPDATE", out)
        self.assertIn("9788845901843", out)
        self.assertIn("197", out)
        self.assertNotIn("Hermann Hesse", out)                            # Author was already there

    def test_progress(self):
        out = books.propose_book(self.ws, book="Siddharta", page=40, date="2026-12-20")
        self.assertIn("Reading", out)
        self.assertIn("2026-12-20", out)                                   # Started
        self.assertIn("40", out)

    def test_last_page_finishes(self):
        self.ws.seed(BOOKS, Name="Short", Status="Reading", Pages=100, Started={"start": "2026-12-01"})
        out = books.propose_book(self.ws, book="Short", page=120, date="2026-12-21")
        self.assertIn("Finished", out)
        self.assertIn("100", out)
        self.assertIn("2026-12-21", out)

    def test_nothing_to_do_and_errors(self):
        self.assertIn("Nothing to change", books.propose_book(self.ws, book="The Stranger", status="Finished"))
        with self.assertRaises(QueryError):
            books.propose_book(self.ws, book="Nope", page=3)
        with self.assertRaises(QueryError):
            books.propose_book(self.ws)

    def test_fill_books(self):
        self.ws.seed(BOOKS, Name="Old Man", ISBN="0684801221", Status="Finished")
        out = books.fill_books(self.ws, get=ol, google=None)
        self.assertIn("UPDATE · Books · Old Man", out)
        self.assertIn("Pages: (empty) → 127", out)
        self.assertIn("No ISBN yet (2): Siddharta, The Stranger", out)

    def test_search_editions(self):
        hits = books.search("The Myth of Sysyphus", "A. Camus", "ENGLISH", ol)
        self.assertEqual(hits[0]["isbn"], "9780679733737")


class SuggestTests(unittest.TestCase):
    def setUp(self):
        self.ws = tp.FakeWS()
        self.ws.settings.state_dir = tempfile.mkdtemp()
        self.ws.seed(BOOKS, Name="The Stranger", Author="A. Camus", Status="Finished", Verdict="ESSENTIAL")
        self.ws.seed(BOOKS, Name="The Old Man and the Sea", Author="E. Hemingway", Status="Finished", Verdict="GOOD")
        self.ws.seed(BOOKS, Name="The Myth of Sysyphus", Author="A. Camus", Status="Want to read")

    def test_three_rows(self):
        out = books.suggestions(self.ws, get=ol)
        __import__("json").dumps(out)                                     # the tool answers in JSON
        rows = {r["title"]: [b["title"] for b in r["books"]] for r in out["rows"]}
        self.assertEqual(list(rows), ["Up next on your shelf", "More by authors you love", "Well-loved in your subjects"])
        self.assertEqual(rows["Up next on your shelf"], ["The Myth of Sysyphus"])
        shelf = out["rows"][0]["books"][0]
        self.assertTrue(shelf["cover"].endswith("-L.jpg"))
        # read (The Stranger) left out; English titles; at most two per author
        self.assertEqual(rows["More by authors you love"], ["The Plague", "The Fall", "A Farewell to Arms"])
        self.assertEqual(out["rows"][1]["books"][0]["why"], ["You rated The Stranger Essential"])
        # subjects from Open Library's record of The Stranger; not shown twice; one shared subject,
        # children's books and too few ratings left out
        self.assertEqual(rows["Well-loved in your subjects"], ["Nausea"])
        self.assertEqual(out["rows"][2]["books"][0]["why"], ["Absurdism and existentialism, like The Stranger"])


if __name__ == "__main__":
    unittest.main()
