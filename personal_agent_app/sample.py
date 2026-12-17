"""Invented habits, shaped exactly like what the server returns: what the Habits page
shows until your own data has been fetched. Generic on purpose (this repo is public)."""
from __future__ import annotations

import datetime as dt
import random

# name, category, type, target, per, daily chance, (stalls: list of (from, to) day offsets back from today)
_HABITS = [
    ("Exercise",            "Health",   "POSITIVE", 4, "WEEK", 0.55, [(5, 0)]),
    ("Learn Spanish",       "Learning", "POSITIVE", 1, "DAY",  0.50, [(34, 0), (150, 132)]),
    ("Read",                "Learning", "POSITIVE", 4, "WEEK", 0.45, [(29, 0), (148, 135)]),
    ("Side project",        "Learning", "POSITIVE", 1, "WEEK", 0.20, [(31, 0), (151, 136)]),
    ("Journaling",          "Mind",     "POSITIVE", 2, "WEEK", 0.18, [(17, 0)]),
    ("Call family",         "Social",   "POSITIVE", 1, "WEEK", 0.22, []),
    ("See friends",         "Social",   "POSITIVE", 2, "WEEK", 0.35, []),
    ("Hike",                "Hobbies",  "POSITIVE", 1, "WEEK", 0.16, [(8, 0)]),
    ("Cook something new",  "Hobbies",  "POSITIVE", 1, "WEEK", 0.18, []),
    ("Takeaway",            "Limits",   "NEGATIVE", 2, "WEEK", 0.22, []),
    ("Late screens",        "Limits",   "NEGATIVE", 3, "WEEK", 0.40, []),
]
START_DAYS = 245


def _date(day: dt.date, hour: int, minute: int) -> dict:
    return {"start": f"{day.isoformat()}T{hour:02d}:{minute:02d}:00.000+01:00", "end": None}


def bundle(today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    rng = random.Random(7)
    start = today - dt.timedelta(days=START_DAYS)
    habits, logs, checkins = [], [], []
    exercise: set[dt.date] = set()
    for i, (name, cat, kind, target, per, chance, stalls) in enumerate(_HABITS, 1):
        habits.append({"id": f"HAB-{i}", "page_id": f"sample-hab-{i}", "title": name, "last_edited": "",
                       "properties": {"Status": "ACTIVE", "Measure": "CHECK", "Target": target, "Target per": per,
                                      "Type": kind, "Category": [cat], "Started": {"start": start.isoformat(), "end": None}}})
        for k in range(START_DAYS + 1):
            day = start + dt.timedelta(days=k)
            back = (today - day).days
            if any(lo <= back <= hi for hi, lo in stalls):
                continue
            boost = 1.0
            if name != "Exercise" and kind == "POSITIVE":
                boost = 1.7 if day in exercise else 0.6       # the anchor: other habits come with exercise
            if kind == "NEGATIVE" and day.weekday() >= 4:
                boost = 1.5
            if rng.random() < chance * boost:
                if name == "Exercise":
                    exercise.add(day)
                logs.append({"id": f"HLOG-{len(logs) + 1}", "page_id": f"sample-log-{len(logs) + 1}", "title": name,
                             "last_edited": "", "properties": {"Date": _date(day, rng.randint(7, 22), rng.randint(0, 59)),
                                                               "Habit": [name], "Category": [cat], "Value": None}})
    logs.sort(key=lambda r: r["properties"]["Date"]["start"])
    exercise_days = {r["properties"]["Date"]["start"][:10] for r in logs if r["title"] == "Exercise"}
    for k in range(60, 20, -1):                               # check-ins on some days, a while ago
        day = today - dt.timedelta(days=k)
        if rng.random() < 0.55:
            ex = day.isoformat() in exercise_days
            checkins.append({"id": f"DAY-{len(checkins) + 1}", "page_id": f"sample-day-{len(checkins) + 1}",
                             "title": day.isoformat(), "last_edited": "",
                             "properties": {"Date": {"start": day.isoformat(), "end": None},
                                            "Satisfaction": rng.randint(55, 80) if ex else rng.randint(40, 65),
                                            "Morning Energy": rng.randint(55, 85) if ex else rng.randint(45, 75),
                                            "Evening Energy": rng.randint(50, 80) if ex else rng.randint(35, 60),
                                            "Sleep hours": round(rng.uniform(6, 8), 1)}})
    return {"fetched_at": 0, "sample": True, "missing": [], "problems": [],
            "rows": {"Habits": habits, "Habits Log": logs, "Daily Check-In": checkins}}
