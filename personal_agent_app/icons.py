"""Habit icons. A habit's Notion page icon comes from the server as an emoji, a name from
Notion's own icon set ("pizza"), or an image address. Notion's icons are single-colour SVGs:
they are downloaded once into the saved-data folder and recoloured to the habit's colour,
so they keep working offline. A habit without an icon gets one for its category."""
from __future__ import annotations

import asyncio
import base64
import re
import urllib.request

from . import live

NOTION_ICON = "https://www.notion.so/icons/{name}_gray.svg"
SAFE = re.compile(r"^[a-z0-9-]{1,60}$")
CATEGORY = [(("health", "fitness", "sport", "body"), "dumbbell"),
            (("learn", "study", "academic", "research", "work"), "book-open"),
            (("social", "people", "friends", "family"), "users"),
            (("hobby", "hobbies", "fun", "creative", "outdoor"), "palette"),
            (("mind", "self", "reflection", "wellbeing"), "brain"),
            (("bad", "limit", "vice"), "ban")]
FALLBACKS = ["dumbbell", "book-open", "users", "palette", "brain", "ban", "sprout"]


def _file(name: str):
    folder = live.cache_file("about").parent / "icons"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{name}.svg"


def fallback(category: str) -> str:
    key = re.sub(r"[^a-z]", "", category.lower())
    return next((icon for words, icon in CATEGORY if any(w in key for w in words)), "sprout")


def show(kind: str, value: str, colour: str, category: str = "") -> tuple[str, str]:
    """(kind, value) for the page: ("emoji", "🏃"), ("img", src) or ("lucide", name)."""
    if kind == "emoji" and value:
        return "emoji", value
    if kind == "url" and value.startswith("https://"):
        return "img", value
    if kind == "notion" and SAFE.match(value or ""):
        f = _file(value)
        if f.exists():
            svg = re.sub(r'fill="#[0-9A-Fa-f]{3,8}"', f'fill="{colour}"', f.read_text())
            return "img", "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
        return "img", NOTION_ICON.format(name=value)        # until it's saved: grey, from Notion
    return "lucide", fallback(category)


def missing(names: list[str]) -> list[str]:
    return [n for n in dict.fromkeys(names) if SAFE.match(n or "") and not _file(n).exists()]


async def fetch(names: list[str]) -> int:
    """Download the Notion icons not saved yet. Returns how many arrived; never raises."""
    def get(name: str) -> bool:
        try:
            with urllib.request.urlopen(NOTION_ICON.format(name=name), timeout=6) as r:
                body = r.read(200_000)
            if r.status == 200 and body.lstrip().startswith(b"<svg"):
                _file(name).write_bytes(body)
                return True
        except Exception:
            pass
        return False
    results = await asyncio.gather(*(asyncio.to_thread(get, n) for n in missing(names)))
    return sum(results)
