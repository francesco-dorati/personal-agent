#!/usr/bin/env python3
"""Personal Agent setup.

Asks a few questions, saves the answers in `.env`, checks that Notion answers, gives the
databases their short-ID prefixes, and prints what to do next. Safe to re-run: current values
are offered as defaults and nothing you already have is overwritten.

    uv run setup.py                   # for yourself, on this computer
    uv run setup.py --server          # also create the token and password for an always-on server
    uv run setup.py --person marco    # settings for someone you host (people/marco/.env)
    uv run setup.py --check           # only test the connection to Notion (add --person NAME for theirs)
    uv run setup.py --render          # only rebuild AGENT.local.md from .env
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import secrets
import shutil
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".env"
PEOPLE = ROOT / "people"
GUIDE = ROOT / "AGENT.md"
LOCAL = ROOT / "AGENT.local.md"
FIRST_PERSON_PORT = 8766        # 8765 is the owner's own server

# Settings asked by setup, in order. (key, question, default)
QUESTIONS = [
    ("USER_NAME", "Name", ""),
    ("NOTION_ROOT_PAGE_ID", "Link of the Notion root page (your copy of the template)", ""),
    ("USER_LANGUAGE", "Language for entries written in Notion", "English"),
    ("USER_TIMEZONE", "Time zone (e.g. Europe/Rome)", "UTC"),
    ("NOTION_TOKEN", "Notion token (hidden while you paste it; Enter to skip)", ""),
]
# Settings that may appear in AGENT.local.md. Secrets never do.
PUBLIC_KEYS = ["USER_NAME", "NOTION_ROOT_PAGE_ID", "USER_LANGUAGE", "USER_TIMEZONE"]


# -- the .env file ------------------------------------------------------------

def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*([A-Z_][A-Z0-9_]*)\s*=\s*(.*)\s*$", line)
            if m:
                values[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return values


def write_env(path: Path, values: dict[str, str]) -> None:
    """Update keys in place, keeping comments and unknown keys. Readable only by you."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else [
        "# Personal Agent settings. Written by setup.py. Never commit this file."
    ]
    seen = set()
    for i, line in enumerate(lines):
        m = re.match(r"\s*([A-Z_][A-Z0-9_]*)\s*=", line)
        if m and m.group(1) in values:
            lines[i] = f"{m.group(1)}={values[m.group(1)]}"
            seen.add(m.group(1))
    lines += [f"{k}={v}" for k, v in values.items() if k not in seen]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=0o600)
    path.chmod(0o600)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# -- questions ----------------------------------------------------------------

def parse_page_id(text: str) -> str:
    """Accept a Notion link or ID; return the 32-hex ID, or '' if none.

    The ID is read from the end of the link's path: titles can end in hex letters too
    ("…-template-43e3…"), and `?v=` is a view, not a page.
    """
    text = text.strip()
    peek = re.search(r"[?&]p=([0-9a-fA-F]{32})", text)      # a page opened over another one
    if peek:
        return peek.group(1).lower()
    path = re.split(r"[?#]", text)[0].rstrip("/").replace("-", "")
    found = re.search(r"([0-9a-fA-F]{32})$", path)
    return found.group(1).lower() if found else ""


def problem_with(key: str, value: str) -> str:
    """What is wrong with an answer, or ''."""
    if key == "USER_NAME" and not value:
        return "A name is needed."
    if key == "NOTION_ROOT_PAGE_ID" and not parse_page_id(value):
        return "Paste the page's link (Share → Copy link) or its 32-character ID."
    if key == "USER_TIMEZONE":
        try:
            ZoneInfo(value)
        except Exception:
            return "Not a known time zone. Use the Area/City form, e.g. Europe/Rome."
    if key == "PERSONAL_AGENT_PUBLIC_URL" and value and not value.startswith("https://"):
        return "It must start with https://"
    return ""


def ask_one(key: str, question: str, current: str) -> str:
    hidden = key == "NOTION_TOKEN"
    shown = (current[:6] + "…" if current else "") if hidden else current
    while True:
        prompt = f"{question} [{shown}]: "
        value = (getpass.getpass(prompt) if hidden else input(prompt)).strip() or current
        problem = problem_with(key, value)
        if not problem:
            return parse_page_id(value) if key == "NOTION_ROOT_PAGE_ID" else value
        print(f"  {problem}")


