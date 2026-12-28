"""The habit analysis, on small hand-made bundles.   python -m unittest discover tests"""
import datetime as dt
import unittest
import unittest.mock

from personal_agent_app import habits_data, sample

TODAY = dt.date(2026, 12, 17)


def habit(name, target=1, per="WEEK", kind="POSITIVE", cat="Health", status="ACTIVE"):
    return {"title": name, "properties": {"Status": status, "Measure": "CHECK", "Target": target, "Target per": per,
                                          "Type": kind, "Category": [cat], "Started": {"start": "2026-06-01"}}}


def log(name, day, link=True, time="10:00"):
    props = {"Date": {"start": f"{day.isoformat()}T{time}:00.000+01:00"}}
    if link:
        props["Habit"] = [name]
    return {"title": name, "page_id": f"{name}-{day}-{time}-{link}", "properties": props}


def days_back(*ns):
    return [TODAY - dt.timedelta(days=n) for n in ns]


class Analysis(unittest.TestCase):
    def test_no_habits_means_no_data(self):
        self.assertFalse(habits_data.analyze({"rows": {}}, TODAY)["has_data"])
        self.assertFalse(habits_data.analyze(None, TODAY)["has_data"])

    def test_states_follow_the_habits_own_rhythm(self):
        rows = {"Habits": [habit("Weekly"), habit("Gone", per="DAY")],
                "Habits Log": [log("Weekly", d) for d in days_back(2, 9, 16)]
                + [log("Gone", d) for d in days_back(*range(40, 90))]}
        view = habits_data.analyze({"rows": rows}, TODAY)
        state = {r["name"]: r["state"] for r in view["habits"]}
        self.assertEqual(state["Weekly"], "On track")
        self.assertEqual(state["Gone"], "Quiet 40d")
        self.assertEqual(view["habits"][0]["name"], "Gone")          # the most urgent first

    def test_an_unlinked_duplicate_counts_once(self):
        d = TODAY - dt.timedelta(days=1)
        rows = {"Habits": [habit("Run", target=2)],
                "Habits Log": [log("Run", d), log("Run", d, link=False)]}
        view = habits_data.analyze({"rows": rows}, TODAY)
        self.assertEqual(view["counts"]["logs"], 1)
        rows["Habits Log"].append(log("Run", d, link=False, time="18:00"))   # a second, real one
        self.assertEqual(habits_data.analyze({"rows": rows}, TODAY)["counts"]["logs"], 2)

    def test_limits(self):
        rows = {"Habits": [habit("Takeaway", target=2, kind="NEGATIVE", cat="Bad")],
                "Habits Log": [log("Takeaway", d) for d in days_back(0, 1, 3)]}
        view = habits_data.analyze({"rows": rows}, TODAY)
        self.assertEqual(view["habits"][0]["state"], "Over limit")
        self.assertEqual(view["hints"][0]["title"], "Over a limit")

    def test_quiet_together_and_stalled_before(self):
        names = ["A", "B", "C"]
        rows = {"Habits": [habit(n, per="DAY") for n in names], "Habits Log": []}
        for i, n in enumerate(names):
            active = [d for d in days_back(*range(30 + i, 200)) if not (120 <= (TODAY - d).days <= 140 + i)]
            rows["Habits Log"] += [log(n, d) for d in active]
        hint = habits_data.analyze({"rows": rows}, TODAY)["hints"][0]
        self.assertEqual(hint["title"], "Three went quiet together")
        self.assertIn("stalled together", hint["body"])

    def test_checkins_need_days_on_both_sides(self):
        rows = {"Habits": [habit("Gym", target=3)],
                "Habits Log": [log("Gym", d) for d in days_back(*range(1, 60, 2))],
                "Daily Check-In": [{"title": "x", "properties": {"Date": {"start": d.isoformat()}, "Satisfaction": 60}}
                                   for d in days_back(1, 3)]}
        cmp = habits_data.analyze({"rows": rows}, TODAY)["compare"]
        self.assertFalse(cmp["ok"])

    def test_sample_bundle_is_complete(self):
        view = habits_data.analyze(sample.bundle(TODAY), TODAY)
        self.assertEqual(len(view["hints"]), 3)
        self.assertTrue(view["compare"]["ok"])
        self.assertTrue(all(len(r["bars"]) == 12 for r in view["habits"]))


