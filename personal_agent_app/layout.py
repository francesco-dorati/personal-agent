"""The frame every page sits in: sidebar on the left, the page on the right."""
import reflex as rx

from .state import AppState, HabitsState, HobbiesState, ReviewState
from .theme import C, CONNECTION, TAB, TABS, soft

# One short line under each tab name (sample numbers until each tab uses your data).
SUBTITLE = {
    "home": "Your day",
    "review": ReviewState.subtitle,
    "work": "4 areas",
    "hobbies": HobbiesState.subtitle,
    "people": "5 people",
    "habits": HabitsState.subtitle,
    "chat": "Ask anything",
    "about": "Your profile",
}


def keycap(text: str) -> rx.Component:
    return rx.text(text, size="1", color="var(--gray-9)", font_family="ui-monospace, SFMono-Regular, Menlo, monospace",
                   padding="0 5px", border_radius="4px", border=f"1px solid {C['line']}", line_height="18px")


def nav_item(tab, active: bool, n: int) -> rx.Component:
    return rx.link(
        rx.hstack(
            rx.icon(tab.icon, size=17, color=tab.color if active else "var(--gray-10)"),
            rx.vstack(
                rx.text(tab.label, size="2", weight="medium",
                        color="var(--gray-12)" if active else "var(--gray-11)"),
                rx.text(SUBTITLE[tab.id], size="1", color=tab.color if active else "var(--gray-9)"),
                spacing="0",
            ),
            rx.spacer(),
            rx.box(keycap(f"⌘{n}"), class_name="pa-key"),
            align="center", spacing="3", padding="7px 12px", width="100%",
            border_radius="var(--radius-3)",
            background=soft(tab.color) if active else "transparent",
            _hover={} if active else {"background": "var(--gray-a3)"},
        ),
        href=tab.route, underline="none", width="100%", id=f"nav-{tab.id}", class_name="pa-nav",
    )


def status_line(active: bool) -> rx.Component:
    return rx.link(
        rx.hstack(
            rx.box(width="8px", height="8px", border_radius="50%", background=AppState.status_color,
                   flex_shrink="0"),
            rx.text(AppState.status_label, size="1", color="var(--gray-12)" if active else "var(--gray-11)",
                    trim="both"),
            rx.spacer(),
            rx.box(keycap("⌘9"), class_name="pa-key"),
            rx.icon("chevron-right", size=14, color="var(--gray-9)"),
            align="center", spacing="2", padding="10px 12px", width="100%",
            border_radius="var(--radius-3)",
            background=soft(CONNECTION.color) if active else "transparent",
            border=f"1px solid {C['line']}",
            _hover={"background": "var(--gray-a3)"},
        ),
        href=CONNECTION.route, underline="none", width="100%", id="nav-connection",
        title="Server and settings (⌘9)",
    )


def sidebar(current: str) -> rx.Component:
    return rx.vstack(
        rx.hstack(
            rx.image(src="/favicon.ico", width="22px", height="22px", border_radius="6px"),
            rx.text("Personal Agent", weight="bold", size="3"),
            spacing="2", align="center", padding="4px 12px 18px 12px",
        ),
        *[nav_item(t, t.id == current, i) for i, t in enumerate(TABS, 1)],
        rx.spacer(),
        rx.hstack(keycap("?"), rx.text("Keyboard shortcuts", size="1", color="var(--gray-9)"),
                  spacing="2", align="center", padding="6px 12px", cursor="pointer",
                  on_click=AppState.set_shortcuts_open(True), _hover={"opacity": "0.8"}),
        status_line(current == "connection"),
        width="244px", min_width="244px", height="100vh", position="sticky", top="0",
        padding="20px 14px 16px 14px", spacing="1", class_name="pa-sidebar",
        background=C["side"], border_right=f"1px solid {C['line']}",
    )


def page_header(tab_id: str, subtitle, *right) -> rx.Component:
    tab = TAB[tab_id]
    return rx.hstack(
        rx.hstack(
            rx.center(rx.icon(tab.icon, size=20, color=tab.color), width="40px", height="40px",
                      border_radius="var(--radius-3)", background=soft(tab.color, "1f")),
            rx.vstack(rx.heading(tab.label, size="7", weight="bold"),
                      rx.text(subtitle, size="2", color="var(--gray-11)"), spacing="1"),
            spacing="4", align="center",
        ),
        rx.spacer(),
        *right,
        width="100%", align="center",
    )


SHORTCUTS = [("⌘1 … ⌘8", "Go to a tab, in sidebar order"), ("⌘9", "Connection"),
             ("⌘R", "Refresh your data"), ("⇧⌘R", "Reload the page"),
             ("Esc", "Back, on a detail page"), ("← →", "The day before / after, on Habits"),
             ("?", "This list")]
# (holding ⌘ shows each tab's key in the sidebar)


def shortcuts_dialog() -> rx.Component:
    return rx.dialog.root(rx.dialog.content(
        rx.dialog.title("Keyboard shortcuts"),
        rx.vstack(*[rx.hstack(rx.box(keycap(k), width="96px"), rx.text(v, size="2"), align="center")
                    for k, v in SHORTCUTS], spacing="3", padding_y="8px"),
        rx.text("Outside the Mac app, use Ctrl instead of ⌘ (the browser keeps some ⌘ keys).", size="1",
                color="var(--gray-10)"),
        rx.hstack(rx.spacer(), rx.dialog.close(rx.button("Done")), width="100%", padding_top="12px"),
        max_width="440px", background=C["box"]),
        open=AppState.shortcuts_open, on_open_change=AppState.set_shortcuts_open)


def frame(current: str, *content) -> rx.Component:
    return rx.hstack(
        # targets for the keyboard shortcuts (assets/keys.js) and the Mac app's menu
        rx.button(id="pa-refresh", on_click=AppState.refresh, display="none"),
        rx.button(id="pa-shortcuts", on_click=AppState.set_shortcuts_open(True), display="none"),
        shortcuts_dialog(),
        sidebar(current),
        rx.box(
            rx.vstack(*content, spacing="5", width="100%", max_width="1180px",
                      padding="36px 40px 56px 40px", margin_x="auto"),
            flex="1", min_width="0", height="100vh", overflow_y="auto", class_name="pa-main",
        ),
        spacing="0", align="start", width="100%", background=C["bg"],
    )


def card(*children, **props) -> rx.Component:
    """The standard card: a soft panel with a thin border."""
    style = {"padding": "18px 20px", "border_radius": "var(--radius-4)",
             "background": C["box"], "border": f"1px solid {C['line']}"}
    style.update(props)
    return rx.box(*children, **style)


def card_title(text: str, color: str | None = None, *right) -> rx.Component:
    return rx.hstack(rx.text(text, size="3", weight="bold", color=color or "var(--gray-12)"),
                     rx.spacer(), *right, width="100%", align="center")


def sample_badge() -> rx.Component:
    return rx.badge("Sample data", color_scheme="amber", variant="soft", radius="full", size="2")
