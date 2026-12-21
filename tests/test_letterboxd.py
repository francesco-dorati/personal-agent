"""Offline tests for sync_letterboxd: the diary feed becomes Movies proposals, never writes.

    uv run python -m unittest discover -s tests -v
"""
from __future__ import annotations

import unittest

import test_proposals as tp
from personal_agent import letterboxd
from personal_agent.values import decode

MOVIES = "b" * 32
if not any(d.data_source_id == MOVIES for d in tp.REGISTRY.databases):
    tp.REGISTRY.databases.append(tp.database("Movies", ["Content", "Collections"], MOVIES, [
        tp.prop("Name", "title"), tp.prop("ID", "unique_id", prefix="MOV"), tp.prop("Rating", "number"),
        tp.prop("Last Watched", "date"), tp.prop("Comment", "rich_text")]))
    tp.TYPES[MOVIES] = {"Name": "title", "ID": "unique_id", "Rating": "number", "Last Watched": "date",
                        "Comment": "rich_text"}
    tp.PREFIX[MOVIES] = {"ID": "MOV"}


def item(guid, title, year, date, rating=None, rewatch="No", review="", tmdb="1"):
    rating_xml = f"<letterboxd:memberRating>{rating}</letterboxd:memberRating>" if rating is not None else ""
    paras = "".join(f"<p>{p}</p>" for p in review.split("\n\n")) if review else ""
    return f"""<item>
      <title>{title}, {year}</title>
      <link>https://letterboxd.com/someone/film/{title.lower().replace(' ', '-')}/</link>
      <guid isPermaLink="false">{guid}</guid>
      <letterboxd:watchedDate>{date}</letterboxd:watchedDate>
      <letterboxd:rewatch>{rewatch}</letterboxd:rewatch>
      <letterboxd:filmTitle>{title}</letterboxd:filmTitle>
      <letterboxd:filmYear>{year}</letterboxd:filmYear>
      {rating_xml}
      <tmdb:movieId>{tmdb}</tmdb:movieId>
      <description><![CDATA[ <p><img src="https://a.ltrbxd.com/poster.jpg"/></p> {paras}
        <p>Watched on Saturday December 12, 2026.</p> ]]></description>
    </item>"""


def feed(*items):
    return f"""<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0" xmlns:letterboxd="https://letterboxd.com" xmlns:tmdb="https://themoviedb.org"
     xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><title>Letterboxd - someone</title>
{''.join(items)}
<item><title>A list</title><guid isPermaLink="false">letterboxd-list-9</guid><link>x</link></item>
</channel></rss>"""


FEED = feed(
    item("letterboxd-watch-1", "Come and See", 1985, "2026-12-12", 4.0, review="Hard to watch.\n\nUnforgettable.",
         tmdb="25237"),
    item("letterboxd-watch-2", "The Odyssey", 2026, "2026-11-09", 4.0, tmdb="77"),
    item("letterboxd-watch-3", "Arrival", 2016, "2026-10-24", 4.0, tmdb="329865"),
    item("letterboxd-watch-4", "Paris, Texas", 1984, "2026-12-15", 4.5, rewatch="Yes", tmdb="655"),
    item("letterboxd-watch-5", "Paris, Texas", 1984, "2026-10-25", 3.5, tmdb="655"),
)


class LetterboxdTests(unittest.TestCase):
    def setUp(self):
        self.ws = tp.FakeWS()
        self.ws.seed(MOVIES, Name="The Odissey", Rating=4, **{"Last Watched": {"start": "2026-11-09"}})
        self.ws.seed(MOVIES, Name="Arrival", Rating=4, **{"Last Watched": {"start": "2026-10-24"}})
        self.ws.seed(MOVIES, Name="Paris, Texas", Rating=3.5, **{"Last Watched": {"start": "2026-10-25"}})

    def sync(self, text=FEED, **kw):
        return letterboxd.sync(self.ws, "someone", fetcher=lambda user: text, **kw)

    def queue(self):
        return [{k: decode(v) for k, v in p["properties"].items()} for p in self.ws.pages_of(tp.QUEUE)]

    def test_parse_reads_diary_entries_only(self):
        entries = letterboxd.parse(FEED)
        self.assertEqual(len(entries), 5)                       # the list is left out
        come = entries[0]
        self.assertEqual((come["title"], come["date"], come["rating"]), ("Come and See", "2026-12-12", 4.0))
        self.assertEqual(come["review"], "Hard to watch. Unforgettable.")
        self.assertTrue(entries[3]["rewatch"])

    def test_proposes_only_what_differs(self):
        out = self.sync()
        self.assertIn("Proposed", out)
        rows = self.queue()
        self.assertTrue(all(r["Status"] == "PENDING" for r in rows))
        self.assertTrue(all(r["Proposed By"] == "letterboxd" for r in rows))
        names = sorted(r["Name"] for r in rows)
        self.assertEqual(names, ["Create Movies: Come and See", "Update Movies: Paris, Texas",
                                 "Update Movies: The Odissey"])          # Arrival already matches
        movies = [decode(p["properties"]["Name"]) for p in self.ws.pages_of(MOVIES)]
        self.assertNotIn("Come and See", movies)                           # nothing written yet
        previews = {r["Name"]: r["Preview"] for r in rows}
        self.assertIn("4.5", previews["Update Movies: Paris, Texas"])     # the rewatch's rating and date
        self.assertIn("2026-12-15", previews["Update Movies: Paris, Texas"])
        self.assertIn("The Odyssey", previews["Update Movies: The Odissey"])   # Letterboxd's spelling
        self.assertIn("Unforgettable", previews["Create Movies: Come and See"])

    def test_each_entry_is_proposed_once(self):
        self.sync()
        out = self.sync()
        self.assertIn("nothing new", out)
        self.assertEqual(len(self.queue()), 3)

    def test_a_new_rating_is_proposed_again(self):
        self.sync()
        changed = FEED.replace("<letterboxd:memberRating>4.0</letterboxd:memberRating>\n      <tmdb:movieId>329865",
                               "<letterboxd:memberRating>5.0</letterboxd:memberRating>\n      <tmdb:movieId>329865")
        self.sync(changed)
        names = [r["Name"] for r in self.queue()]
        self.assertIn("Update Movies: Arrival", names)

    def test_dry_run_writes_nothing(self):
        out = self.sync(dry_run=True)
        self.assertIn("Come and See", out)
        self.assertEqual(self.queue(), [])

    def test_username_from_the_env_file(self):
        import os, tempfile
        from unittest import mock
        with tempfile.NamedTemporaryFile("w", suffix=".env", delete=False) as f:
            f.write("LETTERBOXD_USER=someone\n")
        seen = []
        with mock.patch.dict(os.environ, {"PERSONAL_AGENT_ENV": f.name}, clear=False):
            os.environ.pop("LETTERBOXD_USER", None)
            letterboxd.sync(self.ws, None, dry_run=True, fetcher=lambda user: seen.append(user) or FEED)
        os.unlink(f.name)
        self.assertEqual(seen, ["someone"])

    def test_needs_a_username(self):
        with self.assertRaises(letterboxd.QueryError):
            letterboxd.sync(self.ws, "not a user!", fetcher=lambda user: FEED)


if __name__ == "__main__":
    unittest.main()
