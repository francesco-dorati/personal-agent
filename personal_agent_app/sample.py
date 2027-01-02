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
                                            "Log Complete": True,
                                            "Satisfaction": rng.randint(55, 80) if ex else rng.randint(40, 65),
                                            "Work Satisfaction": rng.randint(50, 80) if ex else rng.randint(45, 75),
                                            "Morning Energy": rng.randint(55, 85) if ex else rng.randint(45, 75),
                                            "Evening Energy": rng.randint(50, 80) if ex else rng.randint(35, 60),
                                            "Sleep hours": round(rng.uniform(6, 8), 1)}})
    for k in range(12, -1, -1):                               # two weeks of nights, as a watch fills them in
        if k in (9, 4):
            continue
        day, fell, hours, awake = today - dt.timedelta(days=k), rng.uniform(22.8, 25.2), rng.uniform(6.2, 8.3), rng.randint(5, 30)
        checkins.append({"id": f"DAY-{len(checkins) + 1}", "page_id": f"sample-day-{len(checkins) + 1}",
                         "title": day.isoformat(), "last_edited": "",
                         "properties": {"Date": {"start": day.isoformat(), "end": None}, "Log Complete": k not in (0, 1, 6),
                                        "Sleep hours": round(hours, 2),
                                        "Fell asleep": round(fell % 24, 2),
                                        "Wake-up time": round((fell + hours + awake / 60) % 24, 2),
                                        "Deep sleep": rng.randint(45, 80), "REM sleep": rng.randint(75, 120),
                                        "Time awake": awake, "Sleep quality": rng.randint(62, 94),
                                        "HRV": rng.randint(48, 66), "Breathing rate": round(rng.uniform(13, 15), 1),
                                        "Resting heart rate": rng.randint(54, 60)}})
    _day_types(checkins, start, today)
    _screen_time(checkins, logs, today)
    return {"fetched_at": 0, "sample": True, "missing": [], "problems": [],
            "rows": {"Habits": habits, "Habits Log": logs, "Daily Check-In": checkins}}


def _screen_time(checkins: list[dict], logs: list[dict], today: dt.date) -> None:
    """The phone over the last ten weeks, up to yesterday: less of it on days with a book or some exercise."""
    rng = random.Random(5)
    calm = {x["properties"]["Date"]["start"][:10] for x in logs if x["title"] in ("Read", "Exercise", "Hike")}
    apps = [("Pictogram", "Social", 55), ("Shortclips", "Social", 25), ("Chat", "Messages", 32), ("Videos", "Entertainment", 38), ("Browser", "Web", 24),
            ("Puzzle", "Games", 9), ("Notes", "Work & study", 8), ("Flashcards", "Work & study", 7), ("Maps", "Everyday", 6), ("Weather", "Everyday", 2)]
    for r in checkins:
        day = dt.date.fromisoformat(r["title"])
        if not 1 <= (today - day).days <= 70:
            continue
        much = rng.uniform(0.7, 1.15) * (0.7 if r["title"] in calm else 1.15) * (1.25 if day.weekday() >= 5 else 1)
        used = sorted(((round(m * much * rng.uniform(0.5, 1.5)), name, kind) for name, kind, m in apps), reverse=True)
        r["properties"].update({"Screen time": sum(m for m, _, _ in used),
                                "Screen time apps": "\n".join(f"{m}m {name} ({kind})" for m, name, kind in used if m)})


def _day_types(checkins: list[dict], start: dt.date, today: dt.date) -> None:
    """What kind of day each was: first at university, then a job, with holidays in between and at the end."""
    rng = random.Random(11)
    rows = {r["title"]: r for r in checkins}
    for k in range((today - start).days + 1):
        day, back = start + dt.timedelta(days=k), (today - start).days - k
        if 118 <= back <= 135 or 3 <= back <= 7 or back in (45, 46, 47):
            kinds = ["Vacation"]
        elif day.weekday() >= 5:
            kinds = ["Study"] if back > 135 and rng.random() < 0.4 else ["Free"]
        elif back > 135:
            kinds = rng.choice([["Uni"], ["Uni"], ["Uni", "Study"], ["Study"]])
        else:
            kinds = ["Work", "Study"] if rng.random() < 0.12 else ["Work", "Planning"] if back % 9 == 1 else ["Work"]
        if back > 14 and rng.random() < 0.05:
            continue                                          # forgotten now and then
        if day.isoformat() not in rows:
            rows[day.isoformat()] = {"id": f"DAY-{len(checkins) + 1}", "page_id": f"sample-day-{len(checkins) + 1}",
                                     "title": day.isoformat(), "last_edited": "",
                                     "properties": {"Date": {"start": day.isoformat(), "end": None}}}
            checkins.append(rows[day.isoformat()])
        rows[day.isoformat()]["properties"].update({"Day type": kinds, "Log Complete": True})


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


