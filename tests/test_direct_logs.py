"""Offline tests for direct logs (proposals.record): habit logs and check-ins skip approval.

    uv run python -m unittest discover -s tests -v
"""
from __future__ import annotations

import datetime as dt
import os
import unittest
from unittest import mock

from personal_agent import habits, proposals
from personal_agent.query import QueryError
from personal_agent.values import decode

import test_proposals as tp
from test_proposals import CHECKIN, HABITS, LOGS, QUEUE, FakeWS

TODAY = "2026-10-28"


def statuses(ws):
    return [decode(p["properties"]["Status"]) for p in ws.pages_of(QUEUE)]


class DirectLogTests(unittest.TestCase):
    def setUp(self):
        self.ws = FakeWS()
        self.ws.seed(HABITS, Name="Learn Mandarin", Status="ACTIVE", Target=1, Measure="CHECK",
                     **{"Target per": "DAY", "Type": "POSITIVE"})

    def test_user_reported_habit_is_written_at_once(self):
        out = habits.log_habit(self.ws, "Learn Mandarin", date=TODAY)
        self.assertIn("Written directly", out)
        self.assertEqual(len(self.ws.pages_of(LOGS)), 1)
        self.assertEqual(statuses(self.ws), ["APPLIED"])

    def test_inferred_habit_waits_for_approval(self):
        out = habits.log_habit(self.ws, "Learn Mandarin", date=TODAY, source="assistant")
        self.assertIn("Proposed for approval", out)
        self.assertEqual(self.ws.pages_of(LOGS), [])
        self.assertEqual(statuses(self.ws), ["PENDING"])

    def test_worker_mode_only_proposes(self):
        with mock.patch.dict(os.environ, {"AGENT_MODE": "worker"}):
            out = habits.log_habit(self.ws, "Learn Mandarin", date=TODAY)
        self.assertIn("worker mode", out)
        self.assertEqual(self.ws.pages_of(LOGS), [])

    def test_switch_off_with_env(self):
        with mock.patch.dict(os.environ, {"AGENT_DIRECT_LOGS": "0"}):
            habits.log_checkin(self.ws, date=TODAY, morning_energy=40)
        self.assertEqual(self.ws.pages_of(CHECKIN), [])
        self.assertEqual(statuses(self.ws), ["PENDING"])

    def test_checkin_created_then_updated_directly(self):
        habits.log_checkin(self.ws, date=TODAY, sleep_hours=6, morning_energy=40)
        out = habits.log_checkin(self.ws, date=TODAY, evening_energy=30)
        rows = self.ws.pages_of(CHECKIN)
        self.assertEqual(len(rows), 1)
        self.assertEqual(decode(rows[0]["properties"]["Evening Energy"]), 30)
        self.assertEqual(decode(rows[0]["properties"]["Morning Energy"]), 40)
        self.assertIn("revert", out)
        self.assertEqual(statuses(self.ws), ["APPLIED", "APPLIED"])

    def day(self, date=TODAY):
        rows = [p["properties"] for p in self.ws.pages_of(CHECKIN) if decode(p["properties"]["Date"])["start"] == date]
        self.assertLessEqual(len(rows), 1)
        return {k: decode(v) for k, v in rows[0].items()} if rows else None

    def test_logging_a_habit_marks_the_day(self):
        yesterday = (dt.date.fromisoformat(TODAY) - dt.timedelta(days=1)).isoformat()
        habits.log_habit(self.ws, "Learn Mandarin", date=yesterday)
        self.assertTrue(self.day(yesterday)["Log Complete"])
        self.assertIsNone(self.day())
        habits.log_habit(self.ws, "Learn Mandarin", date=TODAY, source="assistant")          # only proposed
        habits.log_habit(self.ws, "Learn Mandarin", date=TODAY, dry_run=True)
        self.assertIsNone(self.day())
        habits.log_habit(self.ws, "Learn Mandarin", date=f"{TODAY} 00:30")
        self.assertTrue(self.day()["Log Complete"])

    def test_a_check_in_does_not_mark_it(self):
        habits.log_checkin(self.ws, date=TODAY, morning_energy=40)
        self.assertFalse(self.day()["Log Complete"])
        habits.set_logged(self.ws, TODAY)
        self.assertEqual((self.day()["Log Complete"], self.day()["Morning Energy"]), (True, 40))
        habits.set_logged(self.ws, TODAY, logged=False)
        self.assertEqual((self.day()["Log Complete"], self.day()["Morning Energy"]), (False, 40))

    def test_many_days_carry_on_where_they_stopped(self):
        first = habits.set_logged(self.ws, "2026-01-01..2026-01-04, 2026-01-10", seconds=-1)
        self.assertIn("1 day. 4 still to do", first)
        self.assertEqual(habits.set_logged(self.ws, "2026-01-01..2026-01-04, 2026-01-10"), "Marked as logged: 4 days.")
        self.assertEqual(habits.set_logged(self.ws, "2026-01-01..2026-01-04"), "Already marked as logged.")
        self.assertEqual(len(self.ws.pages_of(CHECKIN)), 5)
        self.assertEqual(habits.set_logged(self.ws, "2026-01-20", logged=False), "Already marked as not logged.")
        for bad in ("", "2026-01-04..2026-01-01", "2199-01-01", "soon"):
            with self.assertRaises(QueryError):
                habits.set_logged(self.ws, bad)

    def test_checkin_city_set_and_taken_off(self):
        cities = "c2" * 16
        db = next(d for d in self.ws.registry().databases if d.data_source_id == CHECKIN)
        relation = tp.prop("City", "relation", relation_to=cities)
        cities_db = tp.database("Cities", ["Collections"], cities, [tp.prop("Name", "title")])
        with mock.patch.object(db, "properties", [*db.properties, relation, tp.prop("Still There", "checkbox"),
                                                    tp.prop("City Until", "date")]), \
                mock.patch.dict(tp.TYPES, {cities: {"Name": "title"}, CHECKIN: {**tp.TYPES[CHECKIN], "City": "relation",
                                                                              "Still There": "checkbox", "City Until": "date"}}), \
                mock.patch.object(tp.REGISTRY, "databases", [*tp.REGISTRY.databases, cities_db]):
            milan = self.ws.seed(cities, Name="Milan")
            habits.log_checkin(self.ws, date=TODAY, city="milan")
            row = self.ws.pages_of(CHECKIN)[0]
            self.assertEqual([r["id"] for r in row["properties"]["City"]["relation"]], [milan])
            self.assertFalse(decode(row["properties"]["Log Complete"]))     # a city alone is not a check-in
            still = lambda n=0: decode(self.ws.pages_of(CHECKIN)[n]["properties"]["Still There"])      # noqa: E731
            self.assertFalse(still())                                       # a past day: that day only
            habits.log_checkin(self.ws, date=TODAY, city="Milan", still_there=True)
            self.assertTrue(still())
            habits.log_checkin(self.ws, date=TODAY, city="Milan", city_until="2026-10-30")
            row = self.ws.pages_of(CHECKIN)[0]["properties"]
            self.assertEqual((still(), decode(row["City Until"])["start"]), (False, "2026-10-30"))
            habits.log_checkin(self.ws, date="today", city="Milan")
            self.assertTrue(still(1))                                       # today: until the next change
            with self.assertRaises(Exception):
                habits.log_checkin(self.ws, date=TODAY, city="Milan", city_until="2026-10-01")
            habits.log_checkin(self.ws, date=TODAY, city="")
            self.assertEqual(self.ws.pages_of(CHECKIN)[0]["properties"]["City"]["relation"], [])

    def test_dry_run_says_direct_and_writes_nothing(self):
        out = habits.log_habit(self.ws, "Learn Mandarin", date=TODAY, dry_run=True)
        self.assertIn("written directly", out)
        self.assertEqual(self.ws.pages_of(QUEUE), [])

    def test_other_databases_never_go_direct(self):
        out = proposals.record(self.ws, [{"operation": "CREATE", "database": "Habits",
                                          "properties": {"Name": "Run", "Status": "ACTIVE"}}], "test")
        self.assertIn("always needs approval", out)
        self.assertEqual(statuses(self.ws), ["PENDING"])


