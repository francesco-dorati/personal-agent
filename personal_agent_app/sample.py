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


# ── About me ───────────────────────────────────────────────────────────────

def _row(i: int, title: str, **props) -> dict:
    return {"id": f"S-{i}", "page_id": f"sample-about-{i}", "title": title, "last_edited": "",
            "properties": {"Status": "ACTIVE", **props}}


def _page(title: str, content: str) -> dict:
    return {"id": title, "page_id": f"sample-{title}", "title": title, "database": None, "properties": {},
            "content": content.strip(), "truncated": False}


def about_bundle(today: dt.date | None = None) -> dict:
    """An invented person, in the server's format."""
    today = today or dt.date.today()
    soon = dt.date(today.year + (today.month >= 11), (today.month + 1) % 12 + 1, 1)
    later = dt.date(soon.year + (soon.month > 8), (soon.month + 3) % 12 + 1, 28)
    prios = [
        ("Health and energy", "HEALTH", "LONG-TERM", 1, "Sleep, movement and food come before extra work."),
        ("Close friendships", "PERSONAL", "LONG-TERM", 1, "Keep seeing the people who matter, even in busy months."),
        ("Travel", "PERSONAL", "MEDIUM-TERM", 2, "One new country a year; weigh new places over familiar ones."),
        ("Grow fast at work", "PROFESSIONAL", "MEDIUM-TERM", 1, "Pick roles that teach the most, not the safest."),
        ("Ship the portfolio", "PROFESSIONAL", "SHORT-TERM", 2, "Three finished projects anyone can try."),
        ("Finish the degree", "ACADEMIC", "SHORT-TERM", 1, "Thesis submitted by summer."),
        ("Statistics basics", "ACADEMIC", "MEDIUM-TERM", 2, "Enough to read papers without guessing."),
        ("Emergency fund", "FINANCE", "SHORT-TERM", 1, "Six months of expenses before anything else."),
        ("Invest monthly", "FINANCE", "LONG-TERM", 2, "A fixed amount into index funds, automatically."),
    ]
    rows = {
        "Priorities": [_row(i, t, Group=g, Horizon=h, Rank=r, Description=d) for i, (t, g, h, r, d) in enumerate(prios)],
        "Constraints": [
            _row(20, "Exchange semester", Description="Abroad for the semester: plans must work from there",
                 Hardness="HARD", Period={"start": soon.isoformat(), "end": later.isoformat()},
                 **{"Applies to": "Travel, work, anything in person"}),
            _row(21, "Finish a degree", Description="Complete the MSc before starting anything full-time",
                 Hardness="HARD", **{"Applies to": "Job offers, moves", "Break Condition": "A role worth pausing for"}),
            _row(22, "Budget", Description="Spend at most what comes in each month", Hardness="SOFT",
                 **{"Applies to": "Trips, purchases"}),
        ],
        "Preferences": [
            _row(30, "Big cities", Description="Prefers living in large, international cities",
                 Strength="STRONG", **{"Applies to": "Where to live, job locations"}),
            _row(31, "Mornings for deep work", Description="Hard thinking before noon; meetings after",
                 Strength="MEDIUM", **{"Applies to": "Scheduling"}),
            _row(32, "Trains over planes", Description="When the trip is under six hours",
                 Strength="LIGHT", **{"Applies to": "Travel plans"}),
        ],
        "Operating Rules": [
            _row(40, "Propose, don't apply", Description="Changes go to the review queue; nothing is changed without approval."),
            _row(41, "Be direct", Description="Say what you think, with reasons, and flag risks plainly."),
        ],
    }
    pages = {
        "Profile": _page("Profile", """
A short general introduction of who I am.
## Identity
- Alex Rivera, Spanish, born 1999-05-12
- From Valencia; home base in Madrid
- Languages: Spanish (native), English (C1), French (B1)
- Life stage: MSc student, moving toward research work
## Currently
- Living in Lisbon until June
- Thesis on data visualisation: interactive charts for health data
- MSc Computer Science (data focus)
## Direction
### Personal direction
A curious, social life with time for travel and the people close to me.
### Professional direction
Building tools people use every day, with growing ownership.
### Academic direction
Strong enough foundations to read and write research comfortably.
### Financial direction
Independence through earning power, not clever investing.
"""),
        "Personal Direction": _page("Personal Direction", """
What a good life looks like for me.
Life goals:
- a happy, healthy life with close friends
- live in at least three countries
- keep learning languages
Values:
- curiosity over comfort
- honesty, also when it's awkward
- show up for people
"""),
        "Professional Direction": _page("Professional Direction", """
Building tools people use every day, with growing ownership of what gets built.
## Next steps
- finish the portfolio
- a first role in a small product team
## Later
- lead a product area
- mentor others
"""),
        "Academic Direction": _page("Academic Direction", """
Strong foundations, so research papers are a tool rather than a struggle.
Gaps:
- statistics and experiment design
- linear algebra, properly
Plan:
- one course per semester outside the core
  - starting with statistics
"""),
        "Financial Direction": _page("Financial Direction", """
Independence through earning power rather than squeezing returns.
Rules:
- emergency fund first
- invest a fixed amount monthly
- no debt for things that lose value
"""),
    }
    return {"fetched_at": 0, "sample": True, "missing": [], "problems": [], "rows": rows, "pages": pages}
