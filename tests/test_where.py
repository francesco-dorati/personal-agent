"""Where you were: said once, kept until it changes, with trips and longer stays by themselves."""
import unittest

from personal_agent_app import habits_data, where_data as w


def row(title, **p):
    return {"page_id": title, "title": title, "properties": p}


def trip(name, start, end, city=(), kind="Travel", country=()):
    return row(name, Date={"start": start, "end": end}, City=list(city), Country=list(country), Type=kind)


HOBBIES = {"rows": {"Cities": [row("Bilbao")], "Experiences": [
    trip("Erasmus", "2026-02-01", "2026-06-27", ["Barcelona"], "Living"),
    trip("Morocco trip", "2026-05-02", "2026-05-06", ["Marrakech"]),
    trip("China trip", "2026-07-04", "2026-08-03", [], None),
    trip("Hildesheim", "2026-10-01", "2027-03-31", ["Hildesheim"], "Living"),
    trip("Weekend in Berlin", "2026-12-18", "2026-12-20", ["Berlin"])]}}


def habits(**days):
    """{day: city} said that day and still true after; (city, "") is that day only, (city, day) up to it."""
    rows = []
    for d, c in days.items():
        city, until = c if isinstance(c, tuple) else (c, None)
        rows.append(row(d, Date={"start": d}, City=[city], **{"Still There": until is None,
                                                              "City Until": {"start": until} if until else None}))
    return {"rows": {"Daily Check-In": rows}}


def on(day, said=None):
    got = w.where(habits(**(said or {})), HOBBIES, day)
    return got["label"], got["why"]


class Where(unittest.TestCase):
    def test_experiences_alone(self):
        self.assertEqual(on("2026-01-10"), ("", ""))
        self.assertEqual(on("2026-03-01"), ("Barcelona", "from Erasmus"))
        self.assertEqual(on("2026-05-04"), ("Marrakech", "from Morocco trip"))
        self.assertEqual(on("2026-05-07"), ("Barcelona", "from Erasmus"))
        self.assertEqual(on("2026-07-01"), ("", ""))                       # the Erasmus is over
        self.assertEqual(on("2026-07-10"), ("China trip", "from China trip"))
        self.assertEqual(on("2026-12-21"), ("Hildesheim", "from Hildesheim"))

    def test_said_once_and_kept(self):
        home = {"2026-12-22": "Milan"}
        self.assertEqual(on("2026-12-21", home), ("Hildesheim", "from Hildesheim"))
        self.assertEqual(on("2026-12-22", home), ("Milan", ""))
        self.assertEqual(on("2027-01-05", home), ("Milan", "since 22 Dec"))
        back = {**home, "2027-01-07": "Hildesheim"}
        self.assertEqual(on("2027-02-01", back), ("Hildesheim", "since 7 Jan"))
        self.assertEqual(on("2027-04-02", back), ("", ""))                 # the stay is over
        # said before a longer stay starts: the stay wins from its first day
        self.assertEqual(on("2026-10-02", {"2026-09-01": "Milan"}), ("Hildesheim", "from Hildesheim"))

    def test_said_during_a_trip(self):
        china = {"2026-07-05": "Shanghai", "2026-07-12": "Beijing"}
        self.assertEqual([on(d, china)[0] for d in ("2026-07-04", "2026-07-08", "2026-07-20", "2026-08-10")],
                         ["China trip", "Shanghai", "Beijing", ""])
        # home on the last day of the trip: that's where you stay
        self.assertEqual(on("2026-12-22", {"2026-12-20": "Milan"}), ("Milan", "since 20 Dec"))

    def test_a_past_day_changes_only_itself(self):
        said = {"2026-12-22": "Valenza", "2026-12-30": ("Milan", ""), "2026-03-10": ("Bilbao", "")}
        self.assertEqual([on(d, said)[0] for d in ("2026-12-29", "2026-12-30", "2026-12-31")], ["Valenza", "Milan", "Valenza"])
        self.assertEqual([on(d, said)[0] for d in ("2026-03-10", "2026-03-11", "2026-11-01", "2026-12-21")],
                         ["Bilbao", "Barcelona", "Hildesheim", "Hildesheim"])

    def test_a_stretch_of_past_days(self):
        said = {"2026-07-05": ("Shanghai", "2026-07-12"), "2026-07-08": ("Suzhou", "")}
        self.assertEqual([on(d, said) for d in ("2026-07-07", "2026-07-08", "2026-07-12", "2026-07-13")],
                         [("Shanghai", "5 Jul to 12 Jul"), ("Suzhou", ""), ("Shanghai", "5 Jul to 12 Jul"),
                          ("China trip", "from China trip")])
        # it wins over a trip in the middle, and over what was going on before
        self.assertEqual(on("2026-12-19", {"2026-12-17": ("Milan", "2026-12-19")})[0], "Milan")

    def test_recent(self):
        self.assertEqual(w.recent(habits(**{"2026-12-22": "Milan"}), HOBBIES),
                         ["Milan", "Berlin", "Hildesheim", "Marrakech", "Barcelona", "Bilbao"])

    def test_only_a_city_is_not_a_check_in(self):
        self.assertTrue(habits_data.only_city({"City": ["Milan"], "Log Complete": False, "Sleep hours": None}))
        self.assertFalse(habits_data.only_city({"City": ["Milan"], "Sleep hours": 8}))
        self.assertFalse(habits_data.only_city({"City": None}))


if __name__ == "__main__":
    unittest.main()
