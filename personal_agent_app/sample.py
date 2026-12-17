"""Invented habit data shaped like the real Habits database: what Habits shows until it uses your data."""
import random
from datetime import date, timedelta

TODAY = date(2026, 12, 17)
START = date(2026, 4, 14)
random.seed(7)

# name, colour, group, kind, target per week, daily chance, last day logged
_SPEC = [
    ("Exercise",             "#8fcf7f", "Health",   "pos", 7, 0.45, date(2026, 12, 12)),
    ("Learn Mandarin",       "#5ec4b6", "Learning", "pos", 7, 0.45, date(2026, 11, 17)),
    ("Read papers",          "#6cb4ee", "Learning", "pos", 2, 0.30, date(2026, 11, 16)),
    ("Independent research", "#6cb4ee", "Learning", "pos", 1, 0.16, date(2026, 11, 15)),
    ("Read book",            "#d6c08f", "Learning", "pos", 4, 0.30, date(2026, 11, 26)),
    ("Journaling",           "#d6c08f", "Self",     "pos", 2, 0.12, date(2026, 12, 1)),
    ("Out with friends",     "#e48ba3", "Social",   "pos", 2, 0.33, TODAY),
    ("Meet new people",      "#e48ba3", "Social",   "pos", 1, 0.20, TODAY),
    ("Outdoor exploration",  "#f0a37a", "Hobbies",  "pos", 1, 0.14, TODAY),
    ("Watch a new movie",    "#e5b85c", "Hobbies",  "pos", 1, 0.17, TODAY),
    ("Drink alcohol",        "#e8776f", "Limits",   "neg", 2, 0.22, TODAY),
    ("Eat out",              "#e8776f", "Limits",   "neg", 2, 0.20, TODAY),
]

DAYS = [START + timedelta(d) for d in range((TODAY - START).days + 1)]
LOG = {}
for name, _, _, kind, per, p, stop in _SPEC:
    LOG[name] = {d for d in DAYS if d < stop and random.random() < p}
LOG["Exercise"] |= {date(2026, 12, 10), date(2026, 12, 11), date(2026, 12, 12)}


def good_count(d):
    return sum(d in LOG[s[0]] for s in _SPEC if s[3] == "pos")


def _share(name, per, days):
    n = sum((TODAY - timedelta(i)) in LOG[name] for i in range(days))
    return n / (per * days / 7)


HABITS = []
for name, color, group, kind, per, _, _ in _SPEC:
    weeks = []
    for w in range(11, -1, -1):
        end = TODAY - timedelta(7 * w)
        n = sum((end - timedelta(i)) in LOG[name] for i in range(7))
        weeks.append(round(min(1.0, n / per), 2))
    month, quarter = _share(name, per, 28), _share(name, per, 84)
    quiet = (TODAY - max(LOG[name])).days if LOG[name] else 999
    if kind == "neg":
        state = "Within limit" if month <= 1 else "Over limit"
    elif quiet > 14:
        state = f"Quiet {quiet}d"
    elif month < 0.5:
        state = "Slipping"
    else:
        state = "On track"
    HABITS.append(dict(name=name, color=color, group=group, kind=kind,
                       target=f"{per}× week" if per < 7 else "daily",
                       weeks=weeks, month=round(min(month, 1.5), 2), quarter=round(min(quarter, 1.5), 2),
                       quiet=quiet, state=state,
                       trend="up" if month > quarter + .1 else "down" if month < quarter - .1 else "flat"))

CALENDAR = [(d.isoformat(), good_count(d)) for d in DAYS]

WEEKDAYS = []
for wd, label in enumerate("Mon Tue Wed Thu Fri Sat Sun".split()):
    ds = [d for d in DAYS if d.weekday() == wd]
    WEEKDAYS.append((label, round(sum(good_count(d) for d in ds) / len(ds), 1)))

EXERCISE_VS = [("Satisfaction", 68, 51), ("Evening energy", 64, 47), ("Morning energy", 71, 63)]

HINTS = [
    dict(tone="red", title="Four went quiet together",
         lead="Mandarin, papers, research and reading",
         body="all stopped between 15 and 26 Nov. In July the same group stalled, and restarting one brought the others back within 10 days."),
    dict(tone="green", title="Exercise is your anchor",
         lead="2.4 other habits on exercise days",
         body="against 0.9 on days without, and satisfaction is 17 points higher. It is the one to protect this week."),
    dict(tone="pink", title="Social is solid",
         lead="Meet new people: 11 weeks in a row",
         body="Out with friends hit its target 4 weeks of 4. Both are due this weekend."),
]

