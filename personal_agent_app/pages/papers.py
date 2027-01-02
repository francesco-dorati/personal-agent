"""Papers of your possible supervisors: what each one is, your two scores and your reaction. All of them (University › Papers), or one
professor's on their page."""
import reflex as rx

from ..layout import card
from ..network_data import PRIORITIES
from ..network_state import NetworkState, Paper, PaperGroup, University
from ..papers_data import DIRECTIONS
from ..theme import C, soft

S = NetworkState
PEACH = C["peach"]


def small(text, **kw) -> rx.Component:
    return rx.text(text, **{"size": "1", "color": "var(--gray-10)", **kw})


def word(text, on, press, hint: str = "") -> rx.Component:
    """One of a few ways to look at a list."""
    return rx.text(text, size="2", weight=rx.cond(on, "medium", "regular"), color=rx.cond(on, "var(--gray-12)", "var(--gray-10)"), cursor="pointer", role="button", title=hint,
                   custom_attrs={"aria-pressed": on}, white_space="nowrap", on_click=press)


def universities(choices) -> rx.Component:
    """Only one university: the same choice in Supervisors and in Papers."""
    def one(u: University) -> rx.Component:
        return rx.dropdown_menu.item(rx.box(rx.cond(S.u_key == u.key, rx.icon("check", size=14)), width="14px"), u.title, rx.text.span(u.count, color="var(--gray-10)"), on_click=S.pick_university(u.key))
    return rx.cond((choices.length() > 0) | (S.u_key != ""), rx.dropdown_menu.root(
        rx.dropdown_menu.trigger(rx.button(rx.icon("graduation-cap", size=14), rx.cond(S.u_key == "", "University", S.u_title), rx.icon("chevron-down", size=13), size="2", variant="soft",
                                           color_scheme=rx.cond(S.u_key == "", "gray", "orange"), aria_label="University", title="Only one university")),
        rx.dropdown_menu.content(rx.dropdown_menu.item(rx.box(rx.cond(S.u_key == "", rx.icon("check", size=14)), width="14px"), "All universities", on_click=S.pick_university("")),
                                 rx.dropdown_menu.separator(), rx.foreach(choices, one))))


def average(title: str, value, colour: str) -> rx.Component:
    return rx.hstack(small(title), rx.text(rx.cond(value != "", value, "–"), size="3", weight="bold", color=rx.cond(value != "", colour, "var(--gray-9)")), align="baseline", spacing="2")


def scores(p: Paper, title: str, name: str, value, colour: str) -> rx.Component:
    """1 to 5: tap one; the same one again takes it off."""
    return rx.hstack(small(title, width="76px", flex_shrink="0", color="var(--gray-11)"), *[rx.el.button(
        str(n), type="button", on_click=S.rate(p.id, name, n), aria_label=f"{title} {n}: " + p.name, aria_pressed=value == n,
        style={"width": "30px", "height": "30px", "borderRadius": "8px", "cursor": "pointer", "fontSize": "13px", "border": "none", "fontWeight": rx.cond(value == n, "700", "400"),
               "color": rx.cond(value >= n, C["ink"], "var(--gray-11)"), "background": rx.cond(value >= n, colour, "var(--gray-a3)")}) for n in range(1, 6)], align="center", spacing="1")


