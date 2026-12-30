# Personal Agent

A personal life-management system: **Notion** holds the data, an **AI assistant** reads and
updates it. Your goals, people, meetings, tasks and habits stay in pages you can open and
edit yourself; the assistant finds what it needs and proposes changes, which you approve.

It is made for one person per copy. You can run it on your computer, or on an always-on
machine for yourself and a few people you trust.

## Start here

| You want to | Read |
|---|---|
| Use it, on your computer or hosted by someone you know | **[QUICKSTART.md](QUICKSTART.md)** |
| Keep it always on, or host it for others | [HOSTING.md](HOSTING.md) |
| See every tool, command and setting | [docs/reference.md](docs/reference.md) |
| Bring in sleep from an Apple Watch | [docs/apple-watch.md](docs/apple-watch.md) |
| Bring in screen time from an iPhone | [docs/screen-time.md](docs/screen-time.md) |
| Know what is in the Notion template | [notion/README.md](notion/README.md) |
| Change how it works | [CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md) |

## How it works

```
Claude  ⇄  personal-agent (MCP server)  ⇄  your Notion workspace
```

- **Your Notion** has the structure: a template with databases for areas, goals, people,
  interactions, commitments, habits and more.
- **The server** (`src/personal_agent/`) discovers that structure from one root page and gives
  the assistant fast, precise tools: find, search, agenda, weekly review, log a habit…
- **`AGENT.md`** is the guide the assistant reads first. It explains the system and contains
  no personal data.
- **You decide.** Changes wait in the Assistant Queue until you approve them. Only habits and
  check-ins you report yourself are written at once. The assistant can't delete your items.

An optional desktop app lives on the
[`app` branch](https://github.com/francesco-dorati/personal-agent/tree/app).

## Without the server

An assistant that has its own Notion connection can use the guide alone: run
`python3 setup.py`, skip the token, and give it the `AGENT.local.md` it writes. Run
`python3 setup.py --render` again after pulling a new `AGENT.md`.

## Roadmap

1. Agent guide + Notion template: done.
2. MCP server: read tools, write path, domain shortcuts, habits, review,
   conversations: done.
3. Remote access: HTTP behind an HTTPS tunnel with OAuth, so the server works from
   the phone and claude.ai without the desktop app: done.
4. Always-on host (Jetson): runs the server and a worker (`AGENT_MODE=worker`)
   that proposes updates from email and calendar, plus check-in prompts.
5. Guided setup for new users and for people you host: done. Next: structure export,
   so an existing workspace can receive template changes, and a Docker image.
