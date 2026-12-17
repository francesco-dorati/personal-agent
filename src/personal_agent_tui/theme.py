"""Colours and the tab list.

Warm dark gray like Claude's dark mode, mid-tone pastel accents
(azure, orange, amber, teal, green, rose; no lilac). Accents are used as text
on the dark gray, or as a fill behind near-black text.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from textual.theme import Theme

C = {
    "bg": "#262624",        # page
    "side": "#1f1e1d",      # sidebar, bottom bar
    "box": "#30302e",       # selected rows, chat bubbles
    "line": "#3e3d3a",      # quiet borders, key caps
    "ink": "#1a1918",       # text on a coloured fill
    "text": "#ece9e4",
    "muted": "#a9a49c",
    "faint": "#6d6963",
    # accents
    "azure": "#6cb4ee",
    "amber": "#e5b85c",
    "teal": "#5ec4b6",
    "rose": "#e48ba3",
    "peach": "#f0a37a",
    "green": "#8fcf7f",
    "orange": "#d97757",    # Claude's clay orange
    "red": "#e8776f",
    "sand": "#d6c08f",
    "key": "#8cc4f0",       # code: property names
    "str": "#a9d48f",       # code: values
}

THEME = Theme(
    name="claude-dark",
    primary=C["orange"],
    secondary=C["azure"],
    accent=C["amber"],
    warning=C["amber"],
    error=C["red"],
    success=C["green"],
    foreground=C["text"],
    background=C["bg"],
    surface=C["side"],
    panel=C["box"],
    dark=True,
)


# Icons. NERD: flat one-line pictograms (house, inbox, briefcase...) from the
# Nerd Font icon set. They are used where that font is guaranteed: inside
# Personal Agent.app (which ships the font), Ghostty and WezTerm (built in), or
# when PA_ICONS=nerd. Anywhere else: BASIC symbols that every font can draw.
NERD = {
    "home": "\uf015",          # house
    "review": "\uf01c",        # inbox
    "work": "\uf0b1",          # briefcase
    "hobbies": "\U000f03d8",   # palette
    "people": "\uf0c0",        # users
    "habits": "\U000f0e66",    # sprout
    "chat": "\uf086",          # speech bubbles
    "about": "\uf2bb",         # id card
    "location": "\uf041", "lab": "\uf0c3", "study": "\uf19d", "heart": "\uf004",
    "money": "\uf0d6", "star": "\uf005", "lock": "\uf023", "sliders": "\uf1de",
    "cog": "\uf013", "user": "\uf007", "lang": "\uf1ab", "connection": "\uf1e6",
    "calendar": "\uf073",
    "todo": "\uf046",          # checked box
    "assistant": "\uf075",     # speech bubble
    "Climbing": "\U000f0d7f",  # hiking
    "Chinese": "\uf1ab",       # language
    "Reading": "\uf02d",       # book
    "Photography": "\uf030",   # camera
}
BASIC = {
    "home": "⌂", "review": "✉", "work": "⚒", "hobbies": "♥", "people": "☺",
    "habits": "↻", "chat": "❯", "about": "◎",
    "location": "⌖", "lab": "⚗", "study": "✎", "heart": "♥", "money": "¤", "star": "★",
    "lock": "▣", "sliders": "≡", "cog": "⚙", "user": "☺", "lang": "✎", "connection": "↯", "calendar": "◷", "todo": "☑", "assistant": "❯",
    "Climbing": "▲", "Chinese": "✎", "Reading": "☰", "Photography": "◉",
}


def _icons() -> dict[str, str]:
    forced = os.environ.get("PA_ICONS", "").lower()
    if forced in ("nerd", "basic"):
        return NERD if forced == "nerd" else BASIC
    if os.environ.get("PA_IN_APP") or os.environ.get("TERM_PROGRAM", "").lower() in ("ghostty", "wezterm"):
        return NERD
    return BASIC


ICONS = _icons()


def icon(name: str) -> str:
    return ICONS.get(name, "•")


@dataclass(frozen=True)
class Tab:
    id: str
    label: str
    color: str
    hint: str   # extra keys shown at the bottom while this tab is open

    @property
    def icon(self) -> str:   # one flat pictogram, drawn in the tab colour
        return icon(self.id)


TABS: list[Tab] = [
    Tab("home", "Home", C["azure"], ""),
    Tab("review", "To review", C["amber"], "A  Approve    X  Decline"),
    Tab("work", "Work", C["teal"], ""),
    Tab("hobbies", "Hobbies", C["rose"], ""),
    Tab("people", "People", C["peach"], ""),
    Tab("habits", "Habits", C["green"], "Space  Done today"),
    Tab("chat", "Chat", C["orange"], "Enter  Send"),
    Tab("about", "About me", C["sand"], ""),
]

# Not a sidebar tab: opened from the status line under the tabs.
CONNECTION = Tab("connection", "Connection", C["azure"], "")

TAB_BY_ID = {t.id: t for t in [*TABS, CONNECTION]}
