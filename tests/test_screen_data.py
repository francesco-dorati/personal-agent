"""Screen time: the day, the weeks, and what goes with it.   python -m unittest discover tests"""
import datetime as dt
import unittest
from statistics import median

from personal_agent_app import cross_data, habits_data, sample, screen_data, sleep_data

TODAY = dt.date(2026, 12, 28)
YESTERDAY = "2026-12-27"
FACES = [{"name": "Read", "category": "Mind", "slug": "read", "colour": "#112233", "id": "HAB-1", "icon_kind": "", "icon": ""}]


def day(back: int, minutes=None, apps="", **more) -> dict:
    d = (TODAY - dt.timedelta(days=back)).isoformat()
    return {"title": d, "properties": {"Date": {"start": d}, "Log Complete": True, "Screen time": minutes, "Screen time apps": apps, **more}}


def bundle(days: list[dict], reads=()) -> dict:
    log = lambda b: {"title": "Read", "properties": {"Date": {"start": (TODAY - dt.timedelta(days=b)).isoformat()}, "Habit": ["Read"]}}  # noqa: E731
    return {"rows": {"Daily Check-In": days, "Habits Log": [log(b) for b in reads],
                     "Habits": [{"title": "Read", "properties": {"Status": "ACTIVE", "Category": ["Mind"]}}]}}


class Day(unittest.TestCase):
    def setUp(self):
        self.b = bundle([day(1, 100, "48m Clips (Social)\n30m App (beta) (Everyday)\n20m Chat (Messages)"),
                         day(2, 60, "60m Clips (Entertainment)"), day(3)])

    def test_each_day_shows_its_own_data_only(self):
        today = screen_data.view(self.b, TODAY.isoformat(), TODAY)
        self.assertEqual((today["any"], today["has"], today["value"], today["apps"], today["parts"]), (True, False, "", [], []))
        self.assertEqual((today["title"], today["missing"]), ("Monday 28 Dec", "Arrives tomorrow morning"))
        self.assertEqual([(c["chosen"], c["shown"]) for c in today["columns"][-2:]], [(False, True), (True, False)])
        v = screen_data.view(self.b, YESTERDAY, TODAY)
        self.assertEqual((v["title"], v["value"], v["note"]), ("Sunday 27 Dec", "1h40", "mostly social"))
        self.assertEqual([(p["label"], p["value"]) for p in v["parts"]], [("Social", "48m"), ("Messages", "20m"), ("Everyday", "30m"), ("Other", "2m")])
        self.assertEqual([a["name"] for a in v["apps"]], ["Clips", "App (beta)", "Chat"])
        self.assertEqual((v["columns"][-2]["chosen"], v["columns"][-2]["level"]), (True, "100%"))

    def test_a_day_without_it(self):
        v = screen_data.view(self.b, (TODAY - dt.timedelta(days=3)).isoformat(), TODAY)
        self.assertEqual((v["any"], v["has"], v["value"], v["apps"]), (True, False, "", []))
        self.assertFalse(screen_data.view(bundle([day(1)]), TODAY.isoformat(), TODAY)["any"])
        self.assertFalse(screen_data.view(None, "nonsense", TODAY)["any"])

    def test_an_app_has_the_category_of_its_newest_day_everywhere(self):
        v = screen_data.view(self.b, (TODAY - dt.timedelta(days=2)).isoformat(), TODAY)
        self.assertEqual(v["apps"][0]["category"], "Social")
        self.assertEqual(screen_data.recategorise(self.b, "Clips", "Games"), "Social")
        self.assertEqual(screen_data.view(self.b, (TODAY - dt.timedelta(days=2)).isoformat(), TODAY)["apps"][0]["category"], "Games")
        self.assertEqual(screen_data.recategorise(self.b, "Nope", "Games"), "")

    def test_against_your_usual(self):
        b = bundle([day(1, 200)] + [day(n, 100) for n in range(2, 9)])
        self.assertEqual(screen_data.view(b, YESTERDAY, TODAY)["against"], "1h40 more than usual")

    def test_the_days_alone_are_not_a_check_in_for_the_place(self):
        self.assertTrue(habits_data.only_city({"City": ["Rome"], "Screen time": 50}))


