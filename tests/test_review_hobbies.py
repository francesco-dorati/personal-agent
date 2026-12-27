"""review_data and hobbies_data, on the app's own sample data and small hand-made cases."""
import datetime as dt
import unittest

from personal_agent_app import change_data, hobbies_data, review_data, sample

TODAY = dt.date(2026, 12, 17)


class Review(unittest.TestCase):
    def test_sample_queue(self):
        v = review_data.analyze(sample.review_bundle(TODAY))
        self.assertEqual(v["count"], 3)
        b = v["batches"][0]
        self.assertEqual(b["when"], "17 Dec, 09:30")
        first, last = b["items"][0], b["items"][2]
        self.assertEqual((first["op"], first["db"], first["name"]), ("Create", "University Courses",
                                                                    "Statistical Learning"))
        self.assertNotIn("Name", [f["key"] for f in first["fields"]])        # the title already says it
        self.assertIn("## Why", first["body"])
        self.assertEqual(last["fields"][0], {"key": "Target Date", "before": "2027-06-30", "value": "2027-07-15",
                                             "edited": False})
        self.assertTrue(last["one_at_a_time"])
        self.assertEqual(last["warnings"], ["Needs your explicit yes: changes Target Date"])

    def test_what_the_agent_says(self):
        v = review_data.analyze(sample.review_bundle(TODAY))["batches"][0]
        self.assertEqual(v["summary"], "Adds the two courses you picked and moves the thesis to July")
        self.assertNotIn("What changes", v["reason"])
        old = sample.review_bundle(TODAY)
        for r in old["rows"]["pending"]:
            r["properties"]["Reason / Evidence"] = "User: go"
        self.assertEqual(review_data.analyze(old)["batches"][0]["summary"], "Adds 2 and changes 1 in Goals and University Courses")

    def test_a_page_with_its_changes(self):
        before = """## Requirements
- [x] Bachelor's degree, any field
- [ ] Transcripts
## Documents
- [ ] Curriculum Vitae (CV)
- [ ] Portfolio of your design
## Old part
Something long that is gone"""
        after = """## Requirements
- [x] Bachelor degree
- [x] Transcripts
## Documents
- [ ] CV
- [ ] [Form](https://x.org)
## Money
- Fee: 50"""
        got = change_data.compare(before, after)
        lines = {x["text"]: (x["state"], x["before"]) for s in got["sections"] for x in s["lines"]}
        self.assertEqual(lines, {"Bachelor degree": ("changed", "Bachelor's degree, any field"), "Transcripts": ("changed", "Not ticked"),
                                 "CV": ("changed", "Curriculum Vitae (CV)"), "Form": ("added", ""), "Fee: 50": ("added", "")})
        self.assertEqual([s["state"] for s in got["sections"]], ["same", "same", "added"])
        self.assertEqual([x["text"] for x in got["sections"][1]["gone"]], ["Portfolio of your design"])
        self.assertEqual([x["text"] for x in got["gone"]], ["Something long that is gone"])
        self.assertEqual((got["added"], got["changed"], got["removed"]), (2, 3, 2))
        same = change_data.compare(before, before)
        self.assertEqual((same["added"], same["changed"], same["removed"]), (0, 0, 0))

    def test_the_view(self):
        pages = {k: change_data.view(v["page"]) for k, v in sample.changes().items()}
        self.assertEqual((pages["41"]["counts"], pages["43"]["counts"]), ("New page", "1 added, 2 changed, 1 removed"))
        self.assertEqual([p["state"] for p in pages["43"]["props"]], ["same", "changed"])

    def test_edits_warnings_and_done(self):
        text = """Assistant Queue: 1 item(s) PENDING

#7 · PENDING · Update Goals: Run a marathon  [context; batch B-20261201-0800-ab; by claude]
      Status: ACTIVE → DONE   ✎ edited by you
      ⚠ the user's edit in the row cannot be applied: no option 'DONE'. Properties: A, B.
"""
        bundle = {"rows": {"pending": [{"id": "AQ-7", "page_id": "a" * 32, "title": "Update Goals: Run a marathon",
                                        "properties": {"Batch ID": "B-20261201-0800-ab", "Reason / Evidence":
                                                       "User: \"done!\"\n[letterboxd: e1@4]\n[source: me]\n[2026-12-02 10:00] noted"}}],
                           "done": [{"id": "AQ-6", "page_id": "b" * 32, "title": "Create Books: Dune",
                                     "properties": {"Applied At": {"start": "2026-12-01T09:00:00.000Z"},
                                                    "Reason / Evidence": "asked"}},
                                    {"id": "AQ-5", "title": "Create Habits Log: Gym",
                                     "properties": {"Reason / Evidence": "[auto-approved: direct log]"}}]},
                  "texts": {"queue": text}}
        v = review_data.analyze(bundle)
        i = v["batches"][0]["items"][0]
        self.assertTrue(i["edited"])
        self.assertEqual(i["fields"], [{"key": "Status", "before": "ACTIVE", "value": "DONE", "edited": True}])
        self.assertEqual(i["warnings"], ["Your edit in the Notion row can't be used: no option 'DONE'."])
        self.assertEqual(v["batches"][0]["reason"], 'User: "done!"')
        self.assertEqual([(d["n"], d["name"], d["when"]) for d in v["done"]], [(6, "Dune", "1 Dec")])
        self.assertEqual(i["url"], "https://www.notion.so/" + "a" * 32)


