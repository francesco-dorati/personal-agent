"""The check-in, as the app keeps it before Notion's copy comes back.   python -m unittest discover tests"""
import unittest
from unittest import mock

from personal_agent_app import live, sleep_data, state


class Remembered(unittest.TestCase):
    def test_sleep_typed_by_hand_shows_its_times_at_once(self):
        saved = {"rows": {"Daily Check-In": []}}
        with mock.patch.object(live, "load_cache", lambda name: saved), mock.patch.object(live, "save_cache"), \
                mock.patch.object(live, "changed_here"):
            state._remember_checkin("2026-12-20", {"sleep_hours": "7.5", "wakeup_time": "08:15", "satisfaction": 80})
        p = saved["rows"]["Daily Check-In"][0]["properties"]
        self.assertEqual((p["Sleep hours"], p["Wake-up time"], p["Satisfaction"]), (7.5, 8.25, 80))
        self.assertEqual(sleep_data.view(saved, "2026-12-20")["times"], "0:45 → 8:15")


if __name__ == "__main__":
    unittest.main()
