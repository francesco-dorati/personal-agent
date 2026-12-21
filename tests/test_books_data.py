"""Books as the page shows them."""
import datetime as dt
import unittest

from personal_agent_app import books_data, live, sample

TODAY = dt.date(2026, 12, 21)


class BooksData(unittest.TestCase):
    def test_order_progress_and_numbers(self):
        view = books_data.analyze(sample.hobbies_bundle(TODAY), TODAY)
        titles = [b["title"] for b in view["books"]]
        self.assertEqual(titles[:2], ["The Pragmatic Programmer", "Sapiens"])      # reading, latest started first
        self.assertEqual(titles[2], "Dune")                                       # then the latest finished
        prog = view["books"][0]
        self.assertEqual((prog["pct"], books_data.progress_text(prog), prog["days"]),
                         (40, "p. 140 of 352 · 40%", 12))
        self.assertEqual(books_data.progress_text(view["books"][2]), "604 pages")   # finished: just its length
        self.assertEqual((view["reading"], view["finished"], view["this_year"]), (2, 2, 1))
        self.assertEqual(view["pages_read"], 604 + 499 + 140 + 61 + 120)
        self.assertEqual(view["avg_days"], 30)
        self.assertEqual(view["per_year"], [{"year": "2025", "books": 1}, {"year": "2026", "books": 1}])
        self.assertEqual(view["missing_isbn"], 6)

    def test_empty(self):
        self.assertFalse(books_data.analyze({"rows": {"Books": []}})["has_data"])

    def test_reading_habit(self):
        for name in ("Read Book", "Reading", "Read books", "read"):
            self.assertTrue(books_data.is_reading_habit(name), name)
        for name in ("Read papers", "Watch a new movie", "Journaling"):
            self.assertFalse(books_data.is_reading_habit(name), name)

    def test_queue_ids(self):
        text = "Proposed 2 change(s) in batch B-1.\n\n#12 · CREATE · Books · Dune  [collection]\n#13 · UPDATE · Books · X"
        self.assertEqual(live.queue_ids(text), [12, 13])
        self.assertEqual(live.queue_ids("Nothing to change: Dune already has all of that."), [])

    def test_cards_and_picks(self):
        from personal_agent_app.state import _book_card, _book_pick, _edition
        view = books_data.analyze(sample.hobbies_bundle(TODAY), TODAY)
        c = _book_card(view["books"][0])
        self.assertEqual((c.since, c.progress, c.pages), ("day 13", "p. 140 of 352 · 40%", 352))
        rows = sample.book_suggestions()["rows"]
        shelf = _book_pick(rows[0]["books"][0], "r0", 0, "shelf")
        self.assertEqual(shelf.book_id, "sample-hobby-15")                       # opens its own window
        other = _book_pick(rows[1]["books"][0], "r1", 0, "authors")
        self.assertEqual((other.book_id, other.rating_text), ("", "4.0★ on Open Library"))
        e = _edition({"isbn": "9780684801223", "title": "The Old Man and the Sea", "authors": ["Ernest Hemingway"],
                      "year": 1995, "pages": 127, "language": "ENGLISH", "subjects": ["Fishers"]})
        self.assertEqual((e.pages_text, e.language, e.subjects), ("127 pages", "English", "Fishers"))


if __name__ == "__main__":
    unittest.main()
