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

    def test_a_longer_stay(self):
        d = dt.date
        self.assertEqual([ex.months(d(2026, 2, 1), d(2026, 7, 10)), ex.months(d(2026, 10, 1), d(2027, 3, 31)),
                          ex.months(d(2026, 10, 1), None)], ["Feb – Jul 2026", "Oct 2026 – Mar 2027", "since Oct 2026"])

        def row(title, start, end, **p):
            return {"page_id": title, "title": title, "properties": {"Date": {"start": start, "end": end}, **p}}
        bundle = {"rows": {"Countries": [], "Experiences": [
            row("Erasmus", "2026-02-01", "2026-07-10", Type="Living"), row("Morocco trip", "2026-05-02", "2026-05-06"),
            row("Weekend in Berlin", "2026-12-18", "2026-12-20")]}}
        stay = next(e for e in ex.experiences(bundle, TODAY) if e["type"] == "Living")
        self.assertEqual((stay["when"], [m["title"] for m in ex.meanwhile(bundle, stay, TODAY)]),
                         ("Feb – Jul 2026", ["Morocco trip"]))
        city, _ = ex.changes({"name": "Erasmus", "start": "2026-02-01", "type": "Living", "city": "Barcelona"}, "", [], {}, [])
        self.assertEqual(city["properties"]["Been There"], "LIVED")

    def test_one_trip_many_places(self):
        form = {"name": "Summer school", "start": "2026-07-04", "end": "2026-08-03", "type": "Travel",
                "city": "Shanghai, Beijing, Hong Kong", "country": "China, Hong Kong, Macao"}
        *new, trip = ex.changes(form, "abc", ["China", "Hong Kong"], {"Shanghai": "China"}, [])
        self.assertEqual([(c["database"], c["properties"]["Name"], c["properties"].get("Country")) for c in new],
                         [("Countries", "Macao", None), ("Cities", "Beijing", None), ("Cities", "Hong Kong", ["Hong Kong"])])
        self.assertEqual((trip["properties"]["City"], trip["properties"]["Country"]),
                         (["Shanghai", "$2", "$3"], ["China", "Hong Kong", "$1"]))

    def test_a_part_of_a_longer_trip(self):
        def row(title, start, end):
            return {"page_id": title, "title": title, "properties": {"Date": {"start": start, "end": end}, "Type": "Travel"}}
        bundle = {"rows": {"Experiences": [row("Summer school", "2026-07-04", "2026-08-03"),
                                           row("Great Wall", "2026-07-20", None), row("Later", "2026-08-02", "2026-08-09")]}}
        by_name = {e["name"]: e for e in ex.experiences(bundle, TODAY)}
        inside = lambda n: [m["title"] for m in ex.meanwhile(bundle, by_name[n], TODAY)]        # noqa: E731
        self.assertEqual((inside("Summer school"), inside("Great Wall")), (["Great Wall"], []))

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
