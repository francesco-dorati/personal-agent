"""Experiences: dates, what else happened, and the form as changes."""
import datetime as dt
import unittest

from personal_agent_app import experiences_data as ex
from personal_agent_app import sample

TODAY = dt.date(2026, 12, 23)


class Experiences(unittest.TestCase):
    def test_when(self):
        d = dt.date
        self.assertEqual(ex.when(d(2026, 12, 19), d(2026, 12, 20), TODAY), "19–20 Dec")
        self.assertEqual(ex.when(d(2026, 4, 28), d(2026, 5, 2), TODAY), "28 Apr – 2 May")
        self.assertEqual(ex.when(d(2025, 3, 5), None, TODAY), "5 Mar 2025")

    def test_list(self):
        got = ex.experiences(sample.hobbies_bundle(TODAY), TODAY)
        self.assertEqual([e["name"] for e in got], ["Long weekend in Lisbon", "Jazz night"])
        self.assertEqual((got[0]["place"], got[0]["people"], got[0]["when"]),
                         ("Lisbon, Portugal", "Sam Lee, Mia", "14–17 Dec"))
        self.assertEqual(ex.experiences({"rows": {}}), [])

    def test_those_days(self):
        def row(title, **p):
            return {"page_id": "x", "title": title, "properties": p}
        day = {"start": "2026-12-20", "end": None}
        bundle = {"rows": {"Habits": [], "Habits Log": [], "Daily Check-In": [],
                           "Journaling": [row("on berlin", Date=day), row("later", Date={"start": "2026-12-22"})],
                           "Movies": [row("Wings of Desire", Rating=5, **{"Last Watched": day})]}}
        got = ex.during(bundle, "2026-12-19", "2026-12-20", TODAY)
        self.assertEqual([(m["kind"], m["title"]) for m in got], [("journal", "on berlin"), ("movies", "Wings of Desire")])
        self.assertEqual(ex.during(bundle, "", ""), [])

    def test_form(self):
        form = {"name": " Weekend ", "start": "2026-12-19", "end": "2026-12-20", "type": "Travel", "city": "Berlin",
                "country": "germany", "people": "sam lee, Mia", "verdict": "ESSENTIAL", "highlight": ""}
        (new,) = ex.changes(form, "", ["Germany"], {"Berlin": "Germany"}, ["Sam Lee"])
        self.assertEqual(new["properties"], {
            "Name": "Weekend", "City": ["Berlin"], "Type": "Travel", "Verdict": "ESSENTIAL", "With": "Mia",
            "People": ["Sam Lee"], "Date": {"start": "2026-12-19", "end": "2026-12-20"}, "Country": ["Germany"]})
        # a city you have brings its country; new places come first and are linked by number
        (known,) = ex.changes({**form, "country": ""}, "", ["Germany"], {"Berlin": "Germany"}, [])
        self.assertEqual(known["properties"]["Country"], ["Germany"])
        country, one, two, new = ex.changes({**form, "country": "Morocco", "city": "Fes, Rabat"}, "", ["Germany"], {}, [])
        self.assertEqual([country["database"], one["database"], two["properties"]["Country"]], ["Countries", "Cities", ["$1"]])
        self.assertEqual((new["properties"]["City"], new["properties"]["Country"]), (["$2", "$3"], ["$1"]))
        (edit,) = ex.changes({**form, "end": "", "verdict": ""}, "abc", ["Germany"], {"Berlin": "Germany"}, [])
        self.assertEqual((edit["operation"], edit["item"], edit["properties"]["Verdict"]), ("UPDATE", "abc", None))
        self.assertIsNone(edit["properties"]["Date"]["end"])


if __name__ == "__main__":
    unittest.main()
