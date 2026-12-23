"""One-off for a new user: give each database's ID its prefix (HAB-1, INT-14, ...).

Notion allows a prefix only once per workspace, so the published template cannot carry them.
`setup.py` offers this; to run it by itself (it uses the settings in `.env`):

    uv run python scripts/set_id_prefixes.py            # dry run: shows what would change
    uv run python scripts/set_id_prefixes.py --apply    # writes; safe to re-run

A database that already has a prefix is never changed. Without prefixes the server still works,
but short IDs like INT-14 cannot be used to open an item.
"""
from __future__ import annotations

import sys

from personal_agent.config import load_settings
from personal_agent.notion_api import NotionAPI, NotionError
from personal_agent.registry import build_registry

PREFIXES = {
    "Constraints": "CON", "Priorities": "PRI", "Preferences": "PREF", "Operating Rules": "RULE",
    "Areas": "AREA", "Area Logs": "ALOG", "Goals": "GOAL", "Open Questions": "QUEST",
    "Opportunities": "OPP", "Organizations": "ORG", "People": "PER", "University Courses": "CRS",
    "Habits": "HAB", "Hobbies": "HOB", "Movies": "MOV", "Journaling": "JRNL", "Places": "CTRY",
    "Countries": "CTRY", "Cities": "CITY", "Experiences": "EXP",
    "Interactions": "INT", "Commitments": "COM", "Daily Check-In": "DAY", "Habits Log": "HLOG",
    "Conversations": "CONV", "Assistant Queue": "AQ",
}


def missing_prefixes(registry) -> list[tuple]:
    """(database, its ID property, the prefix to set) for every known database without one."""
    todo = []
    for db in registry.databases:
        prop = next((p for p in db.properties if p.type == "unique_id"), None)
        if db.name in PREFIXES and prop is not None and not prop.prefix:
            todo.append((db, prop, PREFIXES[db.name]))
    return todo


def apply_prefixes(api, todo: list[tuple]) -> list[str]:
    """Set the prefixes in Notion; return one line per failure."""
    failed = []
    for db, prop, prefix in todo:
        try:
            api.request("PATCH", f"/data_sources/{db.data_source_id}",
                        json={"properties": {prop.name: {"unique_id": {"prefix": prefix}}}})
            prop.prefix = prefix
        except NotionError as err:
            failed.append(f"{db.name} ({prefix}): {err}")
    return failed


if __name__ == "__main__":
    settings = load_settings()
    notion = NotionAPI(settings.notion_token)
    todo = missing_prefixes(build_registry(notion, settings.root_page_id, count_rows=False))
    if not todo:
        sys.exit("Nothing to do: every database already has its prefix.")
    for db, _, prefix in todo:
        print(f"  {db.name}: {prefix}")
    if "--apply" not in sys.argv:
        sys.exit("Dry run: nothing changed. Add --apply to write.")
    failed = apply_prefixes(notion, todo)
    print("\n".join(failed) or "Done.")
    print("Run `uv run agent server overview refresh=true` to reload the map.")
    sys.exit(1 if failed else 0)
