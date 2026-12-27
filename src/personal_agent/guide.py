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
