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