def ask(values: dict[str, str], server: bool) -> None:
    print("Personal Agent setup. Press Enter to keep the value in [brackets].\n")
    for key, question, default in QUESTIONS:
        values[key] = ask_one(key, question, values.get(key) or default)
    if server:
        values["PERSONAL_AGENT_PUBLIC_URL"] = ask_one(
            "PERSONAL_AGENT_PUBLIC_URL", "Public address, https://… (Enter if you don't have it yet)",
            values.get("PERSONAL_AGENT_PUBLIC_URL", "")).rstrip("/")


def yes(question: str) -> bool:
    return input(f"{question} [Y/n]: ").strip().lower() in ("", "y", "yes")


# -- server settings ----------------------------------------------------------

def add_server_secrets(values: dict[str, str]) -> None:
    """Create the bearer token and the login password, unless they exist."""
    if not values.get("PERSONAL_AGENT_TOKEN"):
        values["PERSONAL_AGENT_TOKEN"] = secrets.token_urlsafe(32)
    if not values.get("PERSONAL_AGENT_OWNER_PASSWORD"):
        values["PERSONAL_AGENT_OWNER_PASSWORD"] = secrets.token_urlsafe(18)


def person_env(name: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", name):
        sys.exit("Use a short name in lowercase letters, digits and dashes, e.g. --person marco")
    return PEOPLE / name / ".env"


def add_person_paths(values: dict[str, str], env: Path) -> None:
    """Everything one person's server writes stays in their own folder, on their own port."""
    values.setdefault("PERSONAL_AGENT_STATE_DIR", str(env.parent / "state"))
    values.setdefault("PERSONAL_AGENT_LOG", str(env.parent / "calls.jsonl"))
    if not values.get("PERSONAL_AGENT_PORT"):
        used = {read_env(p).get("PERSONAL_AGENT_PORT") for p in PEOPLE.glob("*/.env")}
        port = FIRST_PERSON_PORT
        while str(port) in used:
            port += 1
        values["PERSONAL_AGENT_PORT"] = str(port)


# -- the guide for assistants without the server --------------------------------

def render(values: dict[str, str]) -> None:
    rows = "\n".join(
        f"- `{k}` = `{values.get(k, '')}`" for k in PUBLIC_KEYS if values.get(k)
    )
    header = f"""<!-- Generated by setup.py from AGENT.md and .env. Do not edit: re-run setup. -->

## 0. This installation

These settings override the defaults described in the rest of this guide.

{rows}

The user is **{values.get('USER_NAME', 'the user')}**. Write entries in
{values.get('USER_LANGUAGE', 'English')}, and read and write dates in the
{values.get('USER_TIMEZONE', 'UTC')} time zone.

---

"""
    guide = GUIDE.read_text(encoding="utf-8")
    # Insert after the intro (before the first "## " section).
    cut = guide.index("\n## ")
    LOCAL.write_text(guide[:cut] + "\n\n" + header + guide[cut + 1:], encoding="utf-8")


# -- Notion -------------------------------------------------------------------

def check_notion(values: dict[str, str], offer_prefixes: bool = True) -> bool:
    """Read the workspace once, say what was found, and offer to set the ID prefixes."""
    try:
        import httpx
        from personal_agent.config import CACHE_DIR
        from personal_agent.notion_api import NotionAPI, NotionError
        from personal_agent.registry import build_registry
    except ImportError:
        print("\nNotion was not checked: start this with uv instead:  uv run setup.py --check")
        return False
    sys.path.insert(0, str(ROOT / "scripts"))
    from set_id_prefixes import PREFIXES, apply_prefixes, missing_prefixes

    print("\nReading your Notion workspace (up to a minute)…")
    root = values["NOTION_ROOT_PAGE_ID"].replace("-", "")
    api = NotionAPI(values["NOTION_TOKEN"])
    try:
        registry = build_registry(api, root)
    except NotionError as err:
        print("✗ Notion refused the token. Copy it again from the connection's Configuration tab."
              if err.status == 401 else f"✗ {err}")
        return False
    except httpx.HTTPError as err:
        print(f"✗ Could not reach Notion: {err}")
        return False
    except RuntimeError as err:             # the root page is not shared with the connection
        print(f"✗ {err}")
        return False

    print(f"✓ Connected to “{registry.root_title}”: {len(registry.databases)} databases.")
    if not registry.databases:
        print("✗ No databases there. Is the root page the top page of your copy of the template?")
        return False
    names = {d.name for d in registry.databases}
    missing = [n for n in PREFIXES if n not in names]
    if missing:
        print("  Not found: " + ", ".join(missing) + ". Fine if you removed them on purpose;\n"
              "  the tools that need them will say so.")

    todo = missing_prefixes(registry)
    if todo and offer_prefixes:
        print(f"\n{len(todo)} databases have no short-ID prefix yet (it gives items IDs such as INT-14).")
        if yes("Set them in Notion now?"):
            failed = apply_prefixes(api, todo)
            print(f"✓ Prefixes set: {len(todo) - len(failed)}.")
            for line in failed:
                print(f"✗ {line}")
            if failed:
                print("  A prefix can be used once per Notion workspace: another copy of the template\n"
                      "  may hold it. Everything still works; those items just have no short ID.")
    registry.save(CACHE_DIR / f"registry-{root}.json")      # the first real question is then fast
    return True


# -- what to do next ------------------------------------------------------------

def next_steps(env: Path, values: dict[str, str], server: bool, person: str) -> None:
    where = env.relative_to(ROOT)
    if server:
        url = values.get("PERSONAL_AGENT_PUBLIC_URL")
        print(f"\nServer token and login password are in {where} (never commit or email that file).")
        if url:
            print(f"Address to add in Claude:  {url}/mcp")
        else:
            print("No public address yet: create one (HOSTING.md), then run this command again.")
        service = f"personal-agent@{person}" if person else "personal-agent"
        print(f"Next: HOSTING.md. After changing settings:  sudo systemctl restart {service}")
        return
    config = {"mcpServers": {"personal-agent": {
        "command": shutil.which("uv") or "/absolute/path/to/uv",
        "args": ["--directory", str(ROOT), "run", "agent-mcp"]}}}
    print("\nNext, in Claude Desktop: Settings → Developer → Edit Config, and add this\n"
          "(if the file already has \"mcpServers\", add only the \"personal-agent\" part inside it):\n")
    print(json.dumps(config, indent=2))
    print("\nQuit Claude Desktop completely, open it again, and ask:\n"
          "  “Use personal-agent to give me an overview of my workspace.”")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--server", action="store_true", help="also set up the token and password of an HTTP server")
    parser.add_argument("--person", metavar="NAME", default="", help="settings for someone you host")
    parser.add_argument("--check", action="store_true", help="only test the connection to Notion")
    parser.add_argument("--render", action="store_true", help="only rebuild AGENT.local.md")
    args = parser.parse_args(argv)

    env = person_env(args.person) if args.person else ENV
    server = args.server or bool(args.person)
    values = read_env(env)
    only = args.check or args.render
    if not only:
        try:
            ask(values, server)
        except (KeyboardInterrupt, EOFError):
            sys.exit("\nStopped: nothing was saved.")
        if server:
            add_server_secrets(values)
        if args.person:
            add_person_paths(values, env)
        write_env(env, values)
        print(f"\n✓ Settings saved in {env.relative_to(ROOT)}")

    needed = ["USER_NAME", "NOTION_ROOT_PAGE_ID"] + (["NOTION_TOKEN"] if args.check else [])
    missing = [k for k in needed if not values.get(k)]
    if missing:
        sys.exit(f"Missing {', '.join(missing)} in {env.relative_to(ROOT)}: run setup without --check or --render first.")
    if not args.person and not args.check:
        render(values)
        print(f"✓ Wrote {LOCAL.name} (only for assistants that can't use the server)")
    if args.render:
        return
    if not values.get("NOTION_TOKEN"):
        print("\nNo Notion token, so the server can't start yet. Without it you can still give\n"
              f"{LOCAL.name} to an assistant that has its own Notion connection.")
        return
    if not check_notion(values):
        who = f" --person {args.person}" if args.person else ""
        sys.exit("\nYour settings are saved. Fix the problem above, then:\n"
                 f"  to change an answer (token, link):  uv run setup.py{who or (' --server' if server else '')}\n"
                 f"  to test the connection again:       uv run setup.py --check{who}")
    if not args.check:
        next_steps(env, values, server, args.person)


if __name__ == "__main__":
    main()
