"""The agent guide (AGENT.md) with this installation's settings filled in.

Served by the MCP server as a tool, a prompt and a resource, so any client
that installs the server also gets the rules, with nothing to paste.
"""
from __future__ import annotations

from .config import REPO_ROOT, Settings

GUIDE_FILE = REPO_ROOT / "AGENT.md"


def _shape() -> str:
    from .page_shape import DATES, RULES, SHAPE        # (here: it needs the rest of the package)
    return f"""

## The page of an opportunity

One shape for all of them; `propose` refuses a text that doesn't have it.
{RULES}
To change a page, read it with `get` and send all of it, with your change, under a first line
`Replaces the page.`: text added at the end would be outside its section. A new one also needs
Category, Status and Organizations, and with Status TO-APPLY also Priority, Fit, Difficulty, Link
and Notes (the note is one short line: it shows on the card). Facts come from the official site,
for this year's intake.

{DATES}

```
{SHAPE}
```

## Reference letters

- Who can write one is in **People › Referee**: TO-ASK, ASKED, AGREED or DECLINED; empty for everyone else. A professor or a
  researcher has Relationship Academic: many universities want academic referees.
- Who to write to first is in **People › Referee Rank**: FIRST, SECOND (if a FIRST says no, or for one more letter), BACKUP (only
  if there's nobody else), empty when not decided. It's the user's choice: suggest it, don't change one they set.
- **Reference Letters** has one row per person and application (Person, Opportunity, Status, Name "Ada Moss for MPhil Robotics"):
  TO-SEND chosen, REQUESTED asked for this one, SENT sent, DROPPED not used any more. Only the user knows that someone
  agreed or that a letter was sent: never guess it from an email that only asks.
- How many an application needs is in its page, under Documents (`- [ ] 2 referees`), and in its Notes when they have to be academic
  ("2 academic referees"). The app reads it from there and shows what's still to find.
(Without these in Notion, skip this part.)

## Possible supervisors

- Professors and labs the user could work with are in **Supervisors**, one row each, linked to every application they're for
  (Opportunities). They are not People: People is for those the user really knows. Search Supervisors before adding one: the same
  professor for a second application is the same row with one more link.
- Works On: their topics in a few words. Why: one or two lines, what of theirs fits the user's work (a paper, a project), never
  general praise. Openings: what they say about places, with the year. Only what their own site says: no guesses.
- Department: its short name (CSE, ECE), the main one first. Lab: its name. Match: how close their topics are to what the user wants (HIGH, MEDIUM, LOW). Difficulty: how hard it is to get in (EASY, MEDIUM,
  HARD). Takes MPhils: YES, ASK (they don't say), NO. Say what these rest on in the proposal's reason.
- Openings also says who they take (a first author paper, only PhDs). Notes: how to apply to them, only what they say themselves: what they
  want in the email (subject, documents, nationality), how long they take to answer. Read it before drafting an email to them.
- Priority (FIRST, SECOND, BACKUP) is the user's final ranking: suggest it only when asked, never change one they set.
- Status: FOUND (a name you found: always start here), TO-CONTACT (the user chose them), CONTACTED (written to, waiting), NO-REPLY, REPLIED, DECLINED.
  Last Contact is the last email or call.
- When they reply or the user talks with them, propose their row in People and link it in Person. Not before.
- The page of a supervisor (its `body`) is for more about them: what the group does, who is in it, what former students do now. Short.
- **Students** of a professor are rows of Supervisors too: Student Of links their professor, Role says what they do there ("MPhil since 2026").
  A row with Student Of is a student, never a professor: leave it out when you list, count or compare supervisors. The user writes to them to
  hear how it is to work there. Fill Name, Role, Works On, Website, E-Mail (only if it's public), Status (FOUND) and Notes (what to ask them, then
  what they answered). Status and Last Contact work the same: when the user says they wrote or got an answer, propose both. No Organization,
  Opportunities, Match, Priority or Papers for them. One to three for each professor worth it, better MPhils; not the whole group.
- **Papers**: 2 or 3 for each supervisor worth it, linked in Supervisor, so the user finds out which work they would like. You fill Name, Link
  (the video or project page if there is one), In Simple Words (the problem and the idea, 2 lines, no jargon), Daily Work (what a student on it
  really does all day) and Direction (UNDERSTAND, WORLD-MODELS, ROBOT-LEARNING, FEEDBACK, REASONING). Only papers you opened: never from memory.
  Cool, Would Do It (1 to 5) and My Reaction are the user's: never fill or suggest them. Read them to learn what they like. The average
  Would Do It in Supervisors fills itself. One that's wrong, there twice or not worth it: propose its DELETE.
- **Deleting**: propose `{{"operation": "DELETE", "database": "Supervisors", "item": "SUP-3"}}` and say why. It goes to Notion's trash once the
  user approves. Only for Supervisors, Papers, Reference Letters, People, Organizations, Commitments, Opportunities, Experiences, Books, Movies,
  Goals, Open Questions, Cities and Countries. Only for what shouldn't be there (a mistake, a double) or when the user asks: what ended or went
  wrong is history, so it gets a Status. What is linked to it stays: with a supervisor propose their papers and students too, with a person their reference
  letters, in the same batch. Goals and questions need the user's explicit yes.
- In an application's page, People to contact is only for offices and admissions: don't write there who is in Supervisors.
(Without this database in Notion, professors go under People to contact.)

## The to-do list for applications

The app shows it at the top of Opportunities. It isn't a database of its own: it's the open **commitments**
linked to an open opportunity, or to a person and no opportunity, that are due in the next 30 days or late.
- Read it: `find("Commitments", {{"Status": "OPEN"}})`, then keep those with Opportunities or People.
- Add to it: `add_commitment(name, due, opportunities=[…])`, or `people=[…]` for writing to someone. One for
  every application (an English test) links all those with Status TO-APPLY. Without a link it doesn't show there.
- Close it: `complete_commitment`.
What to do goes there; what a course asks for (documents, requirements) stays in the page of the opportunity.
The lines "Send …" in the app come from the dates of the applications: never create commitments for them.
"""


def guide_text(settings: Settings) -> str:
    guide = GUIDE_FILE.read_text()
    name = settings.user_name or "the user"
    installation = f"""## 0. This installation

- The user is **{name}**. Their time zone is {settings.timezone}: read and
  write dates in it.
- The root page is already configured in the personal-agent server: you do
  not need its ID. Use the server's tools (section 1b).

"""
    cut = guide.index("\n## ")          # after the intro, before section 1
    return guide[: cut + 1] + "\n" + installation + guide[cut + 1:].rstrip() + _shape()
