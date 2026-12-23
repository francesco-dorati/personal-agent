"""The pages still to build, as templates: which blocks, in what order, what each shows and from
which database. `pages/template.py` draws them. When a page is built for real, its entry goes.

A block is (title, shape, what it shows, where the data comes from, columns out of 12). "new: …"
as the source means Notion doesn't hold it yet."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Block:
    title: str
    shape: str          # how it's drawn: see SHAPES in pages/template.py
    text: str
    source: str
    cols: int = 6


@dataclass(frozen=True)
class Page:
    question: str                       # what the page answers
    ask: tuple[str, ...]                # what its assistant box is good for
    blocks: tuple[Block, ...] = ()


DIRECTION = Page(
    "Where am I going?",
    ("Help me think this decision through", "Which goal needs me most this month?"),
    (Block("Decisions to make", "options", "Each open question with its options side by side, which way you lean, "
           "and by when. The ones close to their date come first.", "Open Questions", 12),
     Block("Goals on the road", "roadmap", "Every goal on one line of time, up to its target date: on track, late, or "
           "past its date and waiting for you to close it.", "Goals", 8),
     Block("What waits on what", "graph", "Which decision has to come before which.", "Open Questions", 4),
     Block("Is my time going where I say?", "balance", "Each priority, with how many goals, areas and habits work "
           "towards it. An empty bar is a priority nothing is working on.", "Priorities + Goals + Areas", 7),
     Block("Already decided", "list", "Past decisions, why, and what would make you look at them again.",
           "Open Questions (resolved)", 5)))

WORK = Page(
    "How is my job going?",
    ("Write my weekly log from this week", "What did we decide about the direction, and why?"),
    (Block("Where I am", "progress", "Week by week from the first day to the last, with today marked.", "The area's Period", 12),
     Block("This week", "checks", "Tasks, meetings and what you planned, to tick off here.", "Commitments + Interactions", 5),
     Block("Week by week", "log", "One line a week with what happened. Open one for the whole log.", "Area Logs", 7),
     Block("The project", "gantt", "Its phases on a timeline: what's done, what's running, what's left.", "new: phases", 8),
     Block("Its goal", "ring", "The result you want from this job, and how far it is.", "Goals", 4),
     Block("Results", "line", "The numbers that matter in the project, over time: whichever you choose to record.",
           "new: results", 6),
     Block("Turning points", "timeline", "When the direction changed, and why.", "Area Logs + Open Questions", 6),
     Block("Who I work with", "people", "Your team, and when you last met each of them.", "People + Interactions", 6),
     Block("What I'm learning", "tags", "Skills from your logs, ready for a CV.", "Area Logs (Skills)", 6)))

NETWORK = Page(
    "Who do I know, and where?",
    ("Who could introduce me to someone in that lab?", "Write a follow-up to the last person I met"),
    (Block("Keep in touch", "checks", "Who to write to: you owe them something, or it's been a long time.",
           "People + Interactions + Commitments", 5),
     Block("The map", "graph", "People around the organizations they belong to. Click one to see how you met and what "
           "came out of it.", "People + Organizations", 7),
     Block("Organizations", "columns", "Where you've worked, where you applied, and where you'd like to be.",
           "Organizations + Opportunities", 7),
     Block("Where they are", "flags", "Your people and organizations by country, linked to Places.",
           "Organizations + Countries", 5),
     Block("Meetings and messages", "timeline", "Calls, interviews and events, and what each one led to.",
           "Interactions", 12)))

# ── Areas: one frame for all of them, and a slot that changes with the kind of area ──

AREAS = Page("What am I taking care of?",
             ("How is this area going?", "What did I leave behind here?"))
AREA_TOP = (
    Block("How it's going", "stats", "Active or paused, since when and until when, and when to review it.", "Areas", 4),
    Block("Next steps", "checks", "Its open tasks, the late ones first.", "Commitments", 4),
    Block("Goals and questions", "list", "What it's for, and what's still undecided.", "Goals + Open Questions", 4))
AREA_BOTTOM = (
    Block("What happened", "timeline", "Its logs, meetings and conversations in one line of time.",
          "Area Logs + Interactions + Conversations", 8),
    Block("Who's in it", "people", "The people of this area.", "People", 4))


@dataclass(frozen=True)
class Kind:
    key: str
    label: str
    icon: str           # lucide icon name
    when: str           # which areas get it
    blocks: tuple[Block, ...]


KINDS = (
    Kind("health", "Health", "heart-pulse", "Domain is Health", (
        Block("Moving", "bars", "Workouts a week against your target.", "Habits Log", 4),
        Block("Sleep and energy", "line", "Sleep, morning and evening energy, together.", "Daily Check-In", 4),
        Block("Eating out", "limit", "Times a week, against your limit.", "Habits Log", 4))),
    Kind("finance", "Finances", "wallet", "Domain is Finance", (
        Block("Where the money is", "ring", "Investments and cash pots, by share.", "new: balances", 4),
        Block("Over time", "line", "What you have, month by month.", "new: balances", 4),
        Block("This month", "limit", "Spent against what you planned.", "new: monthly expenses (the page exists, empty)", 4))),
    Kind("study", "Study", "graduation-cap", "Domain is Academic, with courses", (
        Block("Credits", "ring", "Done, planned and still missing.", "University Courses", 4),
        Block("Grades", "bars", "Each exam, and your average.", "University Courses", 4),
        Block("Exams ahead", "roadmap", "By date and semester.", "University Courses", 4))),
    Kind("applications", "Applications", "send", "Domain is Academic, with opportunities", (
        Block("Deadlines", "roadmap", "Everything you want to apply to, in order of deadline.", "Opportunities", 7),
        Block("Where each one is", "columns", "Watching, to apply, applied, interview, offer.", "Opportunities", 5),
        Block("What came back", "balance", "Closed ones in short: replies, interviews, offers, and by country.",
              "Opportunities", 12))),
    Kind("project", "Project", "rocket", "Domain is Career, not the current job", (
        Block("Milestones", "gantt", "What's next, and what it needs.", "Goals + Commitments", 7),
        Block("Activity", "bars", "How much is going on, month by month.", "Interactions + Area Logs", 5))),
    Kind("other", "Any other area", "shapes", "Nothing more specific fits", (
        Block("Activity", "bars", "Logs, tasks and meetings, month by month: it works for an area you add tomorrow.",
              "Everything linked to it", 7),
        Block("Its habits", "heat", "The habits linked to it, day by day.", "Habits Log", 5))),
)

PAGES = {"direction": DIRECTION, "areas": AREAS, "work": WORK, "network": NETWORK}
