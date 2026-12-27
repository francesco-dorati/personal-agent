"""The Sleep card's numbers.   python -m unittest discover tests"""
import datetime as dt
import unittest
import unittest.mock

from personal_agent_app import sample, sleep_data

TODAY = dt.date(2026, 12, 26)
WATCH = {"Sleep hours": 8.46, "Wake-up time": 11.48, "Fell asleep": 2.67, "Deep sleep": 34, "REM sleep": 180, "Time awake": 21,
         "Breathing rate": 12.9}


def rows(**days):
    return {"rows": {"Daily Check-In": [{"title": k, "properties": {"Date": {"start": f"2026-12-{k[1:]}"}, **v}}
                                        for k, v in days.items()]}}


class Sleep(unittest.TestCase):
    def test_a_night_from_the_watch(self):
        n = sleep_data.view(rows(d26=WATCH), "2026-12-26", TODAY)
        self.assertEqual((n["title"], n["hours"], n["times"]), ("Last night", "8h28", "2:40 → 11:29"))
        self.assertEqual([(x["label"], x["value"]) for x in n["stages"]],
                         [("Deep", "34m"), ("Core", "4h54"), ("REM", "3h00"), ("Awake", "21m")])
        self.assertAlmostEqual(sum(float(x["share"][:-1]) for x in n["stages"]), 100, delta=0.3)
        self.assertEqual(n["vitals"], [{"value": "12.9/min", "label": "breaths"}])
        self.assertEqual((len(n["columns"]), n["columns"][-1]["chosen"]), (14, True))

    def test_typed_nights_and_the_average(self):
        n = sleep_data.view(b := rows(d22={"Sleep hours": 4.5, "Wake-up time": 4.33}, d21={"Sleep hours": 7.5},
                                 d24={"Sleep hours": 10, "Wake-up time": 12.92}, d25={"Sleep hours": 8.5, "Wake-up time": 10},
                                 d26=WATCH), "2026-12-26", TODAY)
        col = {c["iso"][-2:]: c for c in n["columns"]}
        self.assertEqual(col["22"]["tip"], "Tue 22 Dec: 4h30, about 23:50 → 4:20")
        self.assertEqual((col["21"]["shown"], col["21"]["tip"]), (False, "Mon 21 Dec: 7h30, no times"))
        self.assertEqual(col["23"]["tip"], "Wed 23 Dec: nothing logged")
        numbers = {x["label"]: x["value"] for x in sleep_data.insights(b, [], None, TODAY)["numbers"]}
        self.assertEqual([numbers[k] for k in ("average, all nights", "usually asleep", "usually up")], ["7h48", "1:44", "9:41"])
        squares = {c["iso"][-2:]: c for w in sleep_data.calendar(b, TODAY) for c in w["cells"] if not c["blank"]}
        self.assertEqual((min(squares), max(squares)), ("21", "26"))                # from the first night to today
        self.assertEqual((squares["22"]["colour"], squares["24"]["colour"]), (sleep_data.BLUES[0], sleep_data.BLUES[4]))
        self.assertEqual((squares["23"]["count"], squares["25"]["count"]), ("nothing logged", "8h30, 1:30 → 10:00"))
        for c in n["columns"]:
            self.assertLessEqual(float(c["top"][:-1]) + float(c["height"][:-1]), 100.1)

    def test_a_past_day_and_an_empty_one(self):
        past = sleep_data.view(rows(d10=WATCH), "2026-12-10", TODAY)
        self.assertEqual((past["title"], past["has"], past["columns"][-1]["iso"]), ("Night to Thu 10 Dec", True, "2026-12-17"))
        none = sleep_data.view(rows(d10=WATCH), "2026-12-26", TODAY)
        self.assertEqual((none["any"], none["has"], none["ticks"]), (True, False, []))
        self.assertFalse(sleep_data.view(None, "2026-12-26", TODAY)["any"])

    def test_changed_by_hand_drops_the_stages(self):
        n = sleep_data.view(rows(d26={**WATCH, "Wake-up time": 5}), "2026-12-26", TODAY)
        self.assertEqual(n["stages"], [])

    def test_what_it_goes_with(self):
        # nights 1-12: after a day with Drinks (odd days) asleep at 2:00 for 8h, otherwise at 0:00 for 7h
        days, logs = {}, []
        for i in range(1, 13):
            late = i % 2 == 0
            days[f"d{i:02d}"] = {"Sleep hours": 8 if late else 7, "Wake-up time": 10 if late else 7,
                                 "Evening Energy": 80 if late else 50, "Log Complete": i != 5}
            if late:                    # every other one is logged after midnight: still the same evening
                stamp = f"2026-12-{i:02d}T01:10:00.000+01:00" if i % 4 == 0 else f"2026-12-{i - 1:02d}"
                logs.append({"title": "Drinks", "properties": {"Date": {"start": stamp}, "Habit": ["Drinks"]}})
        b = rows(**days)
        b["rows"]["Habits Log"] = logs
        faces = [{"name": "Drinks", "slug": "drinks"}, {"name": "Never", "slug": "never"}]
        with unittest.mock.patch.object(sleep_data, "_time_of", lambda t: t[11:16]):
            x = sleep_data.insights(b, faces, lambda day: "Milan" if day < "2026-12-05" else "Berlin", TODAY)
        self.assertEqual([(e["name"], e["nights"], e["bed"]["text"], e["slept"]["text"]) for e in x["effects"]],
                         [("Drinks", 6, "2h00 later", "1h00 longer")])
        # two short nights after days not marked as logged: whether there were drinks is unknown, so they don't count
        more = rows(**days, d13={"Log Complete": False}, d14={"Sleep hours": 3, "Wake-up time": 7}, d16={"Sleep hours": 3})
        more["rows"]["Habits Log"] = logs
        self.assertEqual(sleep_data.effects(more, faces)[0]["slept"]["text"], "1h00 longer")
        self.assertEqual((x["effects"][0]["bed"]["right"], x["effects"][0]["slept"]["right"]), ("100%", "50%"))
        self.assertEqual(x["after"]["data"], [{"label": "Evening energy", "long": 80, "short": 50}])
        self.assertEqual(sorted(p["label"] for p in x["places"]), ["Berlin · 8 nights", "Milan · 4 nights"])
        self.assertEqual(x["numbers"][0]["value"], "7h30")
        self.assertEqual(sleep_data.after_habit(x["effects"], "Drinks"), [{"value": "2h00 later", "label": "asleep, the night after"}])
        self.assertEqual(sleep_data.after_habit(x["effects"], "Never"), [])

    def test_too_little_says_nothing(self):
        x = sleep_data.insights(rows(d26=WATCH), [{"name": "Drinks"}], None, TODAY)
        self.assertEqual((x["subtitle"], x["effects"], x["after"]["data"], x["weekdays"], x["weeks"], x["stages"]),
                         ("1 night since 26 Dec", [], [], [], [], []))
        self.assertEqual(sleep_data.insights(None, [], None, TODAY)["numbers"], [])

    def test_the_sample(self):
        self.assertTrue(sleep_data.view(sample.bundle(TODAY), TODAY.isoformat(), TODAY)["has"])


if __name__ == "__main__":
    unittest.main()