def one(p: Paper, prof: bool = True, direction: bool = True) -> rx.Component:
    return card(rx.vstack(
        rx.hstack(rx.vstack(
            rx.text(p.name, size="3", weight="bold", line_height="1.3"),
            rx.flex(rx.cond(prof & (p.prof != ""), rx.text(p.prof, size="1", weight="medium", color=C["azure"], cursor="pointer", on_click=S.open_supervisor_page(p.prof_id))),
                    rx.cond(direction & (p.label != ""), small(p.label, color=p.colour, weight="medium")), column_gap="12px", wrap="wrap"), spacing="1", min_width="0", flex="1"),
            rx.cond(p.link != "", rx.link(rx.icon("external-link", size=15), href=p.link, is_external=True, color=PEACH, title="Video or project page", display="flex", padding_top="3px")),
            rx.icon_button(rx.icon("pencil", size=14), variant="ghost", color_scheme="gray", size="1", title="Change", aria_label="Change " + p.name, on_click=S.open_paper(p.id, "")),
            rx.icon_button(rx.icon("trash-2", size=14), variant="ghost", color_scheme="gray", size="1", title="Delete", aria_label="Delete " + p.name, on_click=S.ask_delete_paper(p.id)),
            align="start", spacing="3", width="100%"),
        rx.cond(p.idea != "", rx.text(p.idea, size="2", line_height="1.5")),
        rx.cond(p.work != "", rx.vstack(small("You'd do all day"), rx.text(p.work, size="2", line_height="1.5", color="var(--gray-11)"), spacing="1")),
        rx.spacer(),
        scores(p, "Cool", "cool", p.cool, C["amber"]), scores(p, "Would do it", "would", p.would, C["green"]),
        rx.el.input(default_value=p.reaction, key=p.id + p.reaction, placeholder="Your reaction, in one honest sentence", class_name="pa-add", aria_label="Your reaction: " + p.name,
                    auto_complete="off", style={"width": "100%"}, on_blur=lambda v: S.rate(p.id, "reaction", v)),
        spacing="3", width="100%", height="100%"), class_name="pa-paper", padding="14px 16px", min_width="0", height="100%")


def grid(found, **kw) -> rx.Component:
    return rx.grid(rx.foreach(found, lambda p: one(p, **kw)), gap="12px", width="100%", grid_template_columns="repeat(auto-fill, minmax(min(100%, 390px), 1fr))")


def new(prof="") -> rx.Component:
    return rx.button(rx.icon("plus", size=14), "Paper", size="2", variant="soft", color_scheme="gray", on_click=S.open_paper("", prof))


def priority(item, value) -> rx.Component:
    """First, second or backup: tap one, the same one again takes it off."""
    return rx.hstack(*[rx.el.button(t, type="button", disabled=S.busy, on_click=S.rank_supervisor(item, k), aria_pressed=value == k, style={
        "padding": "4px 11px", "borderRadius": "999px", "cursor": "pointer", "fontSize": "12px", "color": rx.cond(value == k, "var(--gray-12)", "var(--gray-10)"),
        "background": rx.cond(value == k, soft(c, "30"), "transparent"), "border": rx.cond(value == k, f"1px solid {c}", f"1px solid {C['line']}")}) for k, t, _, c in PRIORITIES], spacing="1", title="Your priority")


def papers() -> rx.Component:
    def group(g: PaperGroup) -> rx.Component:
        prof = (S.k_by == "professor") & (g.key != "")
        return rx.vstack(
            rx.flex(rx.cond(prof, rx.text(g.title, size="4", weight="bold", cursor="pointer", _hover={"color": PEACH}, on_click=S.open_supervisor_page(g.key)), rx.text(g.title, size="4", weight="bold", color=g.colour)),
                    small(rx.cond(g.rated == g.total, g.total.to_string(), g.rated.to_string() + " of " + g.total.to_string() + " rated")), rx.cond(prof, priority(g.key, g.priority)), rx.spacer(),
                    average("Cool", g.cool, C["amber"]), average("Would do it", g.would, C["green"]), wrap="wrap", column_gap="16px", row_gap="6px", align="center", width="100%"),
            rx.cond(S.k_by == "professor", grid(g.papers, prof=False), grid(g.papers, direction=False)), spacing="3", width="100%", padding_top="8px")
    return rx.cond(S.k_missing, card(rx.text("The database Papers isn't in Notion yet, or the server hasn't seen it: refresh in a minute.", size="2", color=C["amber"]), width="100%"), rx.vstack(
        rx.flex(word("By direction", S.k_by == "direction", S.group_papers("direction"), "What you like"), word("By professor", S.k_by == "professor", S.group_papers("professor"), "Who you'd work with"), rx.spacer(), universities(S.k_unis),
                rx.cond(S.k_left > 0, word("Only the " + S.k_left.to_string() + " to rate", S.k_to_rate, S.only_to_rate)), new(), wrap="wrap", column_gap="18px", row_gap="10px", align="center", width="100%"),
        rx.foreach(S.k_groups, group),
        rx.cond((S.k_total == 0) & (S.u_key != ""), rx.text("No papers for " + S.u_title + " yet.", size="2", color="var(--gray-10)")),
        rx.cond((S.k_total == 0) & (S.u_key == ""), rx.text("No papers yet. Ask your agent for 2 or 3 of each professor you like, then give your scores here.", size="2", color="var(--gray-10)")),
        spacing="4", width="100%", align="stretch"))