class DayTypes(unittest.TestCase):
    def rows(self, **props):
        return {"rows": {"Habits": [habit("Run")], "Habits Log": [log("Run", d) for d in days_back(0, 3)], "Daily Check-In": [
            {"title": TODAY.isoformat(), "properties": {"Date": {"start": TODAY.isoformat()}, **props}}]}}

    def test_kinds_of_day_colour_the_calendar(self):
        view = habits_data.analyze(self.rows(**{"Day type": ["Study", "Uni", "Something else"], "Log Complete": True}), TODAY)
        self.assertEqual(view["day_types"], {TODAY.isoformat(): ["Uni", "Study"]})
        weeks, totals = habits_data.type_calendar(view["calendar"], view["day_types"])
        cells = {c["iso"]: c for w in weeks for c in w["cells"] if not c["blank"]}
        both = cells[TODAY.isoformat()]
        self.assertIn(habits_data.TYPE_COLOUR["Uni"] + " 0% 50%", both["colour"])
        self.assertEqual([h["name"] for h in both["habits"]], ["Uni", "Study"])
        self.assertEqual({t["name"]: t["days"] for t in totals if t["days"]}, {"Uni": 1, "Study": 1})
        other = cells[days_back(3)[0].isoformat()]
        self.assertEqual((other["colour"], other["count"], other["habits"]), (habits_data.C["line"], "No day type", []))

    def test_one_day(self):
        iso = TODAY.isoformat()
        self.assertEqual(habits_data.day_view(self.rows(**{"Day type": ["Work"]}), iso, TODAY)["checkin"]["types"], ["Work"])
        self.assertEqual(habits_data.day_view(self.rows(**{"Day type": None}), iso, TODAY)["checkin"]["types"], [])
        self.assertTrue(habits_data.only_city({"City": ["Rome"], "Day type": []}))
        self.assertFalse(habits_data.only_city({"City": ["Rome"], "Day type": ["Free"]}))


if __name__ == "__main__":
    unittest.main()


class About(unittest.TestCase):
    def test_sections_and_headings(self):
        from personal_agent_app.about_data import sections
        secs = sections("Intro line\nGoals:\n- one\n  - sub\n## Values\n- two\n[database: x]")
        self.assertEqual([h for h, _ in secs], ["", "Goals", "Values"])
        self.assertEqual(secs[1][1], [("b", "one"), ("s", "sub")])

    def test_sample_person(self):
        from personal_agent_app import about_data
        view = about_data.analyze(sample.about_bundle(TODAY), TODAY)
        self.assertEqual(view["profile"]["name"], "Alex Rivera")
        self.assertEqual([d["name"] for d in view["directions"]], ["Personal", "Professional", "Academic", "Financial"])
        self.assertEqual(len(view["limits"][0]["cells"]), 12)
        self.assertTrue(all(c["state"] == "ongoing" for c in view["limits"][1]["cells"]))

    def test_inactive_rows_and_missing_pages(self):
        from personal_agent_app import about_data
        bundle = {"rows": {"Priorities": [{"title": "Old", "properties": {"Status": "INACTIVE", "Group": "PERSONAL"}}]},
                  "pages": {}}
        view = about_data.analyze(bundle, TODAY)
        self.assertEqual(view["priorities_total"], 0)
        self.assertFalse(any(d["found"] for d in view["directions"]))


