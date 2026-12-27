"""Workouts from the watch: the times the Shortcut sends, and the logs they become."""
from __future__ import annotations

import datetime as dt
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from starlette.testclient import TestClient

from personal_agent import habits, server, workouts
from personal_agent.query import QueryError
from personal_agent.server import build_http_app
from personal_agent.values import decode

import test_proposals as tp
from test_proposals import CHECKIN, HABITS, LOGS, FakeWS

NUMBERS = ("Minutes", "Distance", "Heart rate", "Calories")
NOW = dt.datetime(2026, 12, 27, 20, tzinfo=dt.timezone.utc)


def line(when, habit="Hike", day=27):
    return f"{habit} 2026-12-{day}T{when}:00+01:00"


class Workouts(unittest.TestCase):
    def setUp(self):
        self.ws = FakeWS()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ws.settings = types.SimpleNamespace(**{**vars(self.ws.settings), "state_dir": Path(folder.name),
                                                    "timezone": "Europe/Berlin"})
        db = next(d for d in self.ws.registry().databases if d.data_source_id == LOGS)
        for patch in (mock.patch.object(db, "properties", [*db.properties, *(tp.prop(n, "number") for n in NUMBERS)]),
                      mock.patch.dict(tp.TYPES, {LOGS: {**tp.TYPES[LOGS], **dict.fromkeys(NUMBERS, "number")}})):
            patch.start()
            self.addCleanup(patch.stop)
        for name in ("Hike", "Excercise"):
            self.ws.seed(HABITS, Name=name, Status="ACTIVE", Measure="CHECK", Type="POSITIVE")

    def logs(self):
        return [{k: decode(v) for k, v in p["properties"].items()} for p in self.ws.pages_of(LOGS)]

    def send(self, *lines, now=NOW):
        return workouts.receive(self.ws, "\n".join(lines), now)

    def test_logged_when_it_ends_and_only_once(self):
        self.assertIn("Nothing new", self.send(line("15:04"), now=dt.datetime(2026, 12, 27, 14, 10, tzinfo=dt.timezone.utc)))
        self.assertEqual(self.logs(), [])
        self.assertEqual(self.send(line("15:04"), line("16:20")), "Logged: Hike, Sun 27 Dec 15:04, 76 min.")
        (log,) = self.logs()
        self.assertEqual((log["Name"], log["Minutes"], log["Value"]), ("Hike", 76, 1))
        self.assertTrue(log["Date"]["start"].startswith("2026-12-27T15:04"))
        self.assertIn("Nothing new", self.send(line("15:04"), line("16:20")))
        self.assertEqual(len(self.logs()), 1)
        self.assertEqual(self.ws.pages_of(CHECKIN), [])                 # the watch doesn't say the day is logged

    def test_one_line_at_a_time(self):
        self.send(line("15:04"), now=dt.datetime(2026, 12, 27, 14, 5, tzinfo=dt.timezone.utc))
        self.send(line("16:20"), now=dt.datetime(2026, 12, 27, 15, 21, tzinfo=dt.timezone.utc))
        self.assertEqual([x["Minutes"] for x in self.logs()], [76])

    def test_a_log_by_hand_gets_the_minutes(self):
        habits.log_habit(self.ws, "Hike", date="2026-12-27", notes="to the castle")
        self.send(line("15:04"), line("16:20"))
        (log,) = self.logs()
        self.assertEqual((log["Minutes"], log["Notes"]), (76, "to the castle"))
        self.send(line("15:04"), line("16:20"), line("18:00"), line("18:30"))       # a second one that day
        self.assertEqual([x["Minutes"] for x in self.logs()], [76, 30])

    def test_pairs(self):
        h = 3600
        self.assertEqual(workouts.sessions([0, h, 24 * h, 24 * h + 60, 48 * h], 100 * h), [(0, h), (48 * h, None)])
        self.assertEqual(workouts.sessions([0, 24 * h, 25 * h], 30 * h), [(0, None), (24 * h, 25 * h)])      # an end was lost
        self.assertEqual(workouts.sessions([0], h), [])                                                       # still going on

    def test_two_habits_and_a_wrong_name(self):
        self.send(line("10:00", "Excercise"), line("15:04"), line("10:20", "Excercise"), line("16:04"))
        self.assertEqual(sorted((x["Name"], x["Minutes"]) for x in self.logs()), [("Excercise", 20), ("Hike", 60)])
        with self.assertRaises(QueryError):
            self.send(line("10:00", "Submarine race"), line("11:00", "Submarine race"))
        for bad in ("", "Hike", "Hike yesterday", "2026-12-27T15:04:00+01:00"):
            with self.assertRaises(QueryError, msg=bad):
                self.send(bad)

    def test_a_bad_line_does_not_stop_the_rest(self):
        self.assertIn("Hike", self.send("2026-12-27T10:00:00+01:00", "Hike today", line("15:04"), line("16:04")))
        self.assertEqual(len(self.logs()), 1)

    @staticmethod
    def health(first="10:00", minutes=600, distance="0,07 km", heart="104 count/min", calories="4.1 kcal", day=27):
        """One sample of each kind every minute, as the Shortcut's Text writes them."""
        start = dt.datetime.fromisoformat(f"2026-12-{day}T{first}:00+01:00")
        times = "\n".join((start + dt.timedelta(minutes=m)).isoformat() for m in range(minutes))
        block = lambda key, value: f"#{key} date\n{times}\n#{key} value\n" + "\n".join([value] * minutes)  # noqa: E731
        return "\n".join([block("distance", distance), block("heart", heart), block("calories", calories)])

    def test_the_details_come_from_the_workout_s_own_minutes(self):
        self.assertIn("Nothing to fill", self.send(self.health()))
        self.send(line("15:04"), line("16:20"))
        self.assertEqual(self.send(self.health()), "Saved: Hike, Sun 27 Dec 15:04: 5.32 km, 104 bpm, 312 kcal.")
        (log,) = self.logs()
        self.assertEqual([log[n] for n in NUMBERS], [76, 5.32, 104, 312])
        self.assertIn("Nothing to fill", self.send(self.health(heart="90")))                 # filled only once

    def test_a_workout_not_synced_yet_waits(self):
        self.send(line("15:04"), line("16:20"))
        late = self.health(first="15:40", minutes=60)
        self.assertIn("Nothing saved yet", self.send(self.health(minutes=330)))              # until 15:30
        self.assertIn("Nothing saved yet", self.send(self.health(first="15:40", minutes=60)))  # its beginning is missing
        said = self.send(self.health(first="15:40", minutes=60))                             # and it says what came
        self.assertIn("Hike 27/12 15:04-16:20. Received: distance 60 samples from 27/12 15:40 to 27/12 16:39, "
                      "40 in the workout; heart 60", said)
        self.assertIn("calories 0 samples.", self.send(late[:late.index("#calories date")]))
        self.assertIn("Saved", self.send(self.health(distance="70 m")))
        self.assertEqual(self.logs()[0]["Distance"], 5.32)                                   # metres are understood

    def test_the_newest_samples_alone_must_cover_it(self):
        """With a Limit, one measure can go back less than the others: no half distance is saved."""
        self.send(line("15:04"), line("16:20"))
        whole, late = self.health(), self.health(first="15:30", minutes=120)
        mixed = late[:late.index("#heart date")] + whole[whole.index("#heart date"):]
        self.assertIn("raise the Limit", self.send(mixed))
        self.assertIsNone(self.logs()[0]["Heart rate"])
        few = self.health(first="15:30", minutes=120, distance="0.0005 km")                  # indoors: no real distance
        self.assertIn("104 bpm", self.send(few[:few.index("#heart date")] + whole[whole.index("#heart date"):]))

    def test_a_walk_typed_by_hand_gets_them_too_and_typed_numbers_stay(self):
        for hour, km in (("11", None), ("13", 6)):
            self.ws.api.create_page(LOGS, {"Name": {"title": [{"text": {"content": "Hike"}}]}, "Minutes": {"number": 30},
                                           "Distance": {"number": km}, "Date": {"date": {"start": f"2026-12-27T{hour}:00:00+01:00"}}})
        self.send(self.health())
        self.assertEqual([[x[n] for n in NUMBERS] for x in self.logs()], [[30, 2.1, 104, 123], [30, 6, None, None]])

    def test_only_the_health_habits_have_details(self):
        db = next(d for d in self.ws.registry().databases if d.data_source_id == LOGS)
        category = tp.prop("Category", "relation")
        category.relation_to = tp.GOALS                               # any database will do: only the title counts
        with mock.patch.object(db, "properties", [*db.properties, category]), \
                mock.patch.dict(tp.TYPES, {LOGS: {**tp.TYPES[LOGS], "Category": "relation"}}):
            for kind, hour in (("Health", "10"), ("Learning", "12")):
                made = self.ws.seed(tp.GOALS, Name=kind)
                self.ws.api.create_page(LOGS, {
                    "Name": {"title": [{"text": {"content": kind}}]}, "Minutes": {"number": 30},
                    "Date": {"date": {"start": f"2026-12-27T{hour}:00:00+01:00"}},
                    "Category": {"relation": [{"id": made if isinstance(made, str) else made["id"]}]}})
            self.assertEqual(self.send(self.health()), "Saved: Health, Sun 27 Dec 10:00: 2.1 km, 104 bpm, 123 kcal.")

    def test_wrong_health_data_is_refused(self):
        self.send(line("15:04"), line("16:20"))
        for bad in ("#distance date\n#distance value", "#heart date\n2026-12-27T15:10:00+01:00\n#heart value",
                    "#heart date\n27/12/26\n#heart value\n104"):
            with self.assertRaises(QueryError, msg=bad):
                self.send(bad)

    def test_the_address(self):
        client = TestClient(build_http_app("127.0.0.1", "/mcp", "m" * 40, health_token="h" * 40),
                            base_url="http://127.0.0.1:8765")
        with mock.patch.object(server, "_workspace", lambda: self.ws):
            post = lambda token, body: client.post(workouts.PATH, content=body, headers={"authorization": f"Bearer {token}"})  # noqa: E731
            self.assertEqual(post("m" * 40, line("15:04")).status_code, 401)
            self.assertEqual(post("h" * 40, "Hike").status_code, 422)
            ok = post("h" * 40, "Hike 2025-12-27T15:04:00+01:00\nHike 2025-12-27T16:04:00+01:00")
        self.assertEqual((ok.status_code, ok.text), (200, "Logged: Hike, Sat 27 Dec 15:04, 60 min."))


if __name__ == "__main__":
    unittest.main()
