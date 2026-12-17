"""Mock data for the sketch.

Everything here is made up (the repo is public). The next step replaces this
module with a client that calls the MCP server's tools over HTTP (overview,
agenda, queue, find, person, habits_status) and returns the same shapes.
"""
from __future__ import annotations

AGENDA = [
    ("09:30", "Standup with the lab team", "work"),
    ("11:00", "Experiment run #14 review", "work"),
    ("14:00", "Call with a mentor", "people"),
    ("18:30", "Climbing gym", "hobbies"),
]

COMMITMENTS = [
    ("Send weekly update to supervisor", "today", False),
    ("Reply to the PhD lead", "tomorrow", False),
    ("Book flights for spring trip", "Fri", False),
    ("Push dataset fix", "done", True),
]

QUEUE = [
    {
        "id": "Q-41", "op": "CREATE", "db": "Commitments", "title": "Reply to the PhD lead",
        "status": "PENDING", "source": "assistant",
        "props": {"Name": "Reply to the PhD lead", "Due": "2026-11-20", "Area": "Job search", "Status": "OPEN"},
        "body": "- [ ] confirm start date\n- [ ] ask about funding",
    },
    {
        "id": "Q-42", "op": "UPDATE", "db": "Areas", "title": "Internship · weekly log",
        "status": "PENDING", "source": "assistant",
        "props": {"Area": "Internship", "Week": "2026-11-16 → 2026-11-22"},
        "body": "Ran ablations on the energy-aware policy; sim-to-real gap narrowed.",
    },
    {
        "id": "Q-43", "op": "CREATE", "db": "Interactions", "title": "Coffee with Alex",
        "status": "PENDING", "source": "me",
        "props": {"Person": "Alex Rivera", "Date": "2026-11-18", "Type": "In person"},
        "body": "Talked about the robotics meetup and a possible collab.",
    },
    {
        "id": "Q-44", "op": "SET-INACTIVE", "db": "Goals", "title": "Learn Rust basics",
        "status": "PENDING", "source": "assistant",
        "props": {"Goal": "Learn Rust basics", "State": "INACTIVE"},
        "body": "",
    },
]

AREAS = [
    {
        "name": "Internship", "icon": "</>", "status": "active",
        "context": "Research internship on humanoid control. Focus: energy-aware policies.",
        "log": [("W46", "Set up the real-robot eval loop."), ("W47", "Ablations on reward terms.")],
        "open": ["Write mid-term report", "Prepare lab demo"],
    },
    {
        "name": "Startup", "icon": "{ }", "status": "active",
        "context": "Early-stage robotics startup. Role: AI researcher.",
        "log": [("W46", "Perception benchmark draft."), ("W47", "Investor demo prep.")],
        "open": ["Clean up grasping repo"],
    },
    {
        "name": "Thesis", "icon": "§", "status": "planning",
        "context": "MSc thesis topic still open; two candidate directions.",
        "log": [("W45", "Shortlisted two topics.")],
        "open": ["Email possible supervisor"],
    },
    {
        "name": "Job search", "icon": "->", "status": "active",
        "context": "Research positions for next year.",
        "log": [("W47", "One lead moving forward.")],
        "open": ["Reply to the PhD lead", "Update CV"],
    },
]

HOBBIES = [
    ("Climbing", "2x / week", "Last session: Tue · project: blue 6b", "peach"),
    ("Chinese", "15 min / day", "HSK 2 deck · 340 cards", "rose"),
    ("Reading", "1 book / month", "Now: a sci-fi novel, 62%", "azure"),
    ("Photography", "Weekends", "Film roll #7 to develop", "teal"),
]

PEOPLE = [
    ("Alex Rivera", "friend", "yesterday", "invite to meetup"),
    ("Dr. Chen", "PhD lead", "5 days ago", "reply about start date"),
    ("Marta", "family", "2 weeks ago", "call this weekend"),
    ("Sam Okafor", "colleague", "today", "—"),
    ("Giulia", "friend", "1 month ago", "catch up"),
]

# last 14 days, oldest first; 1 = done
HABITS = [
    ("workout", [1, 0, 1, 1, 0, 1, 1, 1, 0, 1, 1, 0, 1, 1]),
    ("reading", [1, 1, 1, 0, 1, 1, 1, 1, 1, 0, 1, 1, 1, 1]),
    ("chinese", [0, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 1, 1, 0]),
    ("no phone in bed", [0, 0, 1, 0, 1, 1, 0, 0, 1, 1, 0, 1, 1, 1]),
]

AGENT_CHAT = [
    ("agent", "Evening. 3 meetings done today, 1 commitment due tomorrow."),
    ("agent", "You haven't logged a workout since Sunday. Did you go today?"),
    ("me", "not yet, going tomorrow morning"),
    ("agent", "Noted. I'll ask again tomorrow at 12:00. Want me to queue a reminder?"),
]