class Filter(unittest.TestCase):
    def setUp(self):
        self.rows = {"Habits": [habit("Run", cat="Health"), habit("Read", cat="Learning"),
                                habit("Takeaway", target=2, kind="NEGATIVE", cat="Bad")],
                     "Habits Log": [log("Run", d) for d in days_back(1, 2)] + [log("Read", d) for d in days_back(1)]
                     + [log("Takeaway", d) for d in days_back(1)]}

    def day(self, view, n):
        cells = [c for w in view["calendar"] for c in w["cells"] if not c["blank"]]
        return cells[-1 - n]

    def test_hover_lists_the_days_habits(self):
        view = habits_data.analyze({"rows": self.rows}, TODAY)
        yesterday = self.day(view, 1)
        self.assertEqual(yesterday["count"], "2 good habits")
        self.assertEqual([h["name"] for h in yesterday["habits"]], ["Read", "Run", "Takeaway"])   # limits last

    def test_a_category_narrows_calendar_and_table(self):
        view = habits_data.analyze({"rows": self.rows}, TODAY, category="Learning")
        self.assertEqual([r["name"] for r in view["habits"]], ["Read"])
        self.assertEqual([h["name"] for h in self.day(view, 1)["habits"]], ["Read"])
        self.assertEqual(self.day(view, 2)["count"], "Nothing logged")
        self.assertEqual(len(view["hints"]), habits_data.analyze({"rows": self.rows}, TODAY)["hints"].__len__())

    def test_limits_category_counts_limits(self):
        view = habits_data.analyze({"rows": self.rows}, TODAY, category="Bad")
        self.assertTrue(view["calendar_limits"])
        self.assertEqual(self.day(view, 1)["count"], "1 limit")
        self.assertEqual(view["categories"][-1]["name"], "Bad")                              # limits last

    def test_unknown_category_means_all(self):
        self.assertEqual(habits_data.analyze({"rows": self.rows}, TODAY, category="Gone")["category"], "")


class HabitPage(unittest.TestCase):
    def test_detail_by_slug_id_or_name(self):
        rows = {"Habits": [{**habit("Learn Mandarin", per="DAY"), "id": "HAB-1"}],
                "Habits Log": [log("Learn Mandarin", d) for d in days_back(1, 2, 3)]}
        for key in ("learn-mandarin", "HAB-1", "Learn Mandarin"):
            d = habits_data.detail({"rows": rows}, key, TODAY)
            self.assertTrue(d["found"], key)
        self.assertEqual(d["stats"][0], {"label": "days in a row", "value": "3"})
        self.assertEqual(d["recent"][0]["date"], "Wed 16 Dec")
        self.assertFalse(habits_data.detail({"rows": rows}, "nope", TODAY)["found"])

    def test_cards_know_today(self):
        rows = {"Habits": [habit("Run", per="DAY")], "Habits Log": [log("Run", TODAY)]}
        row = habits_data.analyze({"rows": rows}, TODAY)["habits"][0]
        self.assertTrue(row["done_today"])
        self.assertEqual((row["slug"], row["big_label"]), ("run", "last 4 weeks"))


class Days(unittest.TestCase):
    rows = {"Habits": [habit("Run", per="DAY"), habit("Read", cat="Learning"),
                       habit("Takeaway", target=2, kind="NEGATIVE", cat="Bad")],
            "Habits Log": [log("Run", d) for d in days_back(0, 2)] + [log("Takeaway", d) for d in days_back(2, 2)]}

    def test_fortnight_ends_today(self):
        view = habits_data.analyze({"rows": self.rows}, TODAY)
        run = next(r for r in view["habits"] if r["name"] == "Run")
        self.assertEqual(len(run["fortnight"]), 14)
        self.assertEqual(run["fortnight"][-1]["iso"], TODAY.isoformat())
        self.assertEqual([d["state"] for d in run["fortnight"][-3:]], ["done", "miss", "done"])
        self.assertEqual(view["fortnight_heads"][0], (TODAY - dt.timedelta(days=13)).strftime("%a")[:2])

    def test_one_day_lists_every_habit(self):
        day = habits_data.day_items({"rows": self.rows}, (TODAY - dt.timedelta(days=2)).isoformat(), TODAY)
        got = {i["name"]: (i["done"], i["count"]) for i in day["items"]}
        self.assertEqual(got, {"Run": (True, 1), "Read": (False, 0), "Takeaway": (True, 1)})
        self.assertTrue(habits_data.day_items({"rows": self.rows}, "2027-01-05", TODAY)["future"])

    def test_calendar_squares_know_their_day(self):
        cells = [c for w in habits_data.analyze({"rows": self.rows}, TODAY)["calendar"] for c in w["cells"]
                 if not c["blank"]]
        self.assertEqual(cells[-1]["iso"], TODAY.isoformat())


