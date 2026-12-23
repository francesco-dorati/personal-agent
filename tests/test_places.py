"""Places: countries and cities together, what they hold, and the forms as changes."""
import datetime as dt
import unittest

from personal_agent_app import countries, places_data as pl
from personal_agent_app import sample

BUNDLE = sample.hobbies_bundle(dt.date(2026, 12, 23))


class Places(unittest.TestCase):
    def test_groups(self):
        got = {g["key"]: [(c["name"], c["flag"], [x["name"] for x in c["cities"]]) for c in g["countries"]]
               for g in pl.places(BUNDLE)}
        self.assertEqual(got, {"LIVED": [("Italy", "🇮🇹", ["Milan"])], "VISITED": [("Portugal", "🇵🇹", ["Lisbon", "Porto"])],
                               "WANT": [("Norway", "🇳🇴", [])], "OTHER": [("Canada", "🇨🇦", [])]})
        self.assertEqual(pl.places(None), [])
        lisbon = next(g for g in pl.places(BUNDLE) if g["key"] == "VISITED")["countries"][0]["cities"][0]
        self.assertEqual((lisbon["liked"], lisbon["live"], lisbon["trips"]), ("STRONG", "MODERATE", 1))

    def test_cities_and_trips_say_where_you_have_been(self):
        def row(title, **p):
            return {"page_id": title, "title": title, "properties": p}
        got = pl.places({"rows": {
            "Countries": [row("Morocco"), row("Spain", **{"Been There": "VISITED"})],
            "Cities": [row("Atlantis"), row("Barcelona", Country=["Spain"], **{"Been There": "LIVED"})],
            "Experiences": [row("Trip", Country=["Morocco"])]}})
        self.assertEqual([(g["key"], [c["name"] for c in g["countries"]]) for g in got],
                         [("LIVED", ["Spain"]), ("VISITED", ["Morocco"]), ("OTHER", ["No country yet"])])

    def test_what_a_place_holds(self):
        self.assertEqual([t["title"] for t in pl.trips(BUNDLE, "Italy", True)], ["Jazz night"])
        self.assertEqual([t["title"] for t in pl.trips(BUNDLE, "Lisbon", False)], ["Long weekend in Lisbon"])
        self.assertEqual(pl.work(BUNDLE, "Italy"), (["Example Lab"], []))

    def test_add(self):
        form = {"name": " Oslo ", "country": "norway", "been": "VISITED", "liked": "STRONG", "live": "AVOID"}
        (city,) = pl.add(form, False, ["Norway"])
        self.assertEqual(city["properties"], {"Name": "Oslo", "Country": ["Norway"], "Been There": "VISITED",
                                              "Liked": "STRONG", "Would Live": "AVOID"})
        country, city = pl.add({**form, "country": "Peru"}, False, ["Norway"])
        self.assertEqual(country["properties"], {"Name": "Peru", "Been There": "VISITED", "Region": "SOUTH-AMERICA"})
        self.assertEqual(city["properties"]["Country"], ["$1"])
        (country,) = pl.add({"name": "Japan", "been": "", "live": "STRONG"}, True, [])
        self.assertEqual(country["properties"], {"Name": "Japan", "Region": "ASIA", "Appeal": "STRONG"})

    def test_rename(self):
        (edit,) = pl.rename("abc", "Oslo", "", False, ["Norway"])
        self.assertEqual(edit["properties"], {"Name": "Oslo", "Country": []})
        self.assertEqual(len(pl.rename("abc", "Lima", "Peru", False, ["Norway"])), 2)

    def test_flags(self):
        self.assertEqual([countries.flag(n) for n in ("South Korea", "hong kong", "USA", "Narnia")],
                         ["🇰🇷", "🇭🇰", "🇺🇸", ""])
        self.assertEqual(countries.region("Morocco"), "AFRICA")
        self.assertTrue({r for r in countries.REGIONS} == {"EUROPE", "ASIA", "NORTH-AMERICA", "SOUTH-AMERICA", "AFRICA", "OCEANIA"})


if __name__ == "__main__":
    unittest.main()