# ── Hobbies ────────────────────────────────────────────────────────────────

def hobbies_bundle(today: dt.date | None = None) -> dict:
    """Invented hobbies, books and films, in the server's format."""
    today = today or dt.date.today()

    def row(i, title, icon=None, **props):
        return {"id": f"SH-{i}", "page_id": f"sample-hobby-{i}", "title": title, "last_edited": "",
                "icon": icon, "properties": props}
    hobbies = [
        row(1, "Running", {"emoji": "🏃"}, Category="PHYSICAL", Status="ACTIVE",
            Habits=["Exercise"]),
        row(2, "Reading", {"notion": "book", "color": "blue"}, Category="INTELLECTUAL", Status="ACTIVE",
            Habits=["Read"]),
        row(3, "Films", {"notion": "movie-camera", "color": "purple"}, Category="INTELLECTUAL", Status="ACTIVE"),
        row(4, "Sailing", {"emoji": "⛵"}, Category="EXPLORATION", Status="INTERESTED", Goals=["Get a sailing licence"]),
        row(6, "Hiking", {"notion": "mountains", "color": "green"}, Category="EXPLORATION", Status="ACTIVE",
            Habits=["Hike"]),
        row(5, "Pottery", None, Category="CREATIVE", Status="PAUSED"),
    ]
    def days_ago(n):
        return {"start": (today - dt.timedelta(days=n)).isoformat()}
    books = [row(10 + i, t, Author=a, Status=s, Verdict=v, Category=c, Pages=p, Language="ENGLISH", **extra)
             for i, (t, a, s, v, c, p, extra) in enumerate([
                 ("The Pragmatic Programmer", "A. Hunt", "Reading", "GOOD", "TECH", 352,
                  {"Current Page": 140, "Started": days_ago(12), "Subjects": ["Programming"]}),
                 ("Sapiens", "Y. N. Harari", "Reading", "GOOD", "HISTORY", 443,
                  {"Current Page": 61, "Started": days_ago(30), "Subjects": ["History", "Anthropology"]}),
                 ("Dune", "F. Herbert", "Finished", "ESSENTIAL", "FICTION", 604,
                  {"Started": days_ago(80), "Finished": days_ago(50), "Subjects": ["Science fiction"]}),
                 ("Thinking, Fast and Slow", "D. Kahneman", "Finished", "GOOD", "PSYCHOLOGY", 499,
                  {"Started": days_ago(420), "Finished": days_ago(390), "Subjects": ["Psychology"]}),
                 ("Ulysses", "J. Joyce", "Abandoned", "MEDIUM", "FICTION", 730, {"Current Page": 120}),
                 ("The Left Hand of Darkness", "U. K. Le Guin", "Want to read", None, "FICTION", 304, {}),
             ])]
    films = [("Spirited Away", 5, 3, 2001, "Hayao Miyazaki", 125), ("Heat", 4, 9, 1995, "Michael Mann", 170),
             ("Amélie", 4.5, 16, 2001, "Jean-Pierre Jeunet", 122), ("Tenet", 3, 24, 2020, "Christopher Nolan", 150),
             ("Parasite", 5, 38, 2019, "Bong Joon Ho", 133), ("Arrival", 4, 51, 2016, "Denis Villeneuve", 116),
             ("The Matrix", 4.5, 70, 1999, "Lana Wachowski", 136)]
    movies = [row(30 + i, t, Rating=r, Year=y, Director=[who], Runtime=mins,
                  **{"Last Watched": {"start": (today - dt.timedelta(days=d)).isoformat()}})
              for i, (t, r, d, y, who, mins) in enumerate(films)]
    def span(first, last):
        return {"start": days_ago(first)["start"], "end": days_ago(last)["start"] if last is not None else None}
    experiences = [
        row(50, "Long weekend in Lisbon", Date=span(9, 6), Type="Travel", City=["Lisbon"], Country=["Portugal"],
            People=["Sam Lee"], With="Mia", Verdict="ESSENTIAL", Highlight="Sunset from the Graça viewpoint"),
        row(51, "Jazz night", Date=span(40, None), Type="Concert", City=["Milan"], Country=["Italy"], Verdict="GOOD")]
    return {"fetched_at": 0, "sample": True, "missing": [], "problems": [],
            "rows": {"Hobbies": hobbies, "Books": books, "Movies": movies, "Experiences": experiences,
                     "Countries": [
                         row(60, "Portugal", Appeal="STRONG", Liked="STRONG", **{"Been There": "VISITED"}),
                         row(61, "Italy", Appeal="MODERATE", Organizations=["Example Lab"], **{"Been There": "LIVED"}),
                         row(63, "Norway", Appeal="STRONG"), row(64, "Canada")],
                     "Cities": [
                         row(65, "Lisbon", Country=["Portugal"], Liked="STRONG", Notes="Light, hills and grilled fish",
                             **{"Been There": "VISITED", "Would Live": "MODERATE"}),
                         row(66, "Porto", Country=["Portugal"], Liked="NEUTRAL", **{"Been There": "VISITED"}),
                         row(67, "Milan", Country=["Italy"], **{"Been There": "LIVED"})],
                     "People": [row(62, "Sam Lee")]}}


