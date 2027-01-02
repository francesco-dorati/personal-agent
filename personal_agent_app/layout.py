"""The frame every page sits in: sidebar on the left, the page on the right."""
import reflex as rx

from .delete_state import DeleteState
from .direction_state import DirectionState
from .network_state import NetworkState
from .state import AppState, HabitsState, HobbiesState, ReviewState
from .theme import C, CONNECTION, TAB, TABS, soft

# One short line under each tab name (sample numbers until each tab uses your data).
SUBTITLE = {
    "home": "Your day",
    "review": ReviewState.subtitle,
    "direction": DirectionState.subtitle,
    "areas": "What you look after",
    "work": "Your job now",
    "hobbies": HobbiesState.subtitle,
    "network": NetworkState.subtitle,
    "habits": HabitsState.subtitle,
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
        *[nav_item(t, t.id == ("direction" if current == "about" else current), i) for i, t in enumerate(TABS, 1)],
        rx.spacer(),
        rx.hstack(keycap("?"), rx.text("Keyboard shortcuts", size="1", color="var(--gray-9)"),
                  spacing="2", align="center", padding="6px 12px", cursor="pointer",
                  on_click=AppState.set_shortcuts_open(True), _hover={"opacity": "0.8"}),
        status_line(current == "connection"),
        width="244px", min_width="244px", height="100vh", position="sticky", top="0",
        padding="20px 14px 16px 14px", spacing="1", class_name="pa-sidebar",
        background=C["side"], border_right=f"1px solid {C['line']}",
    )


# ── on a phone (assets/theme.css, under 768 px): a bar at the bottom instead of the sidebar ──

PHONE_TABS = [("home", "Home"), ("habits", "Tracking"), ("hobbies", "Activities"), ("review", "Review")]
MORE_TABS = ["direction", "areas", "work", "network"]


def bar_item(icon: str, label: str, color: str, active: bool, badge=None) -> rx.Component:
    return rx.vstack(
        rx.box(rx.icon(icon, size=22, color=color if active else "var(--gray-10)"), badge or rx.fragment(),
               position="relative"),
        rx.text(label, size="1", weight="medium", color=color if active else "var(--gray-10)", line_height="1"),
        spacing="1", align="center", width="100%", padding="9px 0 7px")


def more_line(icon: str, label: str, note, color: str) -> rx.Component:
    return rx.hstack(
        rx.center(rx.icon(icon, size=18, color=color), width="36px", height="36px", flex_shrink="0",
                  border_radius="var(--radius-3)", background=soft(color)),
        rx.text(label, size="3", weight="medium", color="var(--gray-12)"), rx.spacer(),
        rx.text(note, size="1", color="var(--gray-10)"),
        align="center", spacing="3", width="100%", padding="7px 0")


def more_sheet(active: bool) -> rx.Component:
    """The tabs that don't fit in the bar, a refresh, and the connection."""
    def link(content, href):
        return rx.dialog.close(rx.link(content, href=href, underline="none", width="100%", display="block"))
    return rx.dialog.root(
        rx.dialog.trigger(rx.box(bar_item("ellipsis", "More", C["text"], active), flex="1", cursor="pointer",
                                 role="button", aria_label="More", id="pa-more")),
        rx.dialog.content(
            rx.dialog.title("More", size="4", margin_bottom="6px"),
            *[link(more_line(TAB[t].icon, TAB[t].label, SUBTITLE[t], TAB[t].color), TAB[t].route)
              for t in MORE_TABS],
            rx.separator(size="4", margin_y="8px"),
            rx.dialog.close(rx.box(more_line("refresh-cw", "Refresh your data", AppState.status_label, C["green"]),
                                   on_click=AppState.refresh, cursor="pointer", width="100%")),
            link(more_line(CONNECTION.icon, CONNECTION.label, "Server and settings", CONNECTION.color),
                 CONNECTION.route),
            background=C["box"]))


def phone_bar(current: str) -> rx.Component:
    waiting = rx.cond((ReviewState.count > 0) & ~ReviewState.sample, rx.box(
        rx.text(ReviewState.count, size="1", weight="bold", color=C["ink"], line_height="16px"),
        position="absolute", top="-6px", left="13px", min_width="16px", height="16px", padding="0 4px",
        border_radius="8px", background=C["amber"], text_align="center"))
    return rx.hstack(
        *[rx.link(bar_item(TAB[t].icon, label, TAB[t].color, t == current, waiting if t == "review" else None),
                  href=TAB[t].route, underline="none", flex="1", custom_attrs={"aria-label": TAB[t].label})
          for t, label in PHONE_TABS],
        more_sheet(current in [*MORE_TABS, "about", "connection"]),
        spacing="0", class_name="pa-bar", background=C["side"], border_top=f"1px solid {C['line']}")


