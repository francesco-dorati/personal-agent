"""The live copy of the rows, saving in one step, and a click that arrives twice. Notion's search
lags behind its writes: here a page just created is not found by any query (FakeAPI.lag)."""
from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import httpx

import test_proposals as tp
from personal_agent import habits, once, proposals, tools
from personal_agent.notion_api import NotionAPI, NotionError, Throttle
from personal_agent.query import QueryError
from personal_agent.rows import Rows
from personal_agent.values import decode
from test_proposals import CHECKIN, GOALS, HABITS, LOGS, PREFS, QUEUE, FakeWS


class LagTests(unittest.TestCase):
    def setUp(self):
        self.ws = FakeWS()
        self.run_id = self.ws.seed(HABITS, Name="Run", Status="ACTIVE")
        self.goal = self.ws.seed(GOALS, Name="HSK", Status="ACTIVE")
        self.ws.api.lag = True                      # from here on, the search doesn't see what is written

    def status(self, ds, name="Status"):
        return [decode(p["properties"][name]) for p in self.ws.api.pages.values() if p["parent"]["data_source_id"] == ds]

    def test_a_habit_and_a_checkin_are_written_the_first_time(self):
        self.assertIn("applied · created Habits Log: Run", habits.log_habit(self.ws, "Run"))
        habits.log_checkin(self.ws, sleep_hours=8)
        habits.log_checkin(self.ws, evening_energy=60)      # the same row, though the search can't see it
        self.assertEqual(self.status(CHECKIN, "Sleep hours"), [8])
        self.assertEqual(self.status(QUEUE), ["APPLIED"] * 3)      # the history

    def test_propose_approve_apply(self):
        text = proposals.propose(self.ws, [{"operation": "UPDATE", "database": "Goals", "item": self.goal,
                                            "properties": {"Status": "ACHIEVED"}}], "done")
        ids = tp.numbers(text)
        self.assertIn("approved", proposals.approve(self.ws, ids=ids, approved_by="yes, do it", confirmed=True))
        self.assertIn("Applied 1 of 1", proposals.apply(self.ws, ids=ids))
        self.assertEqual(self.status(GOALS), ["ACHIEVED"])

    def test_unlog_what_was_just_logged(self):
        habits.log_habit(self.ws, "Run")
        self.assertIn("Moved to Notion's trash", habits.unlog_habit(self.ws, "Run"))
        with self.assertRaises(QueryError):
            habits.unlog_habit(self.ws, "Run")

    def test_the_app_sees_its_change_at_once(self):
        first = json.loads(tools.snapshot(self.ws, ["Goals", "Habits Log", "Nope"]))
        known = {n: d["hash"] for n, d in first.items() if "hash" in d}
        self.assertEqual((first["Nope"], len(first["Goals"]["rows"])), ({"missing": True}, 1))
        habits.log_habit(self.ws, "Run")
        then = json.loads(tools.snapshot(self.ws, ["Goals", "Habits Log"], known, max_age=600))
        self.assertTrue(then["Goals"]["same"])
        self.assertEqual(then["Habits Log"]["rows"][0]["properties"]["Habit"], ["Run"])


class SaveTests(unittest.TestCase):
    def setUp(self):
        self.ws = FakeWS()
        self.pref = self.ws.seed(PREFS, Name="Big cities", Status="active")

    def test_a_batch_that_refers_to_itself(self):
        out = proposals.save(self.ws, [
            {"operation": "CREATE", "database": "Organizations", "properties": {"Name": "Example Lab"}},
            {"operation": "CREATE", "database": "People", "properties": {"Name": "Sam Lee", "Organization": ["$1"]}}], "Saved")
        self.assertIn("Saved 2.", out)
        (person,), (org,) = self.ws.pages_of(tp.PEOPLE), self.ws.pages_of(tp.ORGS)
        self.assertEqual(decode(person["properties"]["Organization"]), [org["id"]])
        self.assertEqual(len(self.ws.pages_of(QUEUE)), 2)

    def test_what_still_needs_a_yes(self):
        with self.assertRaises(QueryError):
            proposals.save(self.ws, [{"operation": "UPDATE", "database": "Preferences", "item": self.pref,
                                      "properties": {"Name": "Small towns"}}], "Saved")
        self.assertEqual(self.ws.pages_of(QUEUE), [])

    def test_half_saved_says_so(self):
        real, calls = self.ws.api.create_page, []

        def create(ds, *a, **k):
            calls.append(ds)
            if ds == tp.PEOPLE:
                raise NotionError(500, "x", "down", "/pages")
            return real(ds, *a, **k)
        with mock.patch.object(self.ws.api, "create_page", create), self.assertRaises(QueryError) as err:
            proposals.save(self.ws, [
                {"operation": "CREATE", "database": "Organizations", "properties": {"Name": "Example Lab"}},
                {"operation": "CREATE", "database": "People", "properties": {"Name": "Sam", "Organization": ["$1"]}}], "Saved")
        self.assertIn("Only part of it was saved (applied · created Organizations: Example Lab", str(err.exception))
        self.assertEqual(len(self.ws.pages_of(QUEUE)), 1)


