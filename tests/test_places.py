"""Places: countries and cities together, what they hold, and the form as changes."""
import datetime as dt
import unittest

from personal_agent_app import places_data as pl
from personal_agent_app import sample

BUNDLE = sample.hobbies_bundle(dt.date(2026, 12, 23))


class Places(unittest.TestCase):
    def test_groups(self):
        got = {g["title"]: [(c["name"], [x["name"] for x in c["cities"]]) for c in g["countries"]] for g in pl.places(BUNDLE)}
        self.assertEqual(got, {"Lived": [("Italy", ["Milan"])], "Visited": [("Portugal", ["Lisbon", "Porto"])],
                               "Want to go": [("Norway", [])], "Not been": [("Canada", [])]})
        self.assertEqual(pl.places(None), [])

    def test_visited_through_a_trip_and_city_without_country(self):
        def row(title, **p):
            return {"page_id": title, "title": title, "properties": p}
        got = pl.places({"rows": {"Countries": [row("Morocco")], "Cities": [row("Atlantis")],
                                  "Experiences": [row("Trip", Country=["Morocco"])]}})
        self.assertEqual([(g["title"], [c["name"] for c in g["countries"]]) for g in got],
                         [("Visited", ["Morocco"]), ("Not been", ["No country yet"])])

    def test_linked(self):
        self.assertEqual([(x["kind"], x["title"]) for x in pl.linked(BUNDLE, "Italy", False)],
                         [("trip", "Jazz night"), ("organization", "Example Lab")])
        self.assertEqual([x["title"] for x in pl.linked(BUNDLE, "Lisbon", True)], ["Long weekend in Lisbon"])

    def test_form(self):
        form = {"name": "Oslo", "country": "Norway", "been": "VISITED", "liked": "", "notes": ""}
        (new,) = pl.changes(form, "", False, ["Norway"])
        self.assertEqual(new["properties"], {"Name": "Oslo", "Country": ["Norway"], "Been There": "VISITED"})
        country, city = pl.changes({**form, "country": "Peru"}, "", False, ["Norway"])
        self.assertEqual((country["database"], city["properties"]["Country"]), ("Countries", ["$1"]))
        (edit,) = pl.changes(form, "abc", False, ["Norway"])
        self.assertIsNone(edit["properties"]["Liked"])
        (edit,) = pl.changes({**form, "liked": "STRONG"}, "abc", True, [])
        self.assertEqual((edit["database"], edit["properties"]), ("Countries", {"Been There": "VISITED", "Appeal": "STRONG"}))


if __name__ == "__main__":
    unittest.main()
