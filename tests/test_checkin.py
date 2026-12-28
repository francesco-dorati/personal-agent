"""The check-in, as the app keeps it before Notion's copy comes back.   python -m unittest discover tests"""
import unittest
from unittest import mock

from personal_agent_app import habits_data, live, sleep_data, state


class Remembered(unittest.TestCase):
    def test_sleep_typed_by_hand_shows_its_times_at_once(self):
        saved = {"rows": {"Daily Check-In": []}}
        with mock.patch.object(live, "load_cache", lambda name: saved), mock.patch.object(live, "save_cache"), \
                mock.patch.object(live, "changed_here"):
            state._remember_checkin("2026-12-20", {"sleep_hours": "7.5", "wakeup_time": "08:15", "satisfaction": 80})
        p = saved["rows"]["Daily Check-In"][0]["properties"]
        self.assertEqual((p["Sleep hours"], p["Wake-up time"], p["Satisfaction"]), (7.5, 8.25, 80))
        self.assertEqual(sleep_data.view(saved, "2026-12-20")["times"], "0:45 → 8:15")

    def test_an_edited_note_shows_at_once(self):
        log = {"page_id": "p1", "title": "Hike", "properties": {"Date": {"start": "2026-12-20"}, "Habit": ["Hike"], "Notes": "old"}}
        other = {"page_id": "p2", "title": "Run", "properties": {"Date": {"start": "2026-12-20"}, "Habit": ["Run"]}}
        saved = {"rows": {"Habits Log": [log, other]}}
        with mock.patch.object(live, "load_cache", lambda name: saved), mock.patch.object(live, "save_cache"), \
                mock.patch.object(live, "changed_here"):
            state._remember_log_edit([{"item": "p1", "properties": {"Notes": None, "Minutes": 45.0}}])
        self.assertEqual(habits_data.day_logs(saved, "hike", "2026-12-20"),
                         [{"page_id": "p1", "time": "", "note": "", "minutes": "45", "distance": "", "heart": "", "calories": ""}])
        self.assertEqual(habits_data.day_logs(saved, "Hike", "2026-12-21"), [])
        with mock.patch.object(live, "load_cache", lambda name: saved), mock.patch.object(live, "save_cache"), \
                mock.patch.object(live, "changed_here"):
            state._remember_log_edit([{"item": "p1", "properties": {"Date": "2026-12-20 15:04", "Distance": 5.2}}])
        self.assertEqual({k: v for k, v in habits_data.day_logs(saved, "Hike", "2026-12-20")[0].items() if k in ("time", "distance")},
                         {"time": "15:04", "distance": "5.2"})


class SavingTheDayType(unittest.IsolatedAsyncioTestCase):
    async def test_it_marks_the_day_as_logged_unless_it_is_taken_off(self):
        with mock.patch.object(live, "_write", mock.AsyncMock(return_value="Saved 1.")) as write:
            await live.save_day_types("2026-12-28", ["Uni", "Study"])
            await live.save_day_types("2026-12-28", [])
        calls = [(c.args[0], c.args[1]) for c in write.await_args_list]
        self.assertEqual([tool for tool, _ in calls], ["set_logged", "save", "save"])
        self.assertEqual((calls[0][1]["days"], calls[0][1]["logged"]), ("2026-12-28", True))
        self.assertEqual([c[1]["changes"][0]["properties"] for c in calls[1:]], [{"Day type": ["Uni", "Study"]}, {"Day type": []}])
        self.assertEqual(calls[1][1]["changes"][0]["item"], "2026-12-28")


if __name__ == "__main__":
    unittest.main()
