"""Sleep from the watch: reading the Shortcut's text, the nights, and what reaches the check-in."""
from __future__ import annotations

import datetime as dt
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from starlette.testclient import TestClient

from personal_agent import habits, server, sleep
from personal_agent.query import QueryError
from personal_agent.server import build_http_app
from personal_agent.values import decode

import test_proposals as tp
from test_proposals import CHECKIN, QUEUE, FakeWS

EXTRA = ["Fell asleep", "Sleep quality", "Deep sleep", "REM sleep", "Time awake", "HRV", "Breathing rate",
         "Resting heart rate"]


def night(day: int, start="23:30", stages=(("Core", 120), ("Deep", 60), ("REM", 60), ("Awake", 10), ("Core", 200)),
          zone="+01:00", month=12):
    """One night's lines, falling asleep the evening before `day`: (start, end, stage)."""
    hh, mm = map(int, start.split(":"))
    evening = dt.date(2026, month, day) - dt.timedelta(days=1 if hh >= 12 else 0)
    at = dt.datetime.combine(evening, dt.time(hh, mm)).replace(tzinfo=dt.timezone(dt.timedelta(hours=int(zone[:3]))))
    out = []
    for stage, minutes in stages:
        end = at + dt.timedelta(minutes=minutes)
        out.append((at.isoformat(), end.isoformat(), stage))
        at = end
    return out


def text(*nights, extra=""):
    lines = [line for n in nights for line in n]
    return ("#sleep start\n" + "\n".join(x[0] for x in lines) + "\n#sleep end\n" + "\n".join(x[1] for x in lines)
            + "\n#sleep stage\n" + "\n".join(x[2] for x in lines) + "\n" + extra)


def at(day, hour=9, month=12):
    return dt.datetime(2026, month, day, hour, tzinfo=dt.timezone.utc)


class Base(unittest.TestCase):
    def setUp(self):
        self.ws = FakeWS()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.ws.settings = types.SimpleNamespace(**{**vars(self.ws.settings), "state_dir": self.folder,
                                                    "timezone": "Europe/Berlin"})
        db = next(d for d in self.ws.registry().databases if d.data_source_id == CHECKIN)
        for patch in (mock.patch.object(db, "properties", [*db.properties, *(tp.prop(n, "number") for n in EXTRA)]),
                      mock.patch.dict(tp.TYPES, {CHECKIN: {**tp.TYPES[CHECKIN], **{n: "number" for n in EXTRA}}})):
            patch.start()
            self.addCleanup(patch.stop)

    def row(self, day):
        found = [p["properties"] for p in self.ws.pages_of(CHECKIN)
                 if (decode(p["properties"]["Date"]) or {}).get("start") == day]
        self.assertEqual(len(found), 1, day)
        return {k: decode(v) for k, v in found[0].items()}


