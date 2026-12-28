"""Screen time from the iPhone: reading the Shortcut's text, categories, and what reaches the check-in."""
from __future__ import annotations

import datetime as dt
import tempfile
import types
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from starlette.testclient import TestClient

from personal_agent import habits, proposals, screen, server
from personal_agent.query import QueryError
from personal_agent.server import build_http_app
from personal_agent.values import decode

import test_proposals as tp
from test_proposals import CHECKIN, QUEUE, FakeWS

NOW = dt.datetime(2026, 12, 28, 8, tzinfo=dt.timezone.utc)
DAY = "#day 2026-12-27\n48.2 | Instagram\n14,88 | Messages\n30 | Strava\n2.63 |\n0.3 | Clock\n5 | EyeReliefUI\n3 | \u200eWhatsApp\n4 | InCallService\n"


class Base(unittest.TestCase):
    COLUMNS = {"Screen time": "number", "Screen time apps": "rich_text"}

    def setUp(self):
        self.ws = FakeWS()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ws.settings = types.SimpleNamespace(**{**vars(self.ws.settings), "state_dir": Path(folder.name),
                                                    "timezone": "Europe/Berlin"})
        self.db = next(d for d in self.ws.registry().databases if d.data_source_id == CHECKIN)
        self.asked = []

        def store(path, **params):
            self.asked.append(params.get("term") or params.get("bundleId"))
            return {"Strava": [{"trackName": "Strive", "primaryGenreId": 6014},
                               {"trackName": "Strava: Run, Bike, Walk", "primaryGenreId": 6013}],
                    "com.old.game": [{"trackName": "Old Game - Classic", "primaryGenreId": 6014}]}.get(self.asked[-1], [])
        for patch in (mock.patch.object(self.db, "properties", [*self.db.properties, *(tp.prop(n, k) for n, k in self.COLUMNS.items())]),
                      mock.patch.dict(tp.TYPES, {CHECKIN: {**tp.TYPES[CHECKIN], **self.COLUMNS}}),
                      mock.patch.object(screen, "_store", store), mock.patch.object(screen, "PAUSE", 0)):
            patch.start()
            self.addCleanup(patch.stop)

    def send(self, text, now=NOW):
        return screen.receive(self.ws, text, now, later=screen.sync)

    def row(self, day="2026-12-27"):
        found = [p["properties"] for p in self.ws.pages_of(CHECKIN) if (decode(p["properties"]["Date"]) or {}).get("start") == day]
        self.assertEqual(len(found), 1, day)
        return {k: decode(v) for k, v in found[0].items()}


class Days(Base):
    def test_a_day_fills_its_check_in(self):
        out = self.send("#screen time\n" + DAY)
        row = self.row()
        self.assertEqual(row["Screen time"], 100)                    # without the website and the system's overlay
        self.assertEqual(row["Screen time apps"].split("\n"), [
            "48m Instagram (Social)", "30m Strava (Everyday)", "15m Messages (Messages)", "4m Phone (Messages)",
            "3m WhatsApp (Messages)"])
        self.assertFalse(row["Log Complete"])
        self.assertEqual(out, "Sun 27 Dec: 1h40 of screen time, most in Instagram")

    def test_only_new_apps_are_looked_up_once(self):
        self.send(DAY)
        self.send(DAY.replace("12-27", "12-26"))
        self.assertEqual(self.asked, ["Strava"])

    def test_sending_it_again_changes_nothing(self):
        self.send(DAY)
        before = len(self.ws.pages_of(QUEUE))
        self.send(DAY)
        self.assertEqual(len(self.ws.pages_of(QUEUE)), before)

    def test_how_many_days_to_send(self):
        self.assertEqual(self.send("days?"), "28")
        self.send(DAY)
        self.assertEqual(self.send("days?"), "0")
        self.assertEqual(self.send("days?\n", NOW + dt.timedelta(days=3)), "3")
        self.assertEqual(self.send("days?", NOW + dt.timedelta(days=90)), "28")
        for nothing in ("", "#screen time\n", "#screen time"):
            self.assertIn("up to date", self.send(nothing))

    def test_several_days_join_the_rows_that_are_there(self):
        habits.log_checkin(self.ws, date="2026-12-26", morning_energy=60)
        out = self.send(DAY + "#day 2026-12-26\n90 | YouTube\n#day 2026-12-25\n#day 2026-12-29\n5 | YouTube\n")
        self.assertIn("2 days received", out)
        self.assertEqual((self.row("2026-12-26")["Screen time"], self.row("2026-12-26")["Morning Energy"]), (90, 60))
        self.assertEqual(len(self.ws.pages_of(CHECKIN)), 2)           # the empty day and the one to come make no row

    def test_what_the_user_typed_wins(self):
        self.ws.seed(CHECKIN, Name="2026-12-27", Date={"start": "2026-12-27"}, **{"Screen time": 20})
        self.send(DAY)
        self.assertEqual((self.row()["Screen time"], self.row()["Screen time apps"]), (20, None))

    def test_a_day_that_grows_is_updated(self):
        self.send(DAY)
        self.send(DAY.replace("48.2", "68.2"))
        self.assertEqual(self.row()["Screen time"], 120)

    def test_unclear_data_is_refused_whole(self):
        for bad, why in (("48 | Instagram", "#day"), ("#day 27/12/2026\n4 | X", "is not a day"), ("#day 2026-12-27\nInstagram", "minutes"),
                         ("#day 2026-12-27\n2900 | Instagram", "more than a day")):
            with self.assertRaisesRegex(QueryError, why):
                self.send(bad)
        self.assertEqual(self.ws.pages_of(CHECKIN), [])
        self.assertEqual(self.send("days?"), "28")
        self.assertIn("App & Website Activity", self.send("#day 2026-12-27\n"))

    def test_numbers_as_the_phone_writes_them(self):
        self.assertEqual([screen._minutes(x) for x in ("48", "48.25", "48,2", "1.234,5", "1,234.56", "1.234", "0,4 min", "")],
                         [48, 48.25, 48.2, 1234.5, 1234.56, 1234, 0.4, None])

    def test_a_failure_is_tried_again(self):
        with mock.patch.object(proposals, "write_synced", side_effect=QueryError("Notion is away")):
            with self.assertRaises(QueryError):
                self.send(DAY)
        self.assertEqual(self.send("days?"), "0")                     # it's kept: the phone needn't send it again
        self.assertEqual(self.row()["Screen time"], 100)

    def test_without_the_columns_it_says_so_and_keeps_the_day(self):
        with mock.patch.object(self.db, "properties", [p for p in self.db.properties if p.name not in self.COLUMNS]):
            with self.assertRaisesRegex(QueryError, "Screen time"):
                self.send(DAY)
        self.send("days?")
        self.assertEqual(self.row()["Screen time"], 100)

    def test_a_long_day_still_fits(self):
        apps = {f"An app with quite a long name {i}": 100 - i for i in range(90)}
        text = screen.as_text(apps, {a: (a, "Other") for a in apps})
        self.assertLess(len(text), 2000)
        self.assertTrue(text.endswith("m the rest (Other)"))