def delete_window() -> rx.Component:
    return rx.alert_dialog.root(rx.alert_dialog.content(
        rx.alert_dialog.title("Delete " + S.k_gone.name + "?", size="4"),
        rx.alert_dialog.description("It goes to Notion's trash with your scores, where you can restore it for 30 days.", size="2", color="var(--gray-11)"),
        rx.hstack(rx.alert_dialog.cancel(rx.button("Cancel", variant="soft", color_scheme="gray")), rx.alert_dialog.action(rx.button("Delete", color_scheme="red", on_click=S.delete_paper)),
                  justify="end", spacing="3", padding_top="16px", width="100%"),
        max_width="420px", background=C["box"]), open=S.k_asking, on_open_change=S.set_k_asking)


def paper_window() -> rx.Component:
    def field(title: str, control: rx.Component) -> rx.Component:
        return rx.vstack(rx.text(title, size="1", color="var(--gray-11)"), control, spacing="1", width="100%")

    def text(title: str, name: str, hint: str) -> rx.Component:
        return field(title, rx.input(value=S.k_form[name], on_change=lambda v: S.set_k(name, v), width="100%", placeholder=hint, aria_label=title))

    def lines(title: str, name: str, hint: str) -> rx.Component:
        return field(title, rx.text_area(value=S.k_form[name], on_change=lambda v: S.set_k(name, v), rows="3", width="100%", placeholder=hint, aria_label=title))

    def way(k: str, t: str, c: str) -> rx.Component:
        on = S.k_form["direction"] == k
        return rx.el.button(t, type="button", on_click=S.set_k("direction", k), aria_pressed=on, style={"padding": "6px 12px", "borderRadius": "999px", "cursor": "pointer", "fontSize": "12.5px",
                            "color": rx.cond(on, "var(--gray-12)", "var(--gray-11)"), "background": rx.cond(on, soft(c, "30"), "var(--gray-a2)"), "border": rx.cond(on, f"1px solid {c}", f"1px solid {C['line']}")})
    return rx.fragment(delete_window(), rx.dialog.root(rx.dialog.content(
        rx.hstack(rx.dialog.title(rx.cond(S.k_id == "", "New paper", "Paper"), size="5", margin="0"), rx.spacer(),
                  rx.cond(S.k_url != "", rx.link(rx.icon("external-link", size=15), href=S.k_url, is_external=True, color="var(--gray-11)", title="Open in Notion", display="flex")),
                  align="center", width="100%", padding_bottom="14px"),
        rx.vstack(
            text("Title", "name", "The paper"),
            field("Whose", rx.el.select(rx.el.option("Nobody yet", value=""), rx.foreach(S.k_profs, lambda x: rx.el.option(x.name, value=x.id)), value=S.k_form["prof_id"], on_change=lambda v: S.set_k("prof_id", v),
                                        aria_label="Whose", style={"width": "100%", "background": "var(--gray-a2)", "color": "var(--gray-12)", "border": f"1px solid {C['line']}", "borderRadius": "6px", "height": "32px",
                                                                   "fontSize": "14px", "padding": "0 8px"})),
            text("Link", "link", "The video or the project page, if there is one"),
            lines("In simple words", "idea", "The problem and the idea, in 2 lines"),
            lines("Daily work", "work", "What you'd actually do all day"),
            field("Direction", rx.flex(*[way(*x) for x in DIRECTIONS], wrap="wrap", gap="4px")),
            rx.cond(S.k_problem != "", rx.text(S.k_problem, size="2", color=C["red"])), spacing="4", width="100%"),
        rx.hstack(rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")), rx.spacer(),
                  rx.button(rx.cond(S.k_id == "", "Add", "Save"), on_click=S.save_paper, loading=S.busy), width="100%", padding_top="18px", align="center"),
        max_width="560px", background=C["box"], on_open_auto_focus=rx.prevent_default), open=S.k_open, on_open_change=S.set_k_open))