class Nights(Base):
    def test_a_night_fills_the_morning_it_ended(self):
        vitals = ("#hrv date\n2026-12-27T02:00:00+01:00\n2026-12-27T04:00:00+01:00\n2026-12-27T15:00:00+01:00\n"
                  "#hrv value\n50,5\n60.5 ms\n200\n#resting date\n2026-12-27T00:00:00+01:00\n#resting value\n54")
        out = sleep.receive(self.ws, text(night(27), extra=vitals), at(27))
        row = self.row("2026-12-27")
        self.assertEqual((row["Sleep hours"], row["Wake-up time"], row["Fell asleep"]), (7.33, 7.0, 23.5))
        self.assertEqual((row["Deep sleep"], row["REM sleep"], row["Time awake"]), (60, 60, 10))
        self.assertEqual((row["HRV"], row["Resting heart rate"]), (55.5, 54))      # the afternoon's is not the night's
        self.assertIsNone(row["Sleep quality"])                                    # no usual bedtime yet
        self.assertFalse(row["Log Complete"])
        self.assertEqual(out, "Sun 27 Dec: slept 7:20, 23:30 → 7:00")

    def test_sending_it_again_changes_nothing(self):
        sleep.receive(self.ws, text(night(27)), at(27))
        before = len(self.ws.pages_of(QUEUE))
        sleep.receive(self.ws, text(night(27)), at(27))
        self.assertEqual(len(self.ws.pages_of(QUEUE)), before)

    def test_sleeping_on_updates_the_night(self):
        sleep.receive(self.ws, text(night(27, stages=(("Core", 240),))), at(27, 3))
        sleep.receive(self.ws, text(night(27, stages=(("Core", 240), ("Awake", 20), ("REM", 180)))), at(27))
        row = self.row("2026-12-27")
        self.assertEqual((row["Sleep hours"], row["Time awake"]), (7, 20))

    def test_what_the_user_typed_wins(self):
        habits.log_checkin(self.ws, date="2026-12-27", sleep_hours=9, morning_energy=60)
        sleep.receive(self.ws, text(night(27)), at(27))
        row = self.row("2026-12-27")
        self.assertEqual((row["Sleep hours"], row["Wake-up time"], row["Morning Energy"]), (9, 7.0, 60))
        habits.log_checkin(self.ws, date="2026-12-27", wakeup_time="08:15")         # corrected by hand afterwards
        sleep.receive(self.ws, text(night(27, stages=(("Core", 500),))), at(27))
        self.assertEqual(self.row("2026-12-27")["Wake-up time"], 8.25)

    def test_a_nap_is_not_a_night(self):
        nap = night(27, "14:00", (("Core", 90),))
        nap = [(a.replace("12-26", "12-27"), b.replace("12-26", "12-27"), s) for a, b, s in nap]
        sleep.receive(self.ws, text(night(27), nap), at(27, 18))
        self.assertEqual(self.row("2026-12-27")["Sleep hours"], 7.33)

    def test_two_devices_are_not_counted_twice(self):
        phone = night(27, stages=(("In Bed", 460), ))
        other = night(27, stages=(("Asleep", 450),))
        sleep.receive(self.ws, text(night(27), phone, other), at(27))
        self.assertEqual(self.row("2026-12-27")["Sleep hours"], 7.5)

    def test_a_night_cut_by_the_window_is_left_alone(self):
        sleep.receive(self.ws, text(night(24, stages=(("Core", 130),)), night(27)), at(27))
        self.assertEqual(len(self.ws.pages_of(CHECKIN)), 1)

    def test_old_nights_keep_their_time_zone_after_a_flight(self):
        sleep.receive(self.ws, text(night(27)), at(27))
        moved = [(dt.datetime.fromisoformat(a).astimezone(dt.timezone(dt.timedelta(hours=8))).isoformat(),
                  dt.datetime.fromisoformat(b).astimezone(dt.timezone(dt.timedelta(hours=8))).isoformat(), s)
                 for a, b, s in night(27)]
        sleep.receive(self.ws, text(moved, night(28, zone="+08:00")), at(28))
        self.assertEqual(self.row("2026-12-27")["Wake-up time"], 7.0)
        self.assertEqual(self.row("2026-12-28")["Wake-up time"], 7.0)

    def test_italian_stages(self):
        it = (("Principale", 200), ("Profondo", 60), ("Veglia", 10), ("REM", 90), ("A letto", 5))
        sleep.receive(self.ws, text(night(27, stages=it)), at(27))
        row = self.row("2026-12-27")
        self.assertEqual((row["Sleep hours"], row["Deep sleep"], row["REM sleep"]), (5.83, 60, 90))

    def test_unclear_data_is_refused_whole(self):
        for bad, why in ((text(night(27, stages=(("Core", 200), ("Dreamy", 60)))), "Dreamy"),
                         (text(night(27)).replace("#sleep end\n", "#sleep end\n2026-12-27T01:00:00+01:00\n"), "same number"),
                         (text([("27 Dec 2026", "27 Dec 2026", "Core")]), "ISO 8601"), ("hello", "sleep start")):
            with self.assertRaisesRegex(QueryError, why):
                sleep.receive(self.ws, bad, at(27))
        self.assertEqual(self.ws.pages_of(CHECKIN), [])

    def test_no_new_night(self):
        self.assertIn("No night", sleep.receive(self.ws, "#sleep start\n#sleep end\n#sleep stage\n", at(27)))

    def test_missing_columns_are_skipped(self):
        db = next(d for d in self.ws.registry().databases if d.data_source_id == CHECKIN)
        with mock.patch.object(db, "properties", [p for p in db.properties if p.name not in EXTRA]):
            sleep.receive(self.ws, text(night(27)), at(27))
        self.assertEqual(self.row("2026-12-27")["Sleep hours"], 7.33)


class Quality(Base):
    def test_from_the_fourth_night_and_across_midnight(self):
        for day, start in ((20, "23:50"), (21, "00:10"), (22, "00:00")):
            sleep.receive(self.ws, text(night(day, start, (("Core", 480),))), at(day))
            self.assertIsNone(self.row(f"2026-12-{day}")["Sleep quality"])
        sleep.receive(self.ws, text(night(23, "00:20", (("Core", 480),))), at(23))
        self.assertEqual(self.row("2026-12-23")["Sleep quality"], 100)
        sleep.receive(self.ws, text(night(24, "03:00", (("Core", 180), ("Awake", 40), ("Core", 120)))), at(24))
        self.assertEqual(self.row("2026-12-24")["Sleep quality"], 31)     # 20 for 5h, 1 for ~3h late, 10 for 40m awake


class Address(Base):
    MAIN, HEALTH = "t" * 32, "h" * 32

    def post(self, token, path=sleep.PATH, health=HEALTH, body=None):
        client = TestClient(build_http_app("127.0.0.1", "/mcp", self.MAIN, health_token=health),
                            base_url="http://127.0.0.1:8765")
        with mock.patch.object(server, "_workspace", lambda: self.ws):
            return client.post(path, content=body if body is not None else text(night(27)),
                               headers={"authorization": f"Bearer {token}"})

    def test_each_token_opens_its_own_door(self):
        self.assertEqual(self.post(self.HEALTH).status_code, 200)
        self.assertEqual(self.post(self.HEALTH, "/mcp").status_code, 401)
        self.assertEqual(self.post(self.MAIN).status_code, 401)
        self.assertEqual(self.post("").status_code, 401)

    def test_off_without_a_token(self):
        self.assertEqual(self.post(self.MAIN, health="").status_code, 401)
        self.assertEqual(self.post("", health="").status_code, 401)

    def test_says_what_is_wrong(self):
        r = self.post(self.HEALTH, body="nothing")
        self.assertEqual((r.status_code, "Text action" in r.text), (422, True))
        self.assertEqual(self.post(self.HEALTH, body=b"x" * (sleep.MAX_BYTES + 1)).status_code, 413)


if __name__ == "__main__":
    unittest.main()