def page_header(tab_id: str, subtitle, *right) -> rx.Component:
    tab = TAB[tab_id]
    return rx.hstack(
        rx.hstack(
            rx.center(rx.icon(tab.icon, size=20, color=tab.color), width="40px", height="40px", flex_shrink="0",
                      border_radius="var(--radius-3)", background=soft(tab.color, "1f")),
            rx.vstack(rx.heading(tab.label, size="7", weight="bold"),
                      rx.text(subtitle, size="2", color="var(--gray-11)"), spacing="1"),
            spacing="4", align="center",
        ),
        rx.spacer(),
        *right,
        width="100%", align="center", class_name="pa-head",
    )


SHORTCUTS = [("⌘1 … ⌘8", "Go to a tab, in sidebar order"), ("⌘9", "Connection"),
             ("⌘R", "Refresh your data"), ("⇧⌘R", "Reload the page"),
             ("Esc", "Back, on a detail page"), ("← →", "The day before / after, on Tracking"),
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


def delete_button(database: str, item, name, **props) -> rx.Component:
    """The trash of a window or a page; it asks first."""
    return rx.icon_button(rx.icon("trash-2", size=15), type="button", title="Delete", aria_label="Delete " + name, loading=DeleteState.deleting, on_click=DeleteState.ask(database, item, name),
                          **{"variant": "ghost", "color_scheme": "gray", **props})


def delete_dialog() -> rx.Component:
    s = DeleteState
    return rx.alert_dialog.root(rx.alert_dialog.content(
        rx.alert_dialog.title("Delete " + s.name + "?", size="4"),
        rx.alert_dialog.description("It goes to Notion's trash, where you can restore it for 30 days. " + s.note, size="2", color="var(--gray-11)"),
        rx.cond(s.extras_label != "", rx.el.label(rx.checkbox(checked=s.with_extras, on_change=s.set_with_extras), rx.text(s.extras_label, size="2"),
                                                  style={"display": "flex", "alignItems": "center", "gap": "8px", "paddingTop": "14px", "cursor": "pointer"})),
        rx.hstack(rx.alert_dialog.cancel(rx.button("Cancel", variant="soft", color_scheme="gray")), rx.alert_dialog.action(rx.button("Delete", color_scheme="red", on_click=s.confirm)),
                  justify="end", spacing="3", padding_top="16px", width="100%"),
        max_width="440px", background=C["box"]), open=s.asking, on_open_change=s.set_asking)


def frame(current: str, *content) -> rx.Component:
    return rx.hstack(
        # targets for the keyboard shortcuts (assets/keys.js) and the Mac app's menu
        rx.button(id="pa-refresh", on_click=AppState.refresh, display="none"),
        rx.button(id="pa-shortcuts", on_click=AppState.set_shortcuts_open(True), display="none"),
        shortcuts_dialog(), delete_dialog(),
        sidebar(current),
        rx.box(
            rx.vstack(*content, spacing="5", width="100%", max_width="1180px",
                      padding="36px 40px 56px 40px", margin_x="auto", class_name="pa-content"),
            flex="1", min_width="0", height="100vh", overflow_y="auto", class_name="pa-main",
        ),
        phone_bar(current),
        spacing="0", align="start", width="100%", background=C["bg"],
    )


def card(*children, **props) -> rx.Component:
    """The standard card: a soft panel with a thin border."""
    style = {"padding": "18px 20px", "border_radius": "var(--radius-4)",
             "background": C["box"], "border": f"1px solid {C['line']}"}
    style.update(props)
    return rx.box(*children, **style)


def bars(n) -> rx.Component:
    """How hard to get in: one bar easy, two medium, three hard."""
    colour = rx.match(n, (1, C["green"]), (2, C["amber"]), (3, C["red"]), "var(--gray-8)")
    return rx.hstack(*[rx.box(width="4px", height=f"{4 + 3 * i}px", border_radius="1px", background=rx.cond(n >= i, colour, "var(--gray-a5)"))
                       for i in (1, 2, 3)], spacing="1", align="end", flex_shrink="0")


def card_title(text: str, color: str | None = None, *right) -> rx.Component:
    return rx.hstack(rx.text(text, size="3", weight="bold", color=color or "var(--gray-12)"),
                     rx.spacer(), *right, width="100%", align="center")


def sample_badge() -> rx.Component:
    return rx.badge("Sample data", color_scheme="amber", variant="soft", radius="full", size="2")
