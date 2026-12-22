"""Offline tests for sync_letterboxd: the diary feed becomes Movies proposals, never writes.

    uv run python -m unittest discover -s tests -v
"""
from __future__ import annotations

import os
import unittest
from unittest import mock

import test_proposals as tp
from personal_agent import letterboxd
from personal_agent.values import decode

MOVIES = "b" * 32
if not any(d.data_source_id == MOVIES for d in tp.REGISTRY.databases):
    tp.REGISTRY.databases.append(tp.database("Movies", ["Content", "Collections"], MOVIES, [
        tp.prop("Name", "title"), tp.prop("ID", "unique_id", prefix="MOV"), tp.prop("Rating", "number"),
        tp.prop("Last Watched", "date"), tp.prop("Comment", "rich_text"), tp.prop("Year", "number"),
        tp.prop("Director", "multi_select"), tp.prop("Country", "multi_select"), tp.prop("Runtime", "number"),
        tp.prop("Genres", "multi_select", ["Drama"]), tp.prop("Original Language", "select"),
        tp.prop("Poster", "files"), tp.prop("First Watched", "date"), tp.prop("Times Watched", "number")]))
    tp.TYPES[MOVIES] = {"Name": "title", "ID": "unique_id", "Rating": "number", "Last Watched": "date",
                        "Comment": "rich_text", "Year": "number", "Director": "multi_select",
                        "Country": "multi_select", "Runtime": "number", "Genres": "multi_select",
                        "Original Language": "select", "Poster": "files", "First Watched": "date",
                        "Times Watched": "number"}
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
        with mock.patch.dict(os.environ, {"TMDB_API_KEY": "", "PERSONAL_AGENT_ENV": "/nonexistent"}):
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
        self.assertEqual(names, ["Create Movies: Come and See", "Update Movies: Arrival",
                                 "Update Movies: Paris, Texas", "Update Movies: The Odissey"])
        arrival = next(r["Preview"] for r in rows if r["Name"] == "Update Movies: Arrival")
        self.assertNotIn("Rating", arrival)                                # only its empty Year and Poster
        self.assertIn("Year: (empty) → 2016", arrival)
        movies = [decode(p["properties"]["Name"]) for p in self.ws.pages_of(MOVIES)]
        self.assertNotIn("Come and See", movies)                           # nothing written yet
        previews = {r["Name"]: r["Preview"] for r in rows}
        self.assertIn("4.5", previews["Update Movies: Paris, Texas"])
        self.assertIn("Year: 1985", previews["Create Movies: Come and See"])          # from the feed, no TMDB
        self.assertIn("https://a.ltrbxd.com/poster.jpg", previews["Create Movies: Come and See"])     # the rewatch's rating and date
        self.assertIn("2026-12-15", previews["Update Movies: Paris, Texas"])
        self.assertIn("The Odyssey", previews["Update Movies: The Odissey"])   # Letterboxd's spelling
        self.assertIn("Unforgettable", previews["Create Movies: Come and See"])

    def test_each_entry_is_proposed_once(self):
        self.sync()
        out = self.sync()
        self.assertIn("already matches", out)
        self.assertEqual(len(self.queue()), 4)

    def test_a_new_rating_is_proposed_again(self):
        self.sync()
        changed = FEED.replace("<letterboxd:memberRating>4.0</letterboxd:memberRating>\n      <tmdb:movieId>329865",
                               "<letterboxd:memberRating>5.0</letterboxd:memberRating>\n      <tmdb:movieId>329865")
        self.sync(changed)
        names = [r["Name"] for r in self.queue()]
        self.assertEqual(names.count("Update Movies: Arrival"), 2)           # the new rating, in a new batch

    def test_applied_with_new_options_and_a_poster(self):
        def tmdb(path, params=None):
            return {"title": "Come and See", "release_date": "1985-10-17", "runtime": 142,
                    "original_language": "ru", "spoken_languages": [{"iso_639_1": "ru", "english_name": "Russian"}],
                    "genres": [{"name": "Drama"}, {"name": "War"}], "production_countries": [{"name": "Soviet Union"}],
                    "poster_path": "/p.jpg", "credits": {"crew": [{"job": "Director", "name": "Elem Klimov"}]}}
        letterboxd.sync(self.ws, "someone", fetcher=lambda user: FEED, tmdb=tmdb)
        num = next(int(r["ID"]) for r in self.queue() if r["Name"] == "Create Movies: Come and See")
        letterboxd.proposals.approve(self.ws, [num], approved_by="yes")
        out = letterboxd.proposals.apply(self.ws, [num])
        self.assertIn("created", out)
        page = next(p for p in self.ws.pages_of(MOVIES) if decode(p["properties"]["Name"]) == "Come and See")
        self.assertEqual(page["properties"]["Poster"]["files"][0]["external"]["url"],
                         "https://image.tmdb.org/t/p/w500/p.jpg")
        self.assertEqual(decode(page["properties"]["Genres"]), ["Drama", "War"])   # "War" is a new option
        self.assertEqual(decode(page["properties"]["Original Language"]), "Russian")

    def auto(self, text=FEED, user=None, **env):
        with mock.patch.dict(os.environ, {"TMDB_API_KEY": "", "PERSONAL_AGENT_ENV": "/nonexistent",
                                          "LETTERBOXD_USER": "someone", **env}):
            return letterboxd.sync(self.ws, user, fetcher=lambda u: text)

    def movies(self):
        return {decode(p["properties"]["Name"]): {k: decode(v) for k, v in p["properties"].items()}
                for p in self.ws.pages_of(MOVIES)}

    def test_own_diary_is_written_at_once(self):
        out = self.auto()
        self.assertTrue(out.startswith("Synced 3, 1 to review."), out[:200])
        rows = {r["Name"]: r for r in self.queue()}
        self.assertEqual(rows["Create Movies: Come and See"]["Status"], "APPLIED")
        self.assertIn("auto-approved", rows["Create Movies: Come and See"]["Reason / Evidence"])
        films = self.movies()
        self.assertEqual(films["Come and See"]["Rating"], 4)
        self.assertEqual(films["Paris, Texas"]["Rating"], 4.5)
        # "The Odissey" is only similar to "The Odyssey": it waits, untouched
        self.assertEqual(rows["Update Movies: The Odissey"]["Status"], "PENDING")
        self.assertIn("The Odissey", films)
        self.assertIn("already matches", self.auto())                       # nothing twice

    def test_a_similar_title_or_another_year_is_not_overwritten(self):
        self.ws.seed(MOVIES, Name="Alien", Rating=5, Year=1979, **{"Last Watched": {"start": "2026-01-01"}})
        self.ws.seed(MOVIES, Name="Solaris", Rating=5, Year=1972, **{"Last Watched": {"start": "2026-01-01"}})
        out = self.auto(feed(item("letterboxd-watch-20", "Aliens", 1986, "2026-12-20", 2.0, tmdb="679"),
                             item("letterboxd-watch-21", "Solaris", 2002, "2026-12-21", 2.0, tmdb="2103")))
        self.assertTrue(out.startswith("Synced 0, 2 to review."), out[:200])
        self.assertEqual((self.movies()["Alien"]["Rating"], self.movies()["Solaris"]["Rating"]), (5, 5))

    def test_first_watch_logs_the_habit_at_once(self):
        habit = self.ws.seed(tp.HABITS, Name="Watch a new movie", Status="ACTIVE", Target=1,
                             **{"Target per": "WEEK", "Type": "POSITIVE", "Measure": "CHECK"})
        self.assertTrue(habit)
        self.auto()
        self.assertEqual(len(self.ws.pages_of(tp.LOGS)), 4)                  # one per first watch

    def test_still_proposed(self):
        self.assertIn("Proposed", self.auto(user="another"))                 # someone else's diary
        self.assertTrue(all(r["Status"] == "PENDING" for r in self.queue()))

    def test_turned_off(self):
        self.assertIn("Proposed", self.auto(LETTERBOXD_AUTO="0"))
        self.assertNotIn("Come and See", self.movies())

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

    def test_tmdb_fills_what_is_empty(self):
        calls = []

        def tmdb(path, params=None):
            calls.append((path, dict(params or {})))
            if path == "/search/movie":
                return {"results": [{"id": 999}]}
            ident = path.rsplit("/", 1)[-1]
            return {"title": {"25237": "Come and See", "999": "Stalker"}.get(ident, "Film"),
                    "release_date": "1979-05-25" if ident == "999" else "1985-10-17", "runtime": 142,
                    "original_language": "ru", "spoken_languages": [{"iso_639_1": "ru", "english_name": "Russian"}],
                    "genres": [{"name": "Drama"}, {"name": "War"}],
                    "production_countries": [{"name": "Soviet Union"}],
                    "poster_path": "/p.jpg", "credits": {"crew": [{"job": "Director", "name": "Elem Klimov"},
                                                                  {"job": "Writer", "name": "Ales Adamovich"}]}}
        self.ws.seed(MOVIES, Name="Stalker", Rating=3.5)                 # not in the diary
        out = letterboxd.sync(self.ws, "someone", fetcher=lambda user: FEED, tmdb=tmdb)
        self.assertIn("Proposed", out)
        rows = {r["Name"]: r for r in self.queue()}
        come = rows["Create Movies: Come and See"]["Preview"]
        for text in ("Director: Elem Klimov", "Runtime: 142", "Genres: Drama, War", "Original Language: Russian",
                     "Country: Soviet Union", "image.tmdb.org/t/p/w500/p.jpg"):
            self.assertIn(text, come)
        self.assertIn("Update Movies: Stalker", rows)                     # found on TMDB by name
        self.assertIn(("/search/movie", {"query": "Stalker", "include_adult": "false"}), calls)
        self.assertIn("check it", rows["Update Movies: Stalker"]["Reason / Evidence"])
        arrival = rows["Update Movies: Arrival"]["Preview"]                # only the empty fields
        self.assertIn("Runtime: (empty) → 142", arrival)
        self.assertNotIn("Rating", arrival)
        again = letterboxd.sync(self.ws, "someone", fetcher=lambda user: FEED, tmdb=tmdb)
        self.assertIn("already matches", again)                           # proposed once, whatever is decided

    def test_watch_counts_and_the_film_habit(self):
        habit = self.ws.seed(tp.HABITS, Name="Watch a new movie", Status="ACTIVE", Target=1,
                             **{"Target per": "WEEK", "Type": "POSITIVE", "Measure": "CHECK"})
        self.ws.seed(tp.LOGS, Name="Watch a new movie", Date={"start": "2026-10-24"}, Habit=[{"id": habit}])
        self.sync()
        rows = {r["Name"]: r for r in self.queue()}
        paris = rows["Update Movies: Paris, Texas"]["Preview"]
        self.assertIn("Times Watched: (empty) → 2", paris)                   # two diary entries: a rewatch
        self.assertIn("First Watched: (empty) → 2026-10-25", paris)
        logs = sorted(r["Preview"].split("Date: ")[1][:10] for r in self.queue()
                      if r["Name"].startswith("Create Habits Log"))
        # first watches only (the 15 Dec Paris, Texas is a rewatch), and not 24 Oct: already logged
        self.assertEqual(logs, ["2026-10-25", "2026-11-09", "2026-12-12"])
        self.assertTrue(all(r["Status"] == "PENDING" for r in self.queue()))
        self.assertEqual(len(self.ws.pages_of(tp.LOGS)), 1)                    # nothing written
        before = len(self.queue())
        self.assertIn("already matches", self.sync())
        self.assertEqual(len(self.queue()), before)

    def test_a_first_entry_that_is_a_rewatch_counts_an_earlier_watch(self):
        feed1 = feed(item("letterboxd-watch-9", "Happy Together", 1997, "2026-12-15", 5.0, rewatch="Yes", tmdb="18329"))
        self.sync(feed1)
        create = next(r["Preview"] for r in self.queue() if r["Name"] == "Create Movies: Happy Together")
        self.assertIn("Times Watched: 2", create)                  # seen before the diary began
        self.assertNotIn("First Watched", create)                   # when is unknown

    def test_import_from_the_export(self):
        diary = ("Date,Name,Year,Letterboxd URI,Rating,Rewatch,Tags,Watched Date\n"
                 "2026-02-03,Perfect Days,2023,https://boxd.it/aa,4.5,,,2026-02-02\n"
                 "2026-03-10,Arrival,2016,https://boxd.it/bb,4,,,2026-03-09\n"
                 "2026-10-24,Arrival,2016,https://boxd.it/cc,4,Yes,,2026-10-24\n")
        reviews = ("Date,Name,Year,Letterboxd URI,Rating,Rewatch,Review,Tags,Watched Date\n"
                   "2026-02-03,Perfect Days,2023,https://boxd.it/aa,4.5,,Quiet and kind.,,2026-02-02\n")
        entries = letterboxd.parse_export(diary, reviews)
        self.assertEqual([(e["title"], e["date"], e["rewatch"]) for e in entries],
                         [("Perfect Days", "2026-02-02", False), ("Arrival", "2026-03-09", False),
                          ("Arrival", "2026-10-24", True)])
        self.assertEqual(entries[0]["review"], "Quiet and kind.")
        with mock.patch.dict(os.environ, {"TMDB_API_KEY": "", "PERSONAL_AGENT_ENV": "/nonexistent"}):
            out = letterboxd.sync(self.ws, entries=entries)
        self.assertIn("Proposed", out)
        self.assertIn("your Letterboxd export", self.queue()[0]["Reason / Evidence"])
        rows = {r["Name"]: r["Preview"] for r in self.queue()}
        self.assertIn("Comment: Quiet and kind.", rows["Create Movies: Perfect Days"])
        self.assertIn("First Watched: (empty) → 2026-03-09", rows["Update Movies: Arrival"])
        self.assertIn("Times Watched: (empty) → 2", rows["Update Movies: Arrival"])
        with self.assertRaises(letterboxd.QueryError):
            letterboxd.parse_export("a,b\n1,2\n")

    def test_background_import_records_its_outcome(self):
        import json, tempfile
        self.ws.settings.state_dir = tempfile.mkdtemp()
        entries = letterboxd.parse_export("Date,Name,Year,Letterboxd URI,Rating,Rewatch,Tags,Watched Date\n"
                                          "2026-02-03,Perfect Days,2023,https://boxd.it/aa,4.5,,,2026-02-02\n")
        with mock.patch.dict(os.environ, {"TMDB_API_KEY": "", "PERSONAL_AGENT_ENV": "/nonexistent"}):
            letterboxd.import_in_background(self.ws, entries)
        done = json.loads(letterboxd.status(self.ws))
        self.assertEqual((done["state"], done["proposed"]), ("done", 1))
        with mock.patch.object(letterboxd, "sync", side_effect=RuntimeError("Notion said no")):
            letterboxd.import_in_background(self.ws, entries)
        failed = json.loads(letterboxd.status(self.ws))
        self.assertEqual((failed["state"], failed["message"]), ("failed", "Notion said no"))

    def test_export_films_are_found_on_tmdb(self):
        asked = []

        def tmdb(path, params=None):
            asked.append((path, dict(params or {})))
            if path == "/search/movie":
                return {"results": [{"id": 42}]}
            return {"title": "Perfect Days", "release_date": "2023-05-25", "runtime": 124,
                    "credits": {"crew": [{"job": "Director", "name": "Wim Wenders"}]}}
        entries = letterboxd.parse_export("Date,Name,Year,Letterboxd URI,Rating,Rewatch,Tags,Watched Date\n"
                                          "2026-02-03,Perfect Days,2023,https://boxd.it/aa,4.5,,,2026-02-02\n")
        letterboxd.sync(self.ws, entries=entries, tmdb=tmdb)
        self.assertIn(("/search/movie", {"query": "Perfect Days", "include_adult": "false", "year": "2023"}), asked)
        create = next(r["Preview"] for r in self.queue() if r["Name"] == "Create Movies: Perfect Days")
        self.assertIn("Director: Wim Wenders", create)

    def test_needs_a_username(self):
        with self.assertRaises(letterboxd.QueryError):
            letterboxd.sync(self.ws, "not a user!", fetcher=lambda user: FEED)


if __name__ == "__main__":
    unittest.main()