class OnceTests(unittest.TestCase):
    def test_twice_is_once_and_a_failure_can_be_retried(self):
        runs = []

        def slow():
            runs.append(1)
            time.sleep(0.1)
            return "written"
        answers = []
        threads = [threading.Thread(target=lambda: answers.append(once.once("a", slow))) for _ in range(3)]
        [t.start() for t in threads], [t.join() for t in threads]
        self.assertEqual((answers, len(runs)), (["written"] * 3, 1))
        with self.assertRaises(ValueError):
            once.once("b", lambda: int("x"))
        self.assertEqual(once.once("b", lambda: "now"), "now")


class RowsTests(unittest.TestCase):
    def test_only_what_changed_is_asked_for(self):
        ws = FakeWS()
        for n in range(130):
            ws.api.create_page(LOGS, {"Name": {"title": [{"text": {"content": f"log {n}"}}]}})
        rows, asked = Rows(ws.api), []
        real = ws.api.query
        ws.api.query = lambda ds, **k: asked.append(k.get("filter")) or real(ds, **k)
        self.assertEqual(len(rows.all(LOGS)), 130)
        rows.all(LOGS)
        self.assertEqual(len(asked), 1)
        rows.all(LOGS, max_age=0)
        self.assertEqual(asked[1]["timestamp"], "last_edited_time")

    def test_an_older_answer_does_not_undo_our_write(self):
        ws = FakeWS()
        pid = ws.seed(GOALS, Name="A", Status="ACTIVE")
        rows = Rows(ws.api)
        stale = json.loads(json.dumps(ws.api.pages[pid]))
        rows.all(GOALS)
        ws.api.update_page(pid, {"Status": {"select": {"name": "ACHIEVED"}}})
        ws.api.query = lambda ds, **k: [stale]
        self.assertEqual(decode(rows.all(GOALS, max_age=0)[0]["properties"]["Status"]), "ACHIEVED")

    def test_a_restart_starts_from_the_saved_copy(self):
        ws = FakeWS()
        for n in range(130):
            ws.api.create_page(LOGS, {"Name": {"title": [{"text": {"content": f"log {n}"}}]}})
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "rows.json"
            first = Rows(ws.api, file)
            first.all(LOGS)
            first.save()
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)
            asked, real = [], ws.api.query
            ws.api.query = lambda ds, **k: asked.append(k.get("filter")) or real(ds, **k)
            second = Rows(ws.api, file)
            self.assertEqual((len(second.all(LOGS, max_age=900)), asked), (130, []))
            second.all(LOGS, max_age=0)
            self.assertEqual(asked[0]["timestamp"], "last_edited_time")        # only what changed since
            file.write_text("{broken")
            self.assertEqual(len(Rows(ws.api, file).all(LOGS)), 130)

    def test_the_background_look_keeps_what_is_used_recent(self):
        ws = FakeWS()
        ws.seed(GOALS, Name="A", Status="ACTIVE")
        rows = Rows(ws.api)
        rows.all(GOALS)
        rows.all(PREFS, low=True)                                               # nobody asked for this one
        for copy in rows._copies.values():
            copy.looked -= 1000
        ws.seed(GOALS, Name="B", Status="ACTIVE")
        rows.look_around()
        self.assertEqual(len(rows.all(GOALS, max_age=900)), 2)
        self.assertGreater(time.time() - rows._copies[PREFS].looked, 900)

    def test_a_user_never_waits_for_the_background_look(self):
        ws = FakeWS()
        ws.seed(GOALS, Name="A", Status="ACTIVE")
        rows, real, stuck, go = Rows(ws.api), ws.api.query, threading.Event(), threading.Event()

        def slow(ds, **k):
            if threading.current_thread().name == "low":
                stuck.set()
                go.wait(5)
            return real(ds, **k)
        ws.api.query = slow
        worker = threading.Thread(target=lambda: rows.all(GOALS, low=True), name="low")
        worker.start()
        stuck.wait(5)
        began = time.monotonic()
        self.assertEqual(len(rows.all(GOALS)), 1)
        self.assertLess(time.monotonic() - began, 1)
        go.set()
        worker.join()


class ClientTests(unittest.TestCase):
    def client(self, handler):
        api = NotionAPI("t")
        api._client = httpx.Client(base_url="https://x", transport=httpx.MockTransport(handler))
        return api

    def test_a_dropped_connection_is_tried_again_unless_it_could_write_twice(self):
        calls = []

        def handler(request):
            calls.append(request.method)
            if len(calls) == 1:
                raise httpx.RemoteProtocolError("dropped")
            return httpx.Response(200, json={"id": "p"})
        with mock.patch("time.sleep"):
            self.assertEqual(self.client(handler).page("p"), {"id": "p"})
            calls.clear()
            with self.assertRaises(NotionError):
                self.client(handler).create_page("ds", {})
        self.assertEqual(calls, ["POST"])

    def test_background_work_gives_way(self):
        gate = Throttle(per_second=20, burst=4)
        started, order = time.monotonic(), []
        low = threading.Thread(target=lambda: [gate.take(low=True) or order.append("low") for _ in range(6)])
        low.start()
        for _ in range(8):
            gate.take()
            order.append("user")
        self.assertLess(time.monotonic() - started, 0.8)
        low.join()
        self.assertLess(order[:9].count("low"), 5)


if __name__ == "__main__":
    unittest.main()