class Together(unittest.TestCase):
    def setUp(self):
        reads = range(1, 31, 2)
        self.b = bundle([day(n, (100 if n in reads else 190) + n / 100, "50m Clips (Social)", **{"Sleep hours": 8 if n - 1 in range(1, 31, 2) else 7,
                             "Wake-up time": 8, "Day type": ["Work"] if n % 3 else ["Free"]}) for n in range(1, 31)], reads)

    def test_habits(self):
        row = screen_data.with_habits(self.b, FACES, today=TODAY)[0]
        self.assertEqual((row["phone"]["text"], row["days"]), ("1h30 less", 15))
        self.assertEqual(screen_data.for_habit([row], "Read")[0]["value"], "1h30 less")
        self.assertEqual(screen_data.for_habit([row], "Run"), [])

    def test_a_habit_you_only_have_at_home_is_not_the_reason(self):
        """At home: more phone, and reading. Away: neither. Day against day in the same place, nothing is left."""
        home = range(1, 16)
        noise = lambda n: (n * 7 % 11) * 4                                   # noqa: E731
        b = bundle([day(n, (300 if n in home else 120) + noise(n)) for n in range(1, 31)], [n for n in home if n % 3])
        place = lambda d: "Home" if (TODAY - d).days in home else "Away"     # noqa: E731
        self.assertTrue(screen_data.with_habits(b, FACES, today=TODAY))
        self.assertEqual(screen_data.with_habits(b, FACES, place, TODAY), [])
        usual = screen_data.averages(b, place)
        self.assertEqual([(p["name"], p["days"], p["width"]) for p in usual["places"]][0], ("Home", 15, "100%"))
        self.assertEqual(usual["kinds"], [])

    def test_a_difference_chance_could_make_is_not_shown(self):
        b = bundle([day(n, 100 + (n * 37 % 100)) for n in range(1, 31)], range(1, 31, 3))
        self.assertEqual(screen_data.with_habits(b, FACES, today=TODAY), [])

    def test_days_not_logged_are_unknown(self):
        for r in self.b["rows"]["Daily Check-In"]:
            r["properties"]["Log Complete"] = False
        self.assertEqual(screen_data.with_habits(self.b, FACES, today=TODAY), [])

    def test_nights_and_kinds_of_day(self):
        n = screen_data.nights_after(self.b)
        self.assertEqual(n["slept"]["text"], sleep_data.length(-self.longer()) + " shorter")
        self.assertEqual({k["name"] for k in screen_data.averages(self.b)["kinds"]}, {"Work", "Free"})
        self.assertEqual(screen_data.nights_after(bundle([day(1, 50)]))["split"], "")
        self.assertEqual(screen_data.day_before(self.b, (TODAY - dt.timedelta(days=1)).isoformat()), "3h10")

    def longer(self):
        """The same worked out by hand."""
        nights, days = sleep_data._nights(self.b), screen_data._days(self.b)
        one = dt.timedelta(days=1)
        some = lambda ok: [nights[d + one]["hours"] for d, x in days.items() if d + one in nights and ok(x["minutes"])]      # noqa: E731
        split = median(x["minutes"] for d, x in days.items() if d + one in nights)
        a, b = some(lambda m: m > split), some(lambda m: m <= split)
        return sum(a) / len(a) - sum(b) / len(b)

    def test_all_the_days(self):
        x = screen_data.insights(self.b, TODAY)
        self.assertEqual([s["name"] for s in x["series"]], ["Social", "Other"])
        self.assertEqual((x["most"][0]["name"], x["most"][0]["value"], len(x["weekdays"])), ("Clips", "50m", 7))
        self.assertEqual(screen_data.insights({}, TODAY)["numbers"], [])

    def test_the_last_weeks_side_by_side(self):
        x = cross_data.analyze(self.b, FACES, lambda iso: {"city": "Rome" if iso > "2026-12-20" else "Oslo", "label": "", "why": ""}, [], TODAY)
        d = x["days"]
        self.assertEqual((len(d["heads"]), [(p["name"], p["days"]) for p in d["places"]]), (28, [("Oslo", 20), ("Rome", 8)]))
        self.assertEqual([(b["label"], b["cells"][-1]["height"]) for b in d["bars"]], [("Screen time", "0%"), ("Slept", "0%")])
        self.assertIn("nothing yet", d["bars"][0]["cells"][-1]["tip"])
        self.assertEqual([(r["label"], sum(c["colour"] == "#112233" for c in r["cells"])) for r in d["rows"]], [("Day type", 0), ("Read", 14)])
        e = x["extremes"]
        self.assertTrue(all(i["value"] == "1h40" and i["did"] for i in e["light"]) and all(not i["did"] for i in e["heavy"]))
        self.assertEqual((len(e["light"]), e["heavy"][0]["place"]), (4, "Oslo"))
        self.assertIn("of your waking hours", [h["head"] for h in x["highlights"]])
        self.assertEqual(cross_data.analyze(bundle([day(1, 50)]), FACES, lambda iso: {"city": "", "label": "", "why": ""}, [], TODAY)["extremes"]["light"], [])

    def test_good_days_with_less_of_it(self):
        for n, r in enumerate(self.b["rows"]["Daily Check-In"]):
            r["properties"]["Satisfaction"] = (80 if r["properties"]["Screen time"] < 150 else 40) + n % 3
        b = {"rows": {**self.b["rows"], "Daily Check-In": self.b["rows"]["Daily Check-In"] + [day(n, Satisfaction=100) for n in range(31, 45)]}}
        found = [i for i in cross_data.feel(b, [], habits_data.logged_days(b)) if i["label"] == "Life"]
        self.assertEqual((len(found), found[0]["on"], found[0]["off"]), (1, 81, 41))              # the days without screen time don't count

    def test_the_year_has_a_line(self):
        x = cross_data.analyze(self.b, FACES, lambda iso: {"city": "", "label": "", "why": ""}, [], TODAY)
        self.assertIn("Screen time", [n["label"] for n in x["year"]["lanes"]])
        self.assertIn("screen time", x["week"]((TODAY - dt.timedelta(days=7)).isoformat())["numbers"])


class Sample(unittest.TestCase):
    def test_it_shows_every_part(self):
        b = sample.bundle(TODAY)
        x = screen_data.insights(b, TODAY)
        self.assertTrue(all(x.values()))
        self.assertTrue(screen_data.averages(b)["kinds"])


if __name__ == "__main__":
    unittest.main()
