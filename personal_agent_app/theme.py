"""Colours and tabs. The same warm palette as the terminal app."""
from dataclasses import dataclass

C = {
    "bg": "#262624", "side": "#1f1e1d", "box": "#30302e", "line": "#3e3d3a",
    "text": "#ece9e4", "muted": "#a9a49c", "faint": "#6d6963", "ink": "#1a1918",
    "azure": "#6cb4ee", "amber": "#e5b85c", "teal": "#5ec4b6", "rose": "#e48ba3",
    "peach": "#f0a37a", "green": "#8fcf7f", "orange": "#d97757", "red": "#e8776f", "sand": "#d6c08f",
}


@dataclass(frozen=True)
class Tab:
    id: str
    label: str
    icon: str        # lucide icon name
    color: str

    @property
    def route(self) -> str:
        return "/" if self.id == "home" else f"/{self.id}"


# The ids (and so the addresses) keep the first names, so old links still work.
TABS = [
    Tab("home", "Home", "house", C["azure"]),
    Tab("review", "To review", "inbox", C["amber"]),
    Tab("direction", "Direction", "signpost", C["sand"]),
    Tab("areas", "Areas", "layers", C["orange"]),
    Tab("work", "Work", "briefcase", C["teal"]),
    Tab("network", "Opportunities", "send", C["peach"]),
    Tab("hobbies", "Activities", "compass", C["rose"]),
    Tab("habits", "Tracking", "calendar-check", C["green"]),
]
# Part of Direction, with pages of its own.
ABOUT = Tab("about", "About me", "id-card", C["sand"])
# Not in the sidebar list: opened from the status line under the tabs.
CONNECTION = Tab("connection", "Connection", "plug-zap", C["azure"])
TAB = {t.id: t for t in [*TABS, ABOUT, CONNECTION]}


def soft(color: str, alpha: str = "24") -> str:
    """The colour as a soft background (hex alpha)."""
    return f"{color}{alpha}"
