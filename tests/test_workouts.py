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

    def test_the_details_of_the_last_workout(self):
        self.assertEqual(self.send("details?"), "none")
        self.send(line("15:04"), line("16:20"))
        asked = self.send("details?\n")
        self.assertEqual(asked, "2026-12-27T15:04:00+01:00\n2026-12-27T16:20:00+01:00")
        self.assertEqual(self.send(f"details\n{asked}\ndistance 5,234\nheart 104.4 count/min\ncalories 310,2 kcal"),
                         "Saved: Distance 5.23, Heart rate 104, Calories 310.")
        (log,) = self.logs()
        self.assertEqual([log[n] for n in NUMBERS], [76, 5.23, 104, 310])
        self.assertEqual(self.send("details?"), "none")                                   # asked only once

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
            self.assertEqual(self.send("details?"), "2026-12-27T10:00:00+01:00\n2026-12-27T10:30:00+01:00")

    def test_details_never_replace_what_was_typed(self):
        self.send(line("15:04"), line("16:20"))
        page = self.ws.pages_of(LOGS)[0]
        self.ws.api.update_page(page["id"], {"Distance": {"number": 6}})
        self.send("details", "2026-12-27T15:04:00+01:00", "distance 5.2", "heart 104", "calories")
        self.assertEqual([self.logs()[0][n] for n in NUMBERS], [76, 6, 104, None])
        for bad in (["details"], ["details", "2026-12-27T09:00:00+01:00", "heart 104"],
                    ["details", "2026-12-27T15:04:00+01:00", "distance 0", "heart", "calories "]):
            with self.assertRaises(QueryError, msg=str(bad)):
                self.send(*bad)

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
