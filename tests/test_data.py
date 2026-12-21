"""The `data` tool: find/get reads as JSON for apps."""
from __future__ import annotations

import json
import unittest

from personal_agent import tools
from personal_agent.query import QueryError

from test_proposals import FakeWS, GOALS, HABITS, PEOPLE, ORGS


class DataTests(unittest.TestCase):
    def setUp(self):
        self.ws = FakeWS()
        self.org = self.ws.seed(ORGS, Name="Bosch", Category="COMPANY")
        self.ws.seed(PEOPLE, Name="Ada Lovelace", Relationship="Mentor", Organization=[{"id": self.org}])
        self.ws.seed(GOALS, Name="HSK in April", Status="ACTIVE", **{"Target Date": {"start": "2027-04-01"}})
        self.ws.seed(HABITS, Name="Read papers", Status="ACTIVE", Target=2)

    def test_rows_are_json_with_names_for_links(self):
        out = json.loads(tools.data(self.ws, database="People"))
        self.assertEqual(out["database"], "People")
        self.assertFalse(out["more"])
        row = out["rows"][0]
        self.assertEqual(row["title"], "Ada Lovelace")
        self.assertEqual(row["id"], "PER-1")
        self.assertEqual(row["properties"]["Relationship"], "Mentor")
        self.assertEqual(row["properties"]["Organization"], ["Bosch"])

    def test_dates_and_numbers_keep_their_shape(self):
        goal = json.loads(tools.data(self.ws, database="Goals"))["rows"][0]
        self.assertEqual(goal["properties"]["Target Date"], {"start": "2027-04-01", "end": None})
        habit = json.loads(tools.data(self.ws, database="Habits"))["rows"][0]
        self.assertEqual(habit["properties"]["Target"], 2)

    def test_rows_carry_their_icon(self):
        pid = self.ws.seed(HABITS, Name="Eat out", Status="ACTIVE")
        self.ws.api.pages[pid]["icon"] = {"type": "icon", "icon": {"name": "pizza", "color": "red"}}
        other = self.ws.seed(HABITS, Name="Run", Status="ACTIVE")
        self.ws.api.pages[other]["icon"] = {"type": "emoji", "emoji": "🏃"}
        rows = {r["title"]: r["icon"] for r in json.loads(tools.data(self.ws, database="Habits"))["rows"]}
        self.assertEqual(rows["Eat out"], {"notion": "pizza", "color": "red"})
        self.assertEqual(rows["Run"], {"emoji": "🏃"})
        self.assertIsNone(rows["Read papers"])

    def test_limit_and_more(self):
        for i in range(3):
            self.ws.seed(HABITS, Name=f"Habit {i}", Status="ACTIVE")
        out = json.loads(tools.data(self.ws, database="Habits", limit=2))
        self.assertEqual(len(out["rows"]), 2)
        self.assertTrue(out["more"])

    def test_one_item_by_id(self):
        out = json.loads(tools.data(self.ws, item="PER-1"))
        self.assertEqual(out["database"], "People")
        self.assertEqual(out["title"], "Ada Lovelace")
        self.assertIn("content", out)

    def test_needs_exactly_one_target(self):
        with self.assertRaises(QueryError):
            tools.data(self.ws)
        with self.assertRaises(QueryError):
            tools.data(self.ws, database="People", item="PER-1")


if __name__ == "__main__":
    unittest.main()