# ── Opportunities and Direction ────────────────────────────────────────────

def _rows(prefix: str, today: dt.date, items: list[tuple]) -> list[dict]:
    return [{"id": f"{prefix}-{i}", "page_id": f"sample-{prefix.lower()}-{i}", "title": title, "last_edited": "", "icon": None,
             "properties": props} for i, (title, props) in enumerate(items, 1)]


def network_bundle(today: dt.date | None = None) -> dict:
    """Invented applications, people, organizations and tasks."""
    today = today or dt.date.today()

    def on(days):
        return {"start": (today + dt.timedelta(days=days)).isoformat(), "end": None}
    opps = [
        ("MPhil Design Engineering - Northbridge", {
            "Status": "TO-APPLY", "Category": "MPHIL", "Deadline": on(64), "Apply By": on(16), "Start Date": on(250), "Fit": "HIGH", "Priority": "FIRST", "Difficulty": "MEDIUM",
            "Organizations": ["Northbridge University"], "Country": ["Norway"], "Notes": "Rolling, two referees",
            "Open Questions": ["Study more or start working"]}),
        ("PhD Soft Robotics - Lakeside", {"Status": "TO-APPLY", "Category": "PHD", "Priority": "SECOND", "Deadline": on(96), "Start Date": on(270),
                                          "Organizations": ["Lakeside Institute"], "Country": ["Canada"]}),
        ("MPhil Interaction - Harbour College", {"Status": "WATCHING", "Category": "MPHIL", "Deadline": on(150),
                                                 "Organizations": ["Harbour College"], "Country": ["Portugal"]}),
        ("Research assistant - Example Lab", {"Status": "INTERVIEWING", "Category": "RESEARCH-ASSISTANT", "Applied On": on(-20),
                                              "Organizations": ["Example Lab"], "Country": ["Italy"], "People": ["Sam Lee"]}),
        ("Graduate programme - Fernway", {"Status": "WATCHING", "Category": "JOB", "Deadline": on(-6), "Organizations": ["Fernway"]}),
        *[(f"Internship {i}", {"Status": "REJECTED", "Category": "INTERNSHIP", "Applied On": on(-200 - i), "Channel": way, "Ended At": end})
          for i, (way, end) in enumerate([("PORTAL", "NO-REPLY"), ("PORTAL", "CV"), ("PORTAL", "NO-REPLY"), ("COLD-EMAIL", "NO-REPLY"),
                                          ("REFERRAL", "HR-INTERVIEW")], 1)]]
    letters = [("Prof. Leoni for MPhil Design Engineering - Northbridge", {
        "Person": ["Prof. Leoni"], "Opportunity": ["MPhil Design Engineering - Northbridge"], "Status": "REQUESTED"})]
    supervisors = [
        ("Prof. Ada Moss", {"Status": "CONTACTED", "Department": "Design", "Lab": "Touch Lab", "Match": "HIGH", "Difficulty": "HARD", "Takes MPhils": "YES", "Priority": "FIRST", "Works On": "Soft grippers, touch", "Why": "Her gripper paper starts where my project stopped: the same task, with touch.",
                            "Openings": "Two places from September", "Notes": "Wants the transcript in the first email. Answers in a week or two", "Last Contact": on(-30), "Website": "https://example.org/moss", "E-Mail": "ada@example.org",
                            "Organization": ["Northbridge University"], "Opportunities": ["MPhil Design Engineering - Northbridge"]}),
        ("Tom Reed", {"Status": "FOUND", "Match": "MEDIUM", "Difficulty": "EASY", "Takes MPhils": "ASK", "Works On": "Walking robots", "Organization": ["Lakeside Institute"], "Opportunities": ["PhD Soft Robotics - Lakeside"]}),
        ("Ines Vidal", {"Status": "REPLIED", "Works On": "Materials that change shape", "Last Contact": on(-3), "Organization": ["Lakeside Institute"],
                        "Opportunities": ["PhD Soft Robotics - Lakeside"]}),
        ("Noor Lind", {"Student Of": ["Prof. Ada Moss"], "Role": "MPhil since 2025", "Works On": "Sensors on soft fingers", "Status": "CONTACTED", "Last Contact": on(-25), "E-Mail": "noor@example.org",
                       "Notes": "Asked how often they meet, and if MPhils get their own project"}),
        ("Ben Okoro", {"Student Of": ["Prof. Ada Moss"], "Role": "PhD, 3rd year", "Works On": "Grasping", "Status": "REPLIED", "Last Contact": on(-6), "Notes": "Meets her every week. Says to send the transcript at once"})]
    papers = [
        ("A gripper that feels what it holds", {"Supervisor": ["Prof. Ada Moss"], "Link": "https://example.org/gripper", "Direction": "ROBOT-LEARNING", "Cool": 5, "Would Do It": 4, "My Reaction": "I'd build this tomorrow",
            "In Simple Words": "Robots crush soft things because they can't feel them. A thin skin of sensors tells the hand when to stop.", "Daily Work": "Collecting grasps on a real hand, training small networks, a lot of broken sensors."}),
        ("Which touch matters", {"Supervisor": ["Prof. Ada Moss"], "Direction": "UNDERSTAND", "Cool": 2, "Would Do It": 1, "My Reaction": "Boring",
            "In Simple Words": "Which of the hundred sensors does the robot really use? They switch them off one at a time.", "Daily Work": "Running the same test many times and reading plots."}),
        ("Walking on sand", {"Supervisor": ["Tom Reed"], "Direction": "ROBOT-LEARNING", "In Simple Words": "Legs that work on a floor sink in sand. The robot imagines the ground before each step.", "Daily Work": "Simulation most days, one day a week outside."})]
    todo = [("Ask the referees", {"Status": "OPEN", "Due": on(4), "Opportunities": ["MPhil Design Engineering - Northbridge"]}),
            ("Write the statement", {"Status": "OPEN", "Due": on(12), "Opportunities": ["MPhil Design Engineering - Northbridge"]}),
            ("Get the transcripts", {"Status": "DONE", "Opportunities": ["MPhil Design Engineering - Northbridge"]}),
            ("Thank Mia for the introduction", {"Status": "OPEN", "Due": on(-2), "People": ["Mia Novak"]})]
    people = [("Sam Lee", {"Title": "Researcher", "Organization": ["Example Lab"], "Last Contact": on(-12), "Familiarity": "Call", "Relationship": "Technical", "Referee": "TO-ASK", "Referee Rank": "BACKUP"}),
              ("Mia Novak", {"Title": "Designer", "Organization": ["Fernway"], "Last Contact": on(-140), "Familiarity": "In-Person"}),
              ("Prof. Leoni", {"Relationship": "Academic", "Referee": "AGREED", "Referee Rank": "FIRST", "Last Contact": on(-30), "Familiarity": "Collaborated"})]
    orgs = [("Northbridge University", {"Category": "UNIVERSITY", "Relationship": "TARGET", "Country": ["Norway"]}),
            ("Lakeside Institute", {"Category": "INSTITUTE", "Relationship": "TARGET", "Country": ["Canada"]}),
            ("Harbour College", {"Category": "UNIVERSITY", "Relationship": "TARGET", "Country": ["Portugal"]}),
            ("Example Lab", {"Category": "INSTITUTE", "Relationship": "CONTACTED", "Country": ["Italy"]}),
            ("Fernway", {"Category": "COMPANY", "Relationship": "TARGET"})]
    talks = [("First interview - Example Lab", {"Date": on(-12), "People": ["Sam Lee"], "Type": "INTERVIEW"})]
    return {"fetched_at": 0, "sample": True, "missing": [], "problems": [], "rows": {
        "Opportunities": _rows("OPP", today, opps), "Commitments": _rows("COM", today, todo), "Reference Letters": _rows("REF", today, letters), "Supervisors": _rows("SUP", today, supervisors), "Papers": _rows("PAPER", today, papers), "People": _rows("PER", today, people),
        "Organizations": _rows("ORG", today, orgs), "Interactions": _rows("INT", today, talks)}}


