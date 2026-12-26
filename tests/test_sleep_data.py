"""The Sleep card's numbers.   python -m unittest discover tests"""
import datetime as dt
import unittest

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
        self.assertEqual((n["title"], n["hours"], n["times"], n["versus"]), ("Last night", "8h28", "2:40 → 11:29", ""))
        self.assertEqual([(x["label"], x["value"]) for x in n["stages"]],
                         [("Deep", "34m"), ("Core", "4h54"), ("REM", "3h00"), ("Awake", "21m")])
        self.assertAlmostEqual(sum(float(x["share"][:-1]) for x in n["stages"]), 100, delta=0.3)
        self.assertEqual(n["vitals"], [{"value": "12.9/min", "label": "breaths"}])
        self.assertEqual((len(n["columns"]), n["columns"][-1]["chosen"], n["averages"]), (14, True, []))

    def test_typed_nights_and_the_average(self):
        n = sleep_data.view(rows(d22={"Sleep hours": 4.5, "Wake-up time": 4.33}, d21={"Sleep hours": 7.5},
                                 d24={"Sleep hours": 10, "Wake-up time": 12.92}, d25={"Sleep hours": 8.5, "Wake-up time": 10},
                                 d26=WATCH), "2026-12-26", TODAY)
        col = {c["iso"][-2:]: c for c in n["columns"]}
        self.assertEqual(col["22"]["tip"], "Tue 22 Dec: 4h30, about 23:50 → 4:20")
        self.assertEqual((col["21"]["shown"], col["21"]["tip"]), (False, "Mon 21 Dec: 7h30, no times"))
        self.assertEqual(col["23"]["tip"], "Wed 23 Dec: nothing logged")
        self.assertEqual(n["versus"], "50m more than your average")
        self.assertEqual([a["value"] for a in n["averages"]], ["7h48", "1:44", "9:41"])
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

    def test_the_sample(self):
        self.assertTrue(sleep_data.view(sample.bundle(TODAY), TODAY.isoformat(), TODAY)["has"])


if __name__ == "__main__":
    unittest.main()