if __name__ == "__main__":
    unittest.main()


class UnlogTests(unittest.TestCase):
    """unlog_habit: the user un-ticks a day in the app; the log goes to Notion's trash."""

    def test_every_action_of_the_app_is_offered(self):
        """A tool without its decorator still passes its own tests, but the app can't call it."""
        import asyncio
        from personal_agent import server
        offered = {t.name for t in asyncio.run(server.mcp.list_tools())}
        self.assertLessEqual({"snapshot", "data", "queue", "log_habit", "unlog_habit", "set_logged", "set_app_category", "log_checkin", "save",
                              "save_book", "remove_place", "remove_opportunity", "remove_paper", "remove_item", "tick_todo", "write_page", "approve", "apply", "reject", "sync_letterboxd"}, offered)

    def setUp(self):
        self.ws = FakeWS()
        self.ws.seed(HABITS, Name="Learn Mandarin", Status="ACTIVE", Target=1, Measure="CHECK",
                     **{"Target per": "DAY", "Type": "POSITIVE"})
        self.ws.seed(HABITS, Name="Drink", Status="ACTIVE", Target=2, Measure="CHECK",
                     **{"Target per": "WEEK", "Type": "NEGATIVE"})

    def live_logs(self):
        return [p for p in self.ws.pages_of(LOGS) if not p.get("in_trash")]

    def test_moves_that_days_log_to_the_trash(self):
        habits.log_habit(self.ws, "Learn Mandarin", date=TODAY)
        habits.log_habit(self.ws, "Learn Mandarin", date="2026-10-27")
        out = habits.unlog_habit(self.ws, "Learn Mandarin", date=TODAY)
        self.assertIn("Moved to Notion's trash", out)
        left = self.live_logs()
        self.assertEqual(len(left), 1)
        self.assertEqual(decode(left[0]["properties"]["Date"])["start"][:10], "2026-10-27")

    def test_a_late_evening_log_belongs_to_its_local_day(self):
        habits.log_habit(self.ws, "Learn Mandarin", date="2026-10-28 23:30")      # 22:30 UTC
        habits.unlog_habit(self.ws, "Learn Mandarin", date=TODAY)
        self.assertEqual(self.live_logs(), [])

    def test_limit_logged_twice_loses_only_the_latest(self):
        habits.log_habit(self.ws, "Drink", date="2026-10-28 18:00")
        habits.log_habit(self.ws, "Drink", date="2026-10-28 22:00")
        out = habits.unlog_habit(self.ws, "Drink", date=TODAY)
        self.assertIn("1 more Drink log remains that day", out)
        (left,) = self.live_logs()
        self.assertTrue(decode(left["properties"]["Date"])["start"].startswith("2026-10-28T18:00"))

    def test_nothing_that_day(self):
        with self.assertRaises(Exception) as err:
            habits.unlog_habit(self.ws, "Learn Mandarin", date=TODAY)
        self.assertIn("no Learn Mandarin log", str(err.exception))

    def test_only_the_user_removes_logs(self):
        habits.log_habit(self.ws, "Learn Mandarin", date=TODAY)
        with self.assertRaises(Exception):
            habits.unlog_habit(self.ws, "Learn Mandarin", date=TODAY, source="assistant")
        self.assertEqual(len(self.live_logs()), 1)