SUPERVISOR_TEXT = """## What the group does
Hands that feel what they hold. Six people, half of them build and half of them train.
## A normal week
One meeting on Monday, then the workshop."""


def network_texts() -> dict:
    """What the first application's page in Notion could say."""
    return {"sample-opp-1": {"edited": "", "text": """Topic: Soft materials and grippers
Tuition Fees: none
Dates:
- Round 1: 14 Feb 2030
- Round 2: 20 May 2030
Requirements [here](https://example.org/admission):
- [x] A bachelor's degree
- [ ] English certificate
Documents:
- [x] Transcripts
- [ ] Research plan [tips](https://example.org/tips)
- [ ] Two referees
## People to contact
- [x] [Sam Lee](https://www.notion.so/sample-per-1): knows the group
- [ ] The head of the workshop
## Why
Small group ([who they are](https://example.org/people)), and the workshop is open to students. [Mia Novak](https://www.notion.so/sample-per-2) liked it there.
"""}}


def direction_bundle(today: dt.date | None = None) -> dict:
    """Invented decisions, goals and areas."""
    today = today or dt.date.today()

    def on(days):
        return {"start": (today + dt.timedelta(days=days)).isoformat(), "end": None}
    questions = [
        ("Study more or start working", {"Kind": "DECISION", "Status": "OPEN", "Decide By": on(9), "Options": "an MPhil abroad, a job, a year off",
                                         "Summary": "What comes after the internship", "Current Leaning": "An MPhil, if it's funded",
                                         "Depends On": ["Which city to live in"]}),
        ("Which city to live in", {"Kind": "EXPLORATION", "Status": "EXPLORING", "Options": "by the sea or a big city",
                                   "Depends On": ["Study more or start working"]}),
        ("Which topic for the thesis", {"Kind": "DECISION", "Status": "RESOLVED", "Resolution": "Soft grippers", "Resolved On": on(-60),
                                        "Revisit if": "The lab closes"})]
    goals = [("Finish the thesis", {"Status": "ACTIVE", "Progress": "ON-TRACK", "Target Date": on(-8), "Review Frequency": "monthly",
                                    "Last Reviewed": on(-20), "Success Criteria": "Submitted, with the prototype working"}),
             ("Spanish B2", {"Status": "ACTIVE", "Progress": "ON-TRACK", "Target Date": on(120), "Review Frequency": "monthly",
                             "Last Reviewed": on(-5), "Habit": ["Learn Spanish"]}),
             ("Sailing licence", {"Status": "NOT-STARTED"})]
    areas = [("Internship", {"Status": "ACTIVE", "Period": {"start": on(-80)["start"], "end": on(95)["start"]}}),
             ("Master's degree", {"Status": "ACTIVE", "Period": {"start": on(-400)["start"], "end": on(210)["start"]}})]
    return {"fetched_at": 0, "sample": True, "missing": [], "problems": [], "rows": {
        "Open Questions": _rows("QUEST", today, questions), "Goals": _rows("GOAL", today, goals), "Areas": _rows("AREA", today, areas)}}