class Forget(unittest.TestCase):
    def test_removing_drops_the_latest_log_of_that_day_from_saved_data(self):
        import tempfile, os
        from personal_agent_app import live, state
        with tempfile.TemporaryDirectory() as tmp, unittest.mock.patch.dict(os.environ, {"XDG_CACHE_HOME": tmp}):
            live.save_cache("habits", {"rows": {"Habits Log": [
                {"title": "Run", "properties": {"Habit": ["Run"], "Date": {"start": "2026-12-15T08:00:00+01:00"}}},
                {"title": "Run", "properties": {"Habit": ["Run"], "Date": {"start": "2026-12-15T19:00:00+01:00"}}},
                {"title": "Run", "properties": {"Habit": ["Run"], "Date": {"start": "2026-12-16"}}}]}})
            state._forget_log("Run", "2026-12-15")
            left = [r["properties"]["Date"]["start"] for r in live.load_cache("habits")["rows"]["Habits Log"]]
            self.assertEqual(left, ["2026-12-15T08:00:00+01:00", "2026-12-16"])


class Blocks(unittest.TestCase):
    def test_today_and_status(self):
        rows = {"Habits": [habit("Run", per="DAY"), habit("Swim", per="DAY"), habit("Read", target=2, cat="Learning"),
                           habit("Paint", cat="Hobbies"), habit("Draw", cat="Hobbies")],
                "Habits Log": [log("Run", TODAY)] + [log("Paint", d) for d in days_back(*range(40, 120, 7))]
                              + [log("Draw", d) for d in days_back(*range(60, 120, 7))]}
        view = habits_data.analyze({"rows": rows}, TODAY)
        self.assertEqual([(i["name"], i["done"]) for i in view["today"]["items"]], [("Run", True)])
        self.assertEqual(view["today"]["done"], 1)
        quiet = view["status"]["quiet"]
        self.assertEqual([(i["name"], i["big"]) for i in quiet][:2], [("Draw", "60d"), ("Paint", "40d")])
        self.assertIn(("Run", "today"), [(i["name"], i["big"]) for i in view["status"]["track"]])

    def test_icons_and_order_by_category(self):
        rows = {"Habits": [{**habit("Zed", cat="Health"), "icon": {"emoji": "🏃"}},
                           {**habit("Abe", cat="Learning"), "icon": {"notion": "book", "color": "blue"}},
                           habit("Bob", cat="Health")],
                "Habits Log": [log("Zed", d) for d in days_back(1, 2)] + [log("Abe", d) for d in days_back(1)]}
        rows_out = habits_data.analyze({"rows": rows}, TODAY)["habits"]
        self.assertEqual([r["name"] for r in rows_out], ["Bob", "Zed", "Abe"])     # Health first (more logs)
        self.assertEqual({r["name"]: (r["icon_kind"], r["icon"]) for r in rows_out},
                         {"Bob": ("none", ""), "Zed": ("emoji", "🏃"), "Abe": ("notion", "book")})


