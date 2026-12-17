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
    "identity": [
        ("From", "Porto, Portugal · home base in Lisbon"),
        ("Languages", "Portuguese (native) · English (C1) · Spanish (B2)"),
        ("Life stage", "Finishing an MSc, starting to do research"),
    ],
    "now": [
        "Living in Zurich until June",
        "Research intern at a robotics lab: legged robots and learning",
        "MSc in Computer Science (AI track)",
    ],
}

DIRECTIONS = [
    ("Personal", "rose",
     "A happy, curious and independent life: travel, new people, staying close to "
     "family and friends, and not taking it all too seriously."),
    ("Professional", "teal",
     "Deep technical skill in AI for real-world problems, owning more of the "
     "research direction over time. Robotics for now, open to better directions."),
    ("Academic", "azure",
     "Close the gaps in statistics and ML basics. Next step after the internship: "
     "a research master's or PhD abroad, start in September."),
    ("Financial", "green",
     "Independence built on earning power, not on squeezing a small portfolio. "
     "Part of the savings is kept for experiences that matter."),
]

PRIORITIES = [
    # group, rank, title, horizon, description
    ("Health", 1, "Health and energy", "long-term",
     "Protect exercise and mental health when planning workload."),
    ("Personal", 1, "Travel and living abroad", "long-term",
     "Give real weight to new places when choosing what to do next."),
    ("Personal", 2, "People", "long-term",
     "Meet people from other countries; stay close to family and friends."),
    ("Professional", 1, "Maximize growth", "medium-term",
     "For the next few years, pick what grows the career most."),
    ("Professional", 2, "Deep technical skill", "long-term",
     "Depth in ML, RL and perception, applied to robots for now."),
    ("Professional", 3, "Research ownership", "medium-term",
     "Prefer roles where I shape the research, not only run it."),
    ("Academic", 1, "Strong foundations", "long-term",
     "Real understanding of maths and ML over just passing exams."),
    ("Academic", 2, "Research output", "short-term",
     "First-author papers at main venues."),
    ("Finance", 1, "Financial independence", "long-term",
     "Weigh lasting independence when choosing jobs, spending and saving."),
    ("Finance", 2, "Skills over pay", "medium-term",
     "Prefer higher future earning power over higher pay now."),
]

CONSTRAINTS = [
    # title, description, hardness, period, unless
    ("Internship", "Be in Zurich and at the lab for the whole internship",
     "Hard", "Jan → Jun", ""),
    ("Finish a degree", "Complete a master's or a PhD",
     "Hard", "", "Something else opens as many doors (a startup that works, a top lab job)"),
]

PREFERENCES = [
    # title, description, strength
    ("Big international cities", "Favour living in large, well-connected cities, ideally in Asia.", "Strong"),
]

RULES = [
    ("Be proactive", "Check in on habits, people and deadlines without waiting to be asked."),
    ("Monthly cleanup", "Once a month, merge things that repeat and split pages that got too long."),
]