class Categories(Base):
    def test_no_answer_from_the_store_is_asked_again(self):
        with mock.patch.object(screen, "_store", side_effect=OSError("403")):
            self.send(DAY)
        self.assertIn("Strava (Other)", self.row()["Screen time apps"])
        self.send(DAY.replace("12-27", "12-26"))
        self.assertIn("Strava (Everyday)", self.row("2026-12-26")["Screen time apps"])

    def test_a_deleted_app_gets_its_name_back(self):
        self.send("#day 2026-12-27\n20 | com.old.game\n")
        self.assertEqual(self.row()["Screen time apps"], "20m Old Game (Games)")
        self.assertIn("Entertainment", screen.set_category(self.ws, "Old Game", "entertainment"))
        self.assertEqual(self.row()["Screen time apps"], "20m Old Game (Entertainment)")

    def test_what_the_user_says_holds(self):
        self.send(DAY + DAY.replace("12-27", "12-26"))
        screen.set_category(self.ws, "strava", "Social")
        self.assertIn("Strava (Social)", self.row()["Screen time apps"])
        self.assertIn("Strava (Everyday)", self.row("2026-12-26")["Screen time apps"])        # the app reads the newest
        screen.set_category(self.ws, "Instagram", "Work & study")
        self.send(DAY.replace("12-27", "12-28"), NOW + dt.timedelta(days=1))
        self.assertIn("Instagram (Work & study)", self.row("2026-12-28")["Screen time apps"])
        for app, category, why in (("Nope", "Social", "No app"), ("Strava", "Fun", "not a category")):
            with self.assertRaisesRegex(QueryError, why):
                screen.set_category(self.ws, app, category)

    def test_an_app_added_to_the_list_moves_unless_the_user_said(self):
        self.send(DAY + DAY.replace("12-27", "12-26"))
        with mock.patch.dict(screen.KNOWN, {"strava": "Social"}):
            self.assertEqual(self.send("days?"), "0")
            self.assertIn("Strava (Social)", self.row()["Screen time apps"])
            before = len(self.ws.pages_of(QUEUE))
            self.send("days?")
            self.assertEqual(len(self.ws.pages_of(QUEUE)), before)          # once
        screen.set_category(self.ws, "Strava", "Games")
        with mock.patch.dict(screen.KNOWN, {"strava": "Social"}):
            self.send("days?")
        self.assertIn("Strava (Games)", self.row()["Screen time apps"])

    def test_every_common_app_has_a_real_category(self):
        self.assertLessEqual({*screen.KNOWN.values(), *screen.GENRES.values()}, set(screen.CATEGORIES))

    def test_the_country_comes_from_the_time_zone(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "zone.tab").write_text("# x\nIT\t+4154+01229\tEurope/Rome\n")
            with mock.patch.object(screen.zoneinfo, "TZPATH", (folder,)):
                self.assertEqual((screen._country("Europe/Rome"), screen._country("Mars/Base")), ("it", "us"))


class Address(Base):
    def test_from_the_phone_to_notion(self):
        client = TestClient(build_http_app("127.0.0.1", "/mcp", "t" * 32, health_token="h" * 32), base_url="http://127.0.0.1:8765")
        with mock.patch.object(server, "_workspace", lambda: self.ws):
            post = lambda body, token="h" * 32: client.post(screen.PATH, content=body, headers={"authorization": f"Bearer {token}"})  # noqa: E731
            self.assertEqual(post("days?", "t" * 32).status_code, 401)
            self.assertEqual(post("days?").text, "28")
            self.assertEqual(post("hello").status_code, 422)
            self.assertIn("1h40", post(DAY).text)
        for thread in screen.threading.enumerate():
            if thread.name == "screen-time":
                thread.join(10)
        self.assertEqual(self.row()["Screen time"], 100)


if __name__ == "__main__":
    unittest.main()