# ── About me ────────────────────────────────────────────────────────────────
# Same shape as the Notion "Context" section: Profile page, the four Direction
# pages, and the Priorities, Constraints, Preferences and Operating Rules
# databases. Made-up person.
PROFILE = {
    "name": "Alex Rivera",
    "tagline": "MSc student moving toward research work",
    "chips": [  # icon key, text: the "right now" facts shown as chips
        ("location", "Zurich until June"),
        ("lab", "Research intern, robotics lab"),
        ("study", "MSc Computer Science (AI)"),
    ],
    "identity": [
        ("From", "Porto, Portugal"),
        ("Home base", "Lisbon"),
        ("Born", "2002"),
        ("Life stage", "Finishing an MSc, starting to do research"),
    ],
    "languages": [("Portuguese", "native"), ("English", "C1"), ("Spanish", "B2")],
    "now": [
        ("location", "Living in Zurich", "until June"),
        ("lab", "Research intern at a robotics lab", "legged robots and learning"),
        ("study", "MSc in Computer Science", "AI track, second year"),
    ],
}

DIRECTIONS = [
    {"name": "Personal", "color": "rose", "icon": "heart",
     "summary": "A happy, curious and independent life: travel, new people, family "
                "and friends close, and not taking it all too seriously.",
     "sections": [
         ("Life goals", ["A happy, fulfilling life", "A career that feeds curiosity and ambition",
                         "Enough money to be free and independent", "Travel, explore, meet people"]),
         ("Values", ["Try things, even if they might hurt", "Stay humble, never settle",
                     "People matter: friends, family", "Take care of body and mind", "Have fun"]),
     ]},
    {"name": "Professional", "color": "teal", "icon": "work",
     "summary": "Deep technical skill in AI for real-world problems, owning more of the "
                "research direction over time.",
     "sections": [
         ("Focus now", ["Robotics and embodied AI", "Open to better directions"]),
         ("Prefers", ["Research-heavy roles in strong labs", "Technical depth over management"]),
         ("Long term", ["Build technology that improves people's lives"]),
     ]},
    {"name": "Academic", "color": "azure", "icon": "study",
     "summary": "Close the gaps in statistics and ML basics, then a research master's "
                "or PhD abroad.",
     "sections": [
         ("Gaps to close", ["Statistics for ML", "Loss functions and the basics"]),
         ("Next step", ["Research master's, September start", "Big city, outside Europe",
                        "PhD and industry both kept open"]),
     ]},
    {"name": "Financial", "color": "green", "icon": "money",
     "summary": "Independence built on earning power, not on squeezing a small portfolio.",
     "sections": [
         ("Direction", ["Cover my own living costs", "Keep part of savings for experiences"]),
         ("Rules", ["Contributions beat stock picking", "No timing, no leverage",
                    "Check quarterly, not daily"]),
     ]},
]

PRIORITIES = [
    # group, rank, title, horizon, description
    ("Health", 1, "Health and energy", "long",
     "Protect exercise and mental health when planning workload."),
    ("Personal", 1, "Travel and living abroad", "long",
     "Give real weight to new places when choosing what to do next."),
    ("Personal", 2, "People", "long",
     "Meet people from other countries; stay close to family and friends."),
    ("Professional", 1, "Maximize growth", "medium",
     "For the next few years, pick what grows the career most."),
    ("Professional", 2, "Deep technical skill", "long",
     "Depth in ML, RL and perception, applied to robots for now."),
    ("Professional", 3, "Research ownership", "medium",
     "Prefer roles where I shape the research, not only run it."),
    ("Academic", 1, "Strong foundations", "long",
     "Real understanding of maths and ML over just passing exams."),
    ("Academic", 2, "Research output", "short",
     "First-author papers at main venues."),
    ("Finance", 1, "Financial independence", "long",
     "Weigh lasting independence when choosing jobs, spending and saving."),
    ("Finance", 2, "Skills over pay", "medium",
     "Prefer higher future earning power over higher pay now."),
]

CONSTRAINTS = [
    {"title": "Internship", "text": "Be in Zurich and at the lab for the whole internship",
     "hardness": "Hard", "start": "2027-01-01", "end": "2027-06-30", "unless": "",
     "applies": "Any plan that needs my time or presence"},
    {"title": "Finish a degree", "text": "Complete a master's or a PhD",
     "hardness": "Hard", "start": "", "end": "",
     "unless": "Something else opens as many doors (a startup that works, a top lab job)",
     "applies": "Opportunities and life direction"},
]

PREFERENCES = [
    # title, description, strength, applies to
    ("Big international cities", "Favour living in large, well-connected cities, ideally in Asia.",
     "Strong", "Study, work and moving choices"),
]

RULES = [
    ("Be proactive", "Check in on habits, people and deadlines without waiting to be asked."),
    ("Monthly cleanup", "Once a month, merge things that repeat and split pages that got too long."),
]
