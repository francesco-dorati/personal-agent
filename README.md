# Personal Agent

**A human-in-the-loop LLM agent that works on a user's own knowledge base.** It reads a Notion workspace through typed [MCP](https://modelcontextprotocol.io) tools, answers from the user's data, and proposes changes that are applied only after approval.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/architecture-dark.svg">
  <img src="docs/img/architecture-light.svg" alt="System architecture: the agent reads through schema discovery and entity resolution, and writes through proposal, validation, user approval and apply">
</picture>

## The problem

An assistant with write access to personal data can be confidently wrong: it can update the wrong person, invent a field, or overwrite something the user has just edited. This project looks at how to give an LLM agent useful write access while the user stays in control.

## Design

| Component | Approach |
|---|---|
| **Grounding** | The server discovers the databases, fields and relations of the workspace from one root page, so nothing about its structure is hard-coded |
| **Entity resolution** | People and items are matched by ID, title or approximate name. When a name is ambiguous, the agent gets the candidates and asks |
| **Constrained actions** | Every change is typed and checked against the live schema. Unknown fields, invalid options and duplicates are refused, and one bad change rejects the whole batch |
| **Human approval** | Proposals wait in a queue with a preview and the evidence behind them. The user can edit, approve or reject each one |
| **Conflict detection** | An update is refused if the value changed after it was proposed |
| **Evaluation** | Mistakes seen in real conversations become [regression cases](evals/README.md): a question, the expected tool calls, and what the results must contain |

Habits and check-ins that the user reports directly are saved at once, because there is nothing to infer.

## Get started

You need a Notion account, a Claude account and about half an hour. The **[quick start](QUICKSTART.md)** includes a Notion template to copy.

The tests run offline, against a simulated Notion:

```bash
uv run python -m unittest discover -s tests
```

## Documentation

- [Quick start](QUICKSTART.md): set it up on your computer, or use one hosted by someone you trust
- [Hosting](HOSTING.md): keep it always on, for yourself or a few people
- [Reference](docs/reference.md): every tool, command and setting
- [Notion template](notion/README.md): what the workspace contains
- [Contributing](CONTRIBUTING.md) and [changelog](CHANGELOG.md)

---

Designed by [Francesco Dorati](https://francesco-dorati.github.io/?ref=github) and developed with the help of Claude.