class Hobbies(unittest.TestCase):
    def test_sample_hobbies(self):
        v = hobbies_data.analyze(sample.hobbies_bundle(TODAY), sample.bundle(TODAY), TODAY)
        self.assertEqual([g["title"] for g in v["groups"]], ["Active", "Want to try", "Paused"])
        running = next(h for g in v["groups"] for h in g["hobbies"] if h["name"] == "Running")
        self.assertEqual((running["habit_name"], running["habit_slug"]), ("Exercise", "exercise"))
        sailing = next(h for g in v["groups"] for h in g["hobbies"] if h["name"] == "Sailing")
        self.assertEqual((sailing["goal"], sailing["icon_kind"]), ("Get a sailing licence", "emoji"))
        self.assertEqual([(s["title"], s["count"]) for s in v["shelves"]],
                         [("Reading now", 2), ("Want to read", 1), ("Finished", 2), ("Abandoned", 1)])
        self.assertEqual(v["films"][0]["title"], "Spirited Away")                # the latest first
        self.assertEqual(v["films"][0]["meta"], "2001 · Hayao Miyazaki · 125 min")
        self.assertEqual(v["film_count"], 7)
        self.assertEqual(len(v["per_month"]), 6)

    def test_stars(self):
        self.assertEqual(hobbies_data.stars(3.5), "★★★½")
        self.assertEqual(hobbies_data.stars(5), "★★★★★")
        self.assertEqual(hobbies_data.stars(None), "")


class Movies(unittest.TestCase):
    def test_sample_films_and_numbers(self):
        from personal_agent_app import movies_data
        v = movies_data.analyze(sample.hobbies_bundle(TODAY), TODAY)
        self.assertEqual(v["count"], 7)
        self.assertEqual(v["films"][0]["title"], "Spirited Away")
        self.assertEqual(v["films"][0]["meta"], "2001 · Hayao Miyazaki · 125 min")
        self.assertEqual(v["avg"], "4.3")
        self.assertEqual(v["hours"], "16")                                     # 952 minutes
        self.assertEqual([d["name"] for d in v["decades"]], ["1990s", "2000s", "2010s", "2020s"])
        self.assertEqual(sum(r["films"] for r in v["ratings"]), 7)

    def test_rewatches_and_missing_details(self):
        from personal_agent_app import movies_data
        rows = {"Movies": [
            {"title": "Paris, Texas", "page_id": "a" * 32, "properties": {
                "Rating": 4.5, "Times Watched": 2, "First Watched": {"start": "2026-10-25"},
                "Last Watched": {"start": "2026-12-15"}, "Genres": ["Drama"], "Director": ["Wim Wenders"],
                "Poster": ["https://image.tmdb.org/t/p/w500/x.jpg"]}},
            {"title": "No date", "properties": {}}]}
        fs = movies_data.films({"rows": rows}, TODAY)
        self.assertTrue(fs[0]["rewatched"])
        self.assertEqual((fs[0]["first"], fs[0]["last"], fs[0]["stars"]), ("25 Oct", "15 Dec", "★★★★½"))
        self.assertEqual(fs[1]["title"], "No date")                              # undated films at the end
        self.assertEqual(movies_data.analyze({"rows": rows}, TODAY)["genres"], [{"name": "Drama", "films": 1}])


class Films(unittest.TestCase):
    def test_a_watchlist_film_as_the_page_shows_it(self):
        from personal_agent_app.state import _pick
        p = _pick(sample.watchlist()["films"][0], "w", 0)
        self.assertEqual((p.title, p.directors, p.runtime_text, p.note),
                         ("Perfect Days", "Wim Wenders", "124 min", "added 2 Nov 2026"))

    def test_what_a_sync_did(self):
        from personal_agent_app.state import _synced
        self.assertEqual(_synced("Synced 3, 1 to review.\n\nApplied 3 of 3."), (3, 1, 0))
        self.assertEqual(_synced("Synced 2, 0 to review, 1 failed."), (2, 0, 1))
        self.assertEqual(_synced("Proposed 4 change(s) in batch B-1."), (0, 4, 0))
        self.assertEqual(_synced("Letterboxd: Movies already matches"), (0, 0, 0))


class HobbyWeeks(unittest.TestCase):
    def test_last_twelve_weeks_from_the_habit(self):
        from personal_agent_app import hobbies_data
        view = hobbies_data.analyze(sample.hobbies_bundle(), sample.bundle())
        done = {h["name"]: h for g in view["groups"] for h in g["hobbies"]}
        linked = [h for h in done.values() if h["habit_name"]]
        self.assertTrue(linked)
        for h in linked:
            self.assertEqual(len(h["weeks"]), 12)
            self.assertRegex(h["lately"], r"^\d+× in 30 days$")
        import datetime as dt
        day = dt.date(2026, 12, 22)
        logged = {dt.date(2026, 12, 8), dt.date(2026, 11, 28)}
        tip = lambda monday: hobbies_data._week(logged, monday, day)["tip"]          # noqa: E731
        self.assertEqual(tip(dt.date(2026, 12, 21)), "This week: not logged")
        self.assertEqual(tip(dt.date(2026, 12, 14)), "Last week: not logged")
        self.assertEqual(tip(dt.date(2026, 12, 7)), "7–13 Dec: 1 day (Tue 8)")
        self.assertEqual(tip(dt.date(2026, 11, 2)), "2–8 Nov: before the first time you logged it")
        self.assertEqual((done["Pottery"]["weeks"], done["Pottery"]["lately"]), ([], ""))