# ── To review ──────────────────────────────────────────────────────────────

def review_bundle(today: dt.date | None = None) -> dict:
    """An invented Assistant Queue: one batch of three changes waiting."""
    today = today or dt.date.today()
    batch = f"B-{today:%Y%m%d}-0930-a1b2"
    reason = 'What changes: Adds the two courses you picked and moves the thesis to July\nUser: "add the two courses I picked and move the thesis deadline" (call this morning)'

    def row(n, title, op):
        return {"id": f"AQ-{n}", "page_id": f"sample-aq-{n}", "title": title, "last_edited": "",
                "properties": {"Status": "PENDING", "Operation": op, "Batch ID": batch, "Proposed By": "claude",
                               "Reason / Evidence": reason}}
    pending = [row(41, "Create University Courses: Statistical Learning", "CREATE"),
               row(42, "Create University Courses: Data Visualisation", "CREATE"),
               row(43, "Update Goals: Finish the thesis", "UPDATE")]
    text = f"""Assistant Queue: 3 item(s) PENDING

#41 · PENDING · Create University Courses: Statistical Learning  [collection; batch {batch}; by claude]
      Name: Statistical Learning
      Credits: 6
      Semester: Spring
      Status: PLANNED
      Body: 2 line(s)
        | ## Why
        | Fills the statistics gap from the academic direction.

#42 · PENDING · Create University Courses: Data Visualisation  [collection; batch {batch}; by claude]
      Name: Data Visualisation
      Credits: 5
      Semester: Spring
      Status: PLANNED

#43 · PENDING · Update Goals: Finish the thesis  [context; batch {batch}; by claude]
      Target Date: 2027-06-30 → 2027-07-15
      ⚠ needs the user's explicit confirmation: changes Target Date
"""
    return {"fetched_at": 0, "sample": True, "missing": [], "problems": [],
            "rows": {"pending": pending, "done": []}, "texts": {"queue": text}}