class Trends(unittest.TestCase):
    def test_week_by_week_and_momentum(self):
        rows = {"Habits": [habit("Run", per="DAY", cat="Health"), habit("Read", target=2, cat="Learning")],
                "Habits Log": [log("Run", d) for d in days_back(0, 1, 2, 30, 31)] + [log("Read", d) for d in days_back(40)]}
        t = habits_data.analyze({"rows": rows}, TODAY)["trends"]
        self.assertEqual([c["name"] for c in t["series"]], ["Health", "Learning"])
        self.assertEqual(t["stacked"][-1]["Health"], 3)                 # this week
        self.assertTrue(any(row["Learning"] for row in t["stacked"]))  # the first week shown has a log
        self.assertEqual(sum(1 for row in t["stacked"] if not any(row[c] for c in ("Health", "Learning"))
                             and row is t["stacked"][0]), 0)
        run = next(m for m in t["momentum"] if m["name"] == "Run")
        self.assertEqual((run["now"], run["before"]), (3, 2))


class DayView(unittest.TestCase):
    def test_what_happened_on_a_day(self):
        day = days_back(3)[0]
        iso = day.isoformat()
        pid = "4" * 32
        rows = {"Habits": [habit("Run", per="DAY")],
                "Habits Log": [log("Run", day)],
                "Daily Check-In": [{"title": iso, "page_id": pid, "properties": {
                    "Date": {"start": iso}, "Sleep hours": 7.5, "Wake-up time": 7.75, "Satisfaction": 60}}],
                "Journaling": [{"title": "On leaving", "page_id": pid, "properties": {"Date": {"start": iso}}}],
                "Interactions": [{"title": "Call", "page_id": pid,
                                  "properties": {"Date": {"start": iso}, "People": ["Ana", "Bo"]}}],
                "Movies": [{"title": "Yi Yi", "page_id": pid, "properties": {"Last Watched": {"start": iso},
                                                                             "Rating": 5}},
                           {"title": "Other", "page_id": pid, "properties": {"Last Watched": None}}]}
        v = habits_data.day_view({"rows": rows}, iso, TODAY)
        self.assertEqual([i["name"] for i in v["items"] if i["done"]], ["Run"])
        self.assertEqual((v["checkin"]["sleep"], v["checkin"]["wake"], v["checkin"]["satisfaction"]), (7.5, "7:45", 60))
        self.assertEqual(v["journal"][0]["title"], "On leaving")
        self.assertEqual(v["people"][0]["meta"], "Ana, Bo")
        self.assertEqual([(m["title"], m["meta"]) for m in v["movies"]], [("Yi Yi", "★★★★★")])
        self.assertTrue(v["movies"][0]["url"].startswith("https://www.notion.so/"))
        self.assertIsNone(habits_data.day_view({"rows": rows}, TODAY.isoformat(), TODAY)["checkin"])

    def test_how_long_a_log_lasted(self):
        a, b = log("Hike", TODAY), log("Run", TODAY)
        a["properties"].update({"Minutes": 76, "Notes": "to the castle"})
        rows = {"Habits": [habit("Hike", per="WEEK"), habit("Run", per="DAY")], "Habits Log": [a, b]}
        items = {i["name"]: i["info"] for i in habits_data.day_items({"rows": rows}, TODAY.isoformat(), TODAY)["items"]}
        self.assertEqual(items, {"Hike": "1h16 · to the castle", "Run": ""})
        cells = [c for w in habits_data.detail({"rows": rows}, "hike", TODAY)["calendar"] for c in w["cells"] if c["habits"]]
        self.assertIn("1h16 · to the castle", cells[0]["habits"][0]["name"])
        self.assertEqual([habits_data.lasted(m) for m in (None, 0, 45, 60)], ["", "", "45 min", "1h00"])

    def test_the_history_begins_in_december_2025(self):
        old, new = dt.date(2025, 11, 30), dt.date(2025, 12, 1)
        rows = {"Habits": [habit("Run", per="DAY")], "Habits Log": [log("Run", old), log("Run", new)], "Daily Check-In": [
            {"title": "x", "properties": {"Date": {"start": d.isoformat()}, "Log Complete": True}} for d in (old, new)]}
        _, logs, checkins = habits_data._parse({"rows": rows}, TODAY)
        self.assertEqual(([d for d, _ in logs["Run"]], list(checkins)), ([new], [new]))
        cells = [c for w in habits_data.analyze({"rows": rows}, TODAY)["calendar"] for c in w["cells"] if not c["blank"]]
        self.assertEqual((cells[0]["iso"], cells[0]["checked"]), ("2025-12-01", True))
        own = [c for w in habits_data.detail({"rows": rows}, "run", TODAY)["calendar"] for c in w["cells"] if not c["blank"]]
        self.assertEqual([c["iso"] for c in own if c["checked"]], ["2025-12-01"])          # a habit's own calendar too

    def test_on_track_slipping_or_quiet(self):
        """A weekly habit is in time for 11 days after the last one; nothing is ever "due"."""
        for ago, state in ((3, "On track"), (11, "On track"), (12, "Slipping"), (30, "Quiet 30d")):
            rows = {"Habits": [habit("Run")], "Habits Log": [log("Run", d) for d in days_back(*range(ago, 100, 7))]}
            self.assertEqual(habits_data.analyze({"rows": rows}, TODAY)["habits"][0]["state"], state, ago)

    def test_a_day_not_logged_is_unknown_not_missed(self):
        done = [TODAY - dt.timedelta(days=n) for n in (1, 2, 5, 6)]                 # 3 and 4 days ago: nothing, and not logged
        check = lambda *ago: [{"title": "x", "properties": {"Date": {"start": (TODAY - dt.timedelta(days=n)).isoformat()},      # noqa: E731
                                                            "Log Complete": True}} for n in ago]
        rows = {"Habits": [habit("Run", per="DAY")], "Habits Log": [log("Run", d) for d in done], "Daily Check-In": check(1, 2, 5, 6)}
        run = habits_data.analyze({"rows": rows}, TODAY)["habits"][0]
        self.assertEqual((run["big"], run["note"]), ("100%", "4 days in a row"))
        rows["Daily Check-In"] = check(1, 2, 3, 4, 5, 6)                             # logged without it: really missed
        run = habits_data.analyze({"rows": rows}, TODAY)["habits"][0]
        self.assertEqual((run["big"], run["note"]), ("67%", "2 days in a row"))
        week = habits_data._streak([(d, 1.0) for d in days_back(1, 2, 8, 15, 16)], "WEEK", 2, TODAY, "CHECK", {TODAY - dt.timedelta(days=1)})
        self.assertEqual(week, (2, "week"))                                          # the week between can't be judged

    def test_only_the_box_says_a_day_is_logged(self):
        day, mine = days_back(3)[0], days_back(5)[0]
        watch = {"Sleep hours": 7.33, "Wake-up time": 7.0, "Fell asleep": 23.5, "Sleep quality": 82, "Deep sleep": 65,
                 "REM sleep": 100, "Time awake": 12, "HRV": 55.5, "Resting heart rate": 54}
        rows = {"Habits": [habit("Run", per="DAY")], "Habits Log": [log("Run", mine)], "Daily Check-In": [
            {"title": "a", "properties": {"Date": {"start": day.isoformat()}, "Log Complete": False, **watch}},
            {"title": "b", "properties": {"Date": {"start": mine.isoformat()}, "Log Complete": True, "Work Satisfaction": 40, **watch}}]}
        c = habits_data.day_view({"rows": rows}, day.isoformat(), TODAY)["checkin"]
        self.assertEqual((c["logged"], c["sleep"]), (False, 7.33))
        c = habits_data.day_view({"rows": rows}, mine.isoformat(), TODAY)["checkin"]
        self.assertEqual((c["logged"], c["work"], c["satisfaction"]), (True, 40, None))
        _, _, checkins = habits_data._parse({"rows": rows}, TODAY)
        self.assertEqual([d for d, c in checkins.items() if c["_logged"]], [mine])
        habits_data.analyze({"rows": rows}, TODAY)
