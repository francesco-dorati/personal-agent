"""Analysis: links between different sides of life.   python -m unittest discover tests"""
import datetime as dt
import unittest

from personal_agent_app import cross_data, habits_data, sample

TODAY = dt.date(2026, 12, 26)
DAYS = [TODAY - dt.timedelta(days=n) for n in range(80, 0, -1)]
FACES = [{"name": n, "category": c, "slug": n.lower(), "colour": "#112233", "id": "", "icon_kind": "", "icon": ""}
         for n, c in (("Drinks", "Bad"), ("Out", "Social"), ("Party", "Social"), ("Run", "Health"), ("New movie", "Fun"))]


def bundle(logs: dict, logged=DAYS, films=(), checkins=None):
    day = lambda d, **p: {"title": d.isoformat(), "properties": {"Date": {"start": d.isoformat()}, **p}}            # noqa: E731
    return {"rows": {
        "Habits": [{"title": f["name"], "properties": {"Status": "ACTIVE", "Category": [f["category"]]}} for f in FACES],
        "Habits Log": [day(d, Habit=[name]) for name, days in logs.items() for d in days],
        "Daily Check-In": [day(d, **{"Log Complete": True, **(checkins or {}).get(d, {})}) for d in logged],
        "Movies": [{"title": f"Film {d.day}", "properties": {"Last Watched": {"start": d.isoformat()}, "Rating": 4}} for d in films]}}


def where(iso):
    return {"city": "Barcelona" if iso < DAYS[40].isoformat() else "Berlin", "label": "", "why": ""}


class Cross(unittest.TestCase):
    def setUp(self):
        self.out = DAYS[::3]
        self.b = bundle({"Out": self.out, "Party": self.out, "Drinks": self.out[:-2] + [DAYS[1]], "Run": DAYS[::2]},
                        films=[d for d in DAYS if d not in self.out][::2])
        self.x = cross_data.analyze(self.b, FACES, where, [], TODAY)

    def test_what_comes_together(self):
        pairs = {(i["a"]["name"], i["b"]["name"]): i for i in self.x["same"]}
        drinks = next(i for k, i in pairs.items() if set(k) == {"Out", "Drinks"})
        self.assertTrue(drinks["more"] and drinks["on"] > 90 and drinks["off"] < 5)
        names = {frozenset(k) for k in pairs}
        self.assertNotIn(frozenset(("Out", "Party")), names)             # the same side of life
        self.assertNotIn(frozenset(("Out", "Run")), names)               # nothing between them
        film = next(i for k, i in pairs.items() if set(k) == {"New movie", "Drinks"})        # films from their own database
        self.assertFalse(film["more"])
        self.assertTrue(film["times"].endswith("less") or film["times"] == "never")
        self.assertEqual(len(self.x["highlights"]) >= 2, True)

    def test_the_same_months_alone_are_not_a_link(self):
        """Two things done a lot in the same month and not in the other, but not on the same days."""
        first, last = DAYS[:26], DAYS[60:]
        b = bundle({"Drinks": first[::2] + last[:1], "Run": first[::3] + first[1::3] + last[1:2]})
        self.assertEqual(cross_data.analyze(b, FACES, where, [], TODAY)["same"], [])

    def test_unlogged_days_are_unknown(self):
        b = bundle({"Out": self.out, "Drinks": self.out}, logged=self.out)
        self.assertEqual(cross_data.analyze(b, FACES, where, [], TODAY)["same"], [])          # no day known to be without

    def test_places_and_the_year(self):
        place = self.x["places"]
        self.assertEqual([c["name"] for c in place["cities"]], ["Barcelona", "Berlin"])
        self.assertEqual(next(r for r in place["rows"] if r["name"] == "Run")["values"][0]["text"], "3.5")
        self.assertIn("Film ratings", [r["name"] for r in place["rows"]])
        year = self.x["year"]
        self.assertEqual(sum(p["weeks"] for p in year["places"]), len(year["weeks"]))
        self.assertTrue(all(len(n["cells"]) == len(year["weeks"]) for n in year["lanes"]))
        w = self.x["week"](year["weeks"][3]["iso"])
        self.assertEqual((w["place"], w["known"]), ("Barcelona", "7 of 7 days logged"))
        self.assertTrue(w["did"] and w["films"])

    def test_how_days_feel_needs_enough_of_them(self):
        rate = lambda days: {d: {"Satisfaction": (80 if d in self.out else 50) + d.day % 3} for d in days}            # noqa: E731
        few = bundle({"Out": self.out}, checkins=rate(DAYS[:9]))
        self.assertEqual(cross_data.analyze(few, FACES, where, [], TODAY)["feel"], [])
        many = cross_data.analyze(bundle({"Out": self.out}, checkins=rate(DAYS[:30])), FACES, where, [], TODAY)
        self.assertEqual([(i["a"]["name"], i["label"], i["more"]) for i in many["feel"]], [("Out", "Life", True)])
        self.assertEqual(many["rated"], 30)

    def test_nothing_and_the_sample(self):
        for b in (None, {"rows": {}}, sample.bundle(TODAY)):
            faces = [habits_data.face(h) for h in habits_data.analyze(b, TODAY).get("_judged", [])]
            x = cross_data.analyze(b, faces, where, [], TODAY)
            self.assertEqual(sum(p["weeks"] for p in x["year"]["places"]), len(x["year"]["weeks"]))