def changes() -> dict:
    """The same changes, each as the page it's about."""
    def prop(name, value, before="", type_="rich_text"):
        return {"name": name, "type": type_, "value": value, "before": before, "changed": value != before, "edited": False}

    def new(n, title, credits, text=""):
        return {"edited": "", "page": {"n": n, "op": "CREATE", "database": "University Courses", "title": title, "properties": [
            prop("Credits", credits), prop("Semester", "Spring"), prop("Status", "PLANNED")], "text_before": "", "text_after": text, "warnings": []}}
    return {"41": new(41, "Statistical Learning", "6", "## Why\nFills the statistics gap from the academic direction."), "42": new(42, "Data Visualisation", "5"),
            "43": {"edited": "", "page": {"n": 43, "op": "UPDATE", "database": "Goals", "title": "Finish the thesis", "properties": [
                prop("Status", "ACTIVE", "ACTIVE"), prop("Target Date", "2027-07-15", "2027-06-30")],
                "text_before": "## Steps\n- [x] Choose the topic\n- [ ] First draft by the end of March\n- [ ] Ask Sam for the old data",
                "text_after": "## Steps\n- [x] Choose the topic\n- [ ] First draft (April)\n- [ ] Book the defence",
                "warnings": ["needs the user's explicit confirmation: changes Target Date"]}}}


# ── Suggestions ────────────────────────────────────────────────────────────

def watchlist() -> dict:
    """Real films, shaped as the server's movie_watchlist returns them."""
    def film(title, year, director, genres, runtime, overview, **extra):
        return {"title": title, "year": year, "directors": [director] if director else [], "genres": genres,
                "runtime": runtime, "overview": overview, "poster": "", "link": "", **extra}
    return {
        "films": [film("Perfect Days", 2023, "Wim Wenders", ["Drama"], 124,
                           "A Tokyo toilet cleaner finds quiet joy in his routines.", added="2026-11-02"),
                      film("Stalker", 1979, "Andrei Tarkovsky", ["Drama", "Science Fiction"], 162,
                           "A guide leads two men through the Zone.", added="2026-09-14")],
        "size": 2}


def book_suggestions() -> dict:
    """Real books, shaped as the server's book_suggestions returns them."""
    def book(key, title, author, year, pages, why, rating=None):
        return {"key": key, "title": title, "authors": [author], "year": year, "pages": pages, "cover": "",
                "link": "", "subjects": [], "rating": rating, "ratings": 100, "why": [why]}
    return {"rows": [
        {"title": "Up next on your shelf", "kind": "shelf",
         "books": [{**book("sample-hobby-15", "The Left Hand of Darkness", "U. K. Le Guin", None, 304,
                           "On your Want to read shelf"), "isbn": ""}]},
        {"title": "More by authors you love", "kind": "authors",
         "books": [book("/works/S1", "Children of Dune", "Frank Herbert", 1976, 444, "You rated Dune Essential", 4.0),
                   book("/works/S2", "The Dosadi Experiment", "Frank Herbert", 1977, 320, "You rated Dune Essential",
                        3.9)]},
        {"title": "Well-loved in your subjects", "kind": "subjects",
         "books": [book("/works/S3", "Foundation", "Isaac Asimov", 1951, 255,
                        "Science fiction and space, like Dune", 4.2)]}], "note": ""}
