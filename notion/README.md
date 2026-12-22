# Notion structure

The Notion side of the system: the page tree and the databases the assistant expects.

- **[Blank template](https://personal-assistant-template.notion.site/Personal-Agent-Blank-template-43e3920e80bd811c9062fa7aef8f0070)**: the one to duplicate. Start with its
  "Start here" page.
- **[Example](https://personal-assistant-template.notion.site/Personal-Agent-Example-invented-data-43e3920e80bd81a394b4fba1cef206a5)**: the same structure filled in for an invented person,
  to see what goes where.

To set up your copy, follow [QUICKSTART.md](../QUICKSTART.md).

## What is in the template

```
Personal Agent
├── Start here
├── Context:   Data Model · Profile · Constraints* · Priorities* · Preferences* · Operating Rules*
│              Direction (personal · academic · professional · financial)
│              Background (personal · academic · professional)
├── Content:   Areas* · Goals* · Open Questions*
├── Collections: Opportunities* · Organizations* · People* · University Courses*
│              Habits* · Hobbies* · Books* · Movies* · Journaling* · Experiences · Skills
│              Supporting Databases (small ones the others link to)
└── Records:   Interactions* · Commitments* · Daily Check-In* · Habits Log* · Conversations*
               Assistant Queue* · Decisions · Monthly Expenses · Logs
```
`*` = database. The others are text pages, or placeholders for later.

## Maintainer notes

- The template is derived from the maintainer's own workspace: see
  [CONTRIBUTING.md](../CONTRIBUTING.md) for how changes reach it.
- Notion allows an ID prefix (the `INT` in `INT-14`) once per workspace, so the templates
  carry none. `setup.py` adds them to each user's copy.
- Planned: `structure.json` (exported structure) and a script that builds the structure
  through the Notion API, so the repo alone is enough.
