"""Opportunities (/network): what to do in the next 30 days on top, then three tiles that choose
what's under it: applications, people, organizations. Each opens in a window."""
import reflex as rx

from ..layout import card, frame, page_header, sample_badge
from ..network_data import CATEGORIES, CLOSED, COLOUR, PRIORITIES, STAGES
from ..network_state import Ahead, Kind, Mark, Month, NetworkState, Opp, OppGroup, Org, OrgGroup, PeopleGroup, Person, Talk, Todo, Way
from ..theme import C, soft

S = NetworkState
PEACH = C["peach"]


def small(text, **kw) -> rx.Component:
    return rx.text(text, size="1", **{"color": "var(--gray-10)", **kw})


def pill(text, colour, **kw) -> rx.Component:
    return rx.box(rx.text(text, size="1", weight="medium", color=colour, white_space="nowrap"), padding="1px 8px", border_radius="999px",
                  border="1px solid", border_color=colour, flex_shrink="0", opacity="0.9", **kw)


def line(*children, **kw) -> rx.Component:
    return rx.hstack(*children, **{"align": "center", "spacing": "3", "width": "100%", "padding": "9px 10px", "border_radius": "8px",
                                   "cursor": "pointer", "_hover": {"background": "var(--gray-a3)"}, **kw})


def date_box(value, item, save, **kw) -> rx.Component:
    """Saved when it holds a whole date; cleared when you leave it empty."""
    return rx.input(default_value=value, key=item, type="date", on_change=lambda v: save(v, False), on_blur=lambda v: save(v, True), **kw)


def box(done, on_click, colour=PEACH) -> rx.Component:
    """The square you tick."""
    return rx.el.button(rx.cond(done, rx.icon("check", size=13, color=C["ink"])), type="button", on_click=on_click, aria_label="Done",
                        style={"width": "20px", "height": "20px", "borderRadius": "6px", "flexShrink": "0", "display": "flex", "cursor": "pointer",
                               "alignItems": "center", "justifyContent": "center", "border": f"2px solid {colour}",
                               "background": rx.cond(done, colour, "transparent")})


# ── the next 30 days ──────────────────────────────────────────────────────

def item(x: Ahead) -> rx.Component:
    return line(
        rx.cond(x.kind == "task", box(False, S.tick(x.id, True).stop_propagation),
                rx.icon("send", size=17, color=PEACH, flex_shrink="0", margin_x="1px")),
        rx.vstack(rx.text(x.title, size="2", weight="medium"), small(x.about), spacing="0", min_width="0", flex="1"),
        rx.vstack(rx.text(x.when, size="2", weight="medium", color=rx.cond(x.late, C["red"], "var(--gray-12)"), white_space="nowrap"),
                  small(x.away, white_space="nowrap", color=rx.cond(x.late, C["red"], "var(--gray-10)")), spacing="0", align="end"),
        on_click=S.open_item(x.kind, x.id))


def chip(o: Opp, icon: str, colour) -> rx.Component:
    return rx.hstack(rx.icon(icon, size=13, color=colour, flex_shrink="0"), rx.text(o.name, size="1", truncate=True), align="center",
                     spacing="2", padding="5px 11px", border_radius="999px", background="var(--gray-a3)", cursor="pointer", max_width="100%",
                     _hover={"background": "var(--gray-a4)"}, on_click=S.open_opp(o.id))


def aside(title, note: str, found, icon: str, colour) -> rx.Component:
    return rx.cond(found.length() > 0, rx.vstack(
        rx.text(title, size="2", weight="bold", color=colour), small(note),
        rx.hstack(rx.foreach(found, lambda o: chip(o, icon, colour)), spacing="2", wrap="wrap", width="100%"), spacing="2", width="100%"))


def top() -> rx.Component:
    return card(rx.grid(
        rx.vstack(
            rx.hstack(rx.text("To do", size="4", weight="bold"), small("next 30 days"), align="baseline", spacing="2", padding_x="10px"),
            rx.cond(S.items.length() > 0, rx.vstack(rx.foreach(S.items, item), spacing="0", width="100%"),
                    rx.text("Nothing with a date. Add a task, or give an application your own day.", size="2", color="var(--gray-10)",
                            padding_x="10px")),
            rx.box(rx.button(rx.icon("plus", size=15), "Add a task", size="2", variant="soft", color_scheme="gray", on_click=S.new_task_window("")), padding="6px 10px 0"),
            spacing="2", width="100%", min_width="0"),
        rx.cond((S.missed.length() > 0) | (S.undated.length() > 0), rx.vstack(
            aside(S.missed.length().to_string() + rx.cond(S.missed.length() == 1, " deadline passed", " deadlines passed"),
                  "Still open here: close them, or correct the date", S.missed, "circle-alert", C["red"]),
            aside(S.undated_count.to_string() + " to apply, without your own day", "When do you want to send them? The nearest ones:", S.undated,
                  "calendar-plus", C["amber"]),
            spacing="4", width="100%", min_width="0")),
        grid_template_columns=rx.breakpoints(initial="1fr", md="3fr 2fr"), gap="var(--space-5)", width="100%"),
        width="100%", border_top=f"3px solid {PEACH}")


# ── the three tiles ───────────────────────────────────────────────────────

def tile(view: str, icon: str, colour: str, label: str, value, note) -> rx.Component:
    chosen = S.view == view
    return rx.box(rx.vstack(
        rx.hstack(rx.box(rx.icon(icon, size=15, color=colour), class_name="pa-wide", flex_shrink="0"),
                  rx.text(label, size="2", weight="medium", color=rx.cond(chosen, "var(--gray-12)", "var(--gray-11)")),
                  align="center", spacing="2", width="100%"),
        rx.hstack(rx.text(value, size="5", weight="bold", line_height="1"), small(note, white_space="nowrap"), align="baseline", spacing="2",
                  wrap="wrap", row_gap="4px"), spacing="2", min_width="0", width="100%"),
        class_name="pa-tile", on_click=S.show(view), id=f"pa-view-{view}", role="tab", custom_attrs={"aria-selected": chosen}, cursor="pointer",
        padding="12px 14px", border_radius="var(--radius-4)", background=rx.cond(chosen, colour + "1c", "transparent"), border="1px solid",
        border_color=rx.cond(chosen, colour, C["line"]), _hover={"border_color": colour}, transition="border-color 120ms, background 120ms")


def tiles() -> rx.Component:
    def area(key: str, icon: str, colour: str, title: str) -> rx.Component:
        ready = S.counts[f"{key}:apply"]
        return tile(key, icon, colour, title, S.counts[key], rx.cond(ready > 0, ready.to_string() + " to apply", "open"))
    return rx.grid(
        area("university", "graduation-cap", PEACH, "University"),
        area("jobs", "briefcase", C["green"], "Jobs and internships"),
        area("programs", "award", C["amber"], "Programs"),
        tile("people", "users", C["azure"], "People", S.people_count, rx.cond(S.to_write > 0, S.to_write.to_string() + " to write to", "")),
        columns=rx.breakpoints(initial="2", md="4"), width="100%", role="tablist", class_name="pa-tiles", gap="12px")


# ── applications ──────────────────────────────────────────────────────────

def kinds() -> rx.Component:
    def one(k: Kind) -> rx.Component:
        on = S.kind == k.key
        return rx.hstack(rx.box(width="8px", height="8px", border_radius="50%", background=k.colour), rx.text(k.label, size="2"), small(k.count),
                         align="center", spacing="2", padding="6px 14px", border_radius="999px", cursor="pointer", border="1px solid",
                         border_color=rx.cond(on, k.colour, C["line"]), background=rx.cond(on, "var(--gray-a3)", "transparent"),
                         on_click=S.pick_kind(k.key))
    return rx.cond(S.kinds.length() > 1, rx.hstack(rx.foreach(S.kinds, one), spacing="2", wrap="wrap"))


def switch(options) -> rx.Component:
    """A row of choices, one at a time."""
    return rx.hstack(options, class_name="pa-switch", role="tablist", spacing="1", padding="4px", border_radius="10px", background="var(--gray-a2)",
                     border=f"1px solid {C['line']}", width="fit-content", max_width="100%", overflow_x="auto")


def choice(text, count, on, pick) -> rx.Component:
    return rx.hstack(rx.text(text, size="2", weight=rx.cond(on, "bold", "regular"), white_space="nowrap"), small(count), align="center", spacing="2",
                     padding="6px 14px", border_radius="7px", cursor="pointer", flex_shrink="0", role="tab", custom_attrs={"aria-selected": on},
                     background=rx.cond(on, soft(PEACH, "26"), "transparent"), on_click=pick)


def intakes() -> rx.Component:
    """Which start: the timeline above has them all, the applications below only the chosen one."""
    return rx.cond(S.intakes.length() > 0, switch(rx.fragment(
        rx.foreach(S.intakes, lambda k: choice(k.label, k.count, S.intake == k.key, S.pick_intake(k.key))),
        choice("All", S.counts["university"], S.intake == "", S.pick_intake("")))))


def month(m: Month) -> rx.Component:
    def mark(o: Mark) -> rx.Component:
        return rx.hstack(rx.box(width="3px", align_self="stretch", border_radius="2px", background=o.colour, flex_shrink="0"),
                         rx.vstack(rx.text(o.org, " ", rx.text.span(o.kind, color=o.colour), size="1", line_height="1.25", weight="medium"),
                                   small(o.when, line_height="1.25"),
                                   small(o.label, line_height="1.25", color=rx.cond(o.yours, C["green"], "var(--gray-11)")), spacing="0", min_width="0"),
                         align="center", spacing="2", padding="5px 7px", border_radius="6px", background="var(--gray-a3)", cursor="pointer", width="100%",
                         title=o.name + ", " + o.label + ": " + o.when, _hover={"background": "var(--gray-a4)"}, on_click=S.open_opp(o.id))
    return rx.vstack(
        rx.hstack(rx.text(m.label, size="1", weight=rx.cond(m.now, "bold", "regular"), color=rx.cond(m.now, PEACH, "var(--gray-11)")),
                  small(m.year), spacing="1"),
        rx.box(width="100%", height="2px", background=rx.cond(m.now, PEACH, C["line"])),
        rx.foreach(m.marks, mark), spacing="2", flex="1 0 112px", min_width="112px")


def by_when(o: Opp) -> rx.Component:
    """The date in one short line, in the colour of how near it is."""
    colour = rx.cond(o.late | o.missed, C["red"], rx.cond(o.soon, C["amber"], "var(--gray-11)"))
    text = rx.cond(o.missed, "Closed " + o.deadline_label,
                   rx.cond(o.date != "", rx.cond(o.round != "", o.round + ": ", "") + o.date_label + ", " + o.away, rx.cond(o.applied != "", "Sent " + o.applied, "No date yet")))
    return rx.hstack(rx.icon(rx.cond(o.yours, "calendar-check", "calendar"), size=13, color=colour, flex_shrink="0"),
                     rx.text(text, size="1", weight="medium", color=colour), align="center", spacing="2",
                     title=rx.cond(o.yours, "The day you chose", "Final deadline"))


def progress(done, total, colour) -> rx.Component:
    return rx.box(rx.box(width=(100 * done / total).to_string() + "%", height="100%", background=colour, border_radius="3px"),
                  width="100%", height="5px", border_radius="3px", background="var(--gray-a4)", overflow="hidden")


def clamp(lines: int) -> dict:
    return {"display": "-webkit-box", "WebkitLineClamp": str(lines), "WebkitBoxOrient": "vertical", "overflow": "hidden"}


def bars(n) -> rx.Component:
    """How hard to get in: one bar easy, two medium, three hard."""
    colour = rx.match(n, (1, C["green"]), (2, C["amber"]), (3, C["red"]), "var(--gray-8)")
    return rx.hstack(*[rx.box(width="4px", height=f"{4 + 3 * i}px", border_radius="1px", background=rx.cond(n >= i, colour, "var(--gray-a5)"))
                       for i in (1, 2, 3)], spacing="1", align="end", flex_shrink="0")


def square(o: Opp) -> rx.Component:
    """One application: where, what, by when, how much is ready, and your note. The rest is on its page."""
    return card(rx.vstack(
        rx.hstack(rx.cond(o.flag != "", rx.text(o.flag, font_size="17px", line_height="1.2", flex_shrink="0", title=o.place)),
                  rx.vstack(rx.text(rx.cond(o.org != "", o.org_short, o.detail), size="3", weight="bold", line_height="1.25", style=clamp(2)),
                            rx.text(o.kind, size="3", weight="bold", line_height="1.25", color=o.kind_colour), spacing="0", min_width="0"), rx.spacer(),
                  rx.cond(o.effort > 0, rx.box(bars(o.effort), title=o.hard + " to get in", padding_top="4px")),
                  align="start", spacing="2", width="100%"),
        rx.cond((o.org != "") & (o.detail != ""), rx.text(o.detail, size="2", color="var(--gray-11)", line_height="1.35", style=clamp(2))),
        by_when(o),
        rx.cond((S.intake == "") & (o.intake_label != "") & (S.view == "university"), small("Starts " + o.intake_label)),
        rx.cond(o.fit != "", small(o.fit + " fit", color=rx.cond(o.fit == "High", C["amber"], "var(--gray-11)"))),
        rx.cond(o.needed > 0, rx.hstack(rx.box(progress(o.ready, o.needed, o.kind_colour), flex="1"), small(o.ready.to_string() + "/" + o.needed.to_string()),
                                        align="center", spacing="2", width="100%", padding_top="2px", title="Ready: " + o.ready.to_string() + " of " + o.needed.to_string())),
        rx.cond(o.notes != "", rx.text(o.notes, size="1", color="var(--gray-10)", style=clamp(2))),
        spacing="2", width="100%"),
        padding="12px 14px", min_width="0", height="100%", border_top=f"3px solid {o.kind_colour}", cursor="pointer",
        transition="transform 120ms, border-color 120ms", _hover={"transform": "translateY(-2px)", "border_color": o.kind_colour},
        on_click=S.open_opp(o.id), title=o.kind)


def row(o: Opp) -> rx.Component:
    """One you're only watching: a line is enough."""
    return line(rx.box(width="8px", height="8px", border_radius="50%", background=o.kind_colour, flex_shrink="0"),
                rx.text(rx.cond(o.org != "", o.org_short, o.detail), " ", rx.text.span(o.kind, color=o.kind_colour), size="2", weight="medium", truncate=True, flex_shrink="0", max_width="70%"),
                rx.cond((o.org != "") & (o.detail != ""), rx.box(small(o.detail, truncate=True), class_name="pa-wide", min_width="0")), rx.spacer(),
                rx.cond(o.missed, small("closed " + o.deadline_label, color=C["red"], white_space="nowrap"),
                        small(rx.cond(o.date != "", o.date_label, "no date"), white_space="nowrap", color=rx.cond(o.soon, C["amber"], "var(--gray-10)"))),
                on_click=S.open_opp(o.id), padding="7px 10px")


def stage(g: OppGroup) -> rx.Component:
    head = rx.hstack(rx.box(width="9px", height="9px", border_radius="50%", background=g.colour), rx.text(g.title, size="3", weight="bold"),
                     small(g.opps.length()), align="center", spacing="2")
    return rx.cond(
        g.key == "watching",
        card(rx.vstack(
            rx.hstack(head, rx.spacer(), rx.icon(rx.cond(S.watching_open | (S.stages.length() == 1), "chevron-up", "chevron-down"), size=16), align="center", width="100%",
                      padding_x="10px", cursor="pointer", on_click=S.toggle_watching),
            rx.cond(S.watching_open | (S.stages.length() == 1), rx.grid(rx.foreach(g.opps, row), width="100%", column_gap="12px",
                                             grid_template_columns="repeat(auto-fill, minmax(min(100%, 420px), 1fr))")),
            spacing="2", width="100%"), padding="14px 10px", width="100%"),
        rx.vstack(head, rx.grid(rx.foreach(g.opps, square), gap="12px", width="100%",
                                grid_template_columns="repeat(auto-fill, minmax(min(100%, 215px), 1fr))"), spacing="3", width="100%", padding_top="6px"))


def sent() -> rx.Component:
    def way(w: Way) -> rx.Component:
        return rx.hstack(
            rx.text(w.label, size="1", width="74px", flex_shrink="0", color="var(--gray-11)"),
            rx.box(rx.box(width=w.width, height="14px", background="var(--gray-a4)", border_radius="4px", min_width="3px"),
                   rx.box(width=w.part, height="14px", background=soft(PEACH, "b0"), border_radius="4px", position="absolute", top="0", left="0"),
                   position="relative", flex="1", min_width="0"),
            small(w.answers.to_string() + " of " + w.sent.to_string(), width="62px", text_align="right", flex_shrink="0"),
            align="center", spacing="3", width="100%")

    def number(value, text: str) -> rx.Component:
        return rx.vstack(rx.text(value, size="6", weight="bold", line_height="1"), small(text), spacing="1")
    return rx.cond(S.sent > 0, card(rx.vstack(
        rx.hstack(rx.text("What came of the ones you sent", size="3", weight="bold")),
        rx.hstack(number(S.sent, "sent"), number(S.answers, "answers"), number(S.offers, "offers"), spacing="6"),
        rx.vstack(rx.foreach(S.ways, way), spacing="2", width="100%"),
        small("Orange: the ones that got an answer, also a no"), spacing="4", width="100%"), width="100%"))


def applications() -> rx.Component:
    return rx.vstack(
        kinds(),
        rx.cond(S.dated, card(rx.hstack(rx.foreach(S.months, month), spacing="2", align="start", width="100%", overflow_x="auto"), width="100%", padding="14px 16px")),
        intakes(),
        rx.cond(S.stages.length() == 0, rx.text("Nothing open here. New adds one.", size="2", color="var(--gray-10)")),
        rx.foreach(S.stages, stage), sent(), spacing="4", width="100%", align="stretch")


# ── people and organizations ──────────────────────────────────────────────

def face(p) -> rx.Component:
    return rx.center(rx.text(p.initials, size="1", weight="bold", color=C["azure"]), width="34px", height="34px", border_radius="50%",
                     background=soft(C["azure"], "22"), flex_shrink="0")


def person(p: Person) -> rx.Component:
    return line(
        face(p),
        rx.vstack(rx.text(p.name, size="2", weight="medium", truncate=True, width="100%"),
                  rx.cond(p.task != "", small(p.task, color=rx.cond(p.task_late, C["red"], C["amber"])),
                          rx.cond(p.helps.length() > 0, small("Could help with " + p.helps[0]),
                                  small(rx.cond(p.org != "", p.org, p.role), truncate=True, width="100%"))),
                  spacing="0", min_width="0", flex="1"),
        small(rx.cond(p.task_when != "", p.task_when, p.last), white_space="nowrap", color=rx.cond(p.quiet, C["amber"], "var(--gray-10)")),
        on_click=S.open_person(p.id))


def group_card(title, count, body) -> rx.Component:
    return card(rx.vstack(rx.hstack(rx.text(title, size="3", weight="bold"), small(count), align="center", spacing="2", padding_x="10px"),
                          rx.grid(body, grid_template_columns="repeat(auto-fill, minmax(min(100%, 300px), 1fr))", width="100%", column_gap="12px"),
                          spacing="2", width="100%"), padding="14px 10px", width="100%")


def people() -> rx.Component:
    def one(g: PeopleGroup) -> rx.Component:
        return group_card(g.title, g.people.length(), rx.foreach(g.people, person))
    return rx.vstack(rx.foreach(S.people_groups, one), small("Orange date: someone you know, and more than three months without a word"),
                     spacing="4", width="100%", align="stretch")


def org(x: Org) -> rx.Component:
    return line(
        rx.cond(x.flag != "", rx.text(x.flag, font_size="22px", line_height="1", flex_shrink="0"),
                rx.icon("building-2", size=18, color="var(--gray-9)", flex_shrink="0", margin_x="2px")),
        rx.vstack(rx.text(x.name, size="2", weight="medium", truncate=True, width="100%"),
                  rx.hstack(
                      rx.cond(x.open > 0, small(x.open.to_string() + " open", color=PEACH)),
                      rx.cond(x.sent > 0, small(x.sent.to_string() + " sent, " + x.history, color=rx.cond(x.won, C["green"], "var(--gray-10)"))),
                      rx.cond(x.people.length() > 0, small("you know " + x.people.length().to_string(), color=C["azure"])),
                      rx.cond((x.open == 0) & (x.sent == 0) & (x.people.length() == 0), small(x.kind)),
                      column_gap="10px", row_gap="0", wrap="wrap"), spacing="0", min_width="0", flex="1"),
        on_click=S.open_org(x.id))


def organizations() -> rx.Component:
    def one(g: OrgGroup) -> rx.Component:
        return group_card(g.title, g.orgs.length(), rx.foreach(g.orgs, org))
    return rx.vstack(rx.foreach(S.org_groups, one), spacing="4", width="100%", align="stretch")


def contacts() -> rx.Component:
    return rx.vstack(
        switch(rx.fragment(choice("People", S.people_count, S.contacts == "people", S.show_contacts("people")),
                           choice("Organizations", S.org_count, S.contacts == "orgs", S.show_contacts("orgs")))),
        rx.cond(S.contacts == "orgs", organizations(), people()), spacing="4", width="100%", align="stretch")


# ── the windows ───────────────────────────────────────────────────────────

def label(text: str) -> rx.Component:
    return rx.text(text, size="1", color="var(--gray-11)")


def window_head(title, sub, url) -> rx.Component:
    return rx.hstack(
        rx.vstack(rx.dialog.title(title, size="5", margin="0", line_height="1.25"), sub, spacing="1", min_width="0", flex="1"),
        rx.cond(url != "", rx.link(rx.icon("external-link", size=15), href=url, is_external=True, color="var(--gray-11)",
                                   title="Open in Notion", display="flex", padding_top="4px")),
        rx.dialog.close(rx.icon_button(rx.icon("x", size=17), variant="ghost", color_scheme="gray", aria_label="Close")),
        align="start", spacing="4", width="100%")


def todo_line(t: Todo) -> rx.Component:
    return rx.hstack(
        box(t.done, S.tick(t.id, ~t.done)),
        rx.text(t.title, size="2", flex="1", min_width="0", cursor="pointer", on_click=S.open_task(t.id), _hover={"text_decoration": "underline"},
                color=rx.cond(t.done, "var(--gray-9)", "var(--gray-12)"),
                text_decoration=rx.cond(t.done, "line-through", "none")),
        rx.cond(t.waiting, small("waiting")), small(t.when, color=rx.cond(t.late, C["red"], "var(--gray-10)"), white_space="nowrap"),
        align="center", spacing="3", width="100%")


def tasks(found, who: str, extra=None) -> rx.Component:
    return rx.vstack(
        rx.hstack(rx.text("Tasks", size="2", weight="bold"), rx.spacer(), extra or rx.fragment(), width="100%", align="center"),
        rx.foreach(found, todo_line),
        rx.form(rx.hstack(
            rx.input(value=S.new_task, on_change=lambda v: S.set_text("new_task", v), placeholder="Add a task", size="2", flex="1", min_width="0"),
            rx.input(value=S.new_due, on_change=lambda v: S.set_text("new_due", v), type="date", size="2", width="138px", aria_label="By when"),
            rx.icon_button(rx.icon("plus", size=15), type="submit", variant="soft", color_scheme="gray", loading=S.busy, aria_label="Add"),
            rx.icon_button(rx.icon("maximize-2", size=14), type="button", variant="soft", color_scheme="gray", on_click=S.new_task_window(who or "opp"),
                           aria_label="Add with more details", title="With more details"),
            spacing="2", width="100%"), on_submit=lambda _: S.add_task(who), width="100%"), spacing="2", width="100%")


def stage_buttons() -> rx.Component:
    def one(key: str, title: str, colour: str, on) -> rx.Component:
        return rx.el.button(title, type="button", on_click=S.move(key), aria_pressed=on, style={
            "flex": "1 1 auto", "padding": "8px 7px", "borderRadius": "8px", "cursor": "pointer", "fontSize": "12.5px", "whiteSpace": "nowrap",
            "fontWeight": rx.cond(on, "600", "400"), "color": rx.cond(on, colour, "var(--gray-11)"),
            "background": rx.cond(on, soft(colour, "26"), "var(--gray-a2)"),
            "border": rx.cond(on, f"1px solid {soft(colour, '80')}", "1px solid transparent")})
    closed = {"ACCEPTED": C["green"], "DECLINED": C["sand"], "REJECTED": C["red"]}
    return rx.vstack(
        rx.hstack(*[one(k, t, c, S.o.stage == k) for k, t, _, c in STAGES], spacing="1", wrap="wrap", width="100%"),
        rx.hstack(small("Closed:"), *[one(k, t, closed[k], S.o.status == k) for k, t in CLOSED], spacing="1", wrap="wrap", width="100%", align="center"),
        spacing="2", width="100%")


def priority_buttons() -> rx.Component:
    """Which ones come first. A second tap takes it off."""
    def one(key: str, title: str, colour: str) -> rx.Component:
        on = S.o.priority == key
        return rx.el.button(title, type="button", on_click=S.set_field("Priority", rx.cond(on, "", key)), aria_pressed=on, style={
            "flex": "1 1 auto", "padding": "8px 7px", "borderRadius": "8px", "cursor": "pointer", "fontSize": "12.5px",
            "fontWeight": rx.cond(on, "600", "400"), "color": rx.cond(on, colour, "var(--gray-11)"),
            "background": rx.cond(on, soft(colour, "26"), "var(--gray-a2)"),
            "border": rx.cond(on, f"1px solid {soft(colour, '80')}", "1px solid transparent")})
    return rx.vstack(label("Priority"), rx.hstack(*[one(k, t, c) for k, t, _, c in PRIORITIES], spacing="1", width="100%"), spacing="1", width="100%")


def fact(icon: str, text, show) -> rx.Component:
    return rx.cond(show, rx.hstack(rx.icon(icon, size=14, color="var(--gray-10)", flex_shrink="0"), rx.text(text, size="2"), align="center", spacing="2"))


def task_window() -> rx.Component:
    """A task with all its details: a new one, or one you clicked."""
    def pill_button(text, on, press, colour=PEACH, **kw) -> rx.Component:
        return rx.el.button(text, type="button", on_click=press, aria_pressed=on, style={
            "padding": "6px 12px", "borderRadius": "999px", "cursor": "pointer", "fontSize": "12.5px", "textAlign": "left", "maxWidth": "100%",
            "color": rx.cond(on, "var(--gray-12)", "var(--gray-11)"), "background": rx.cond(on, soft(colour, "30"), "var(--gray-a2)"),
            "border": rx.cond(on, f"1px solid {colour}", f"1px solid {C['line']}")}, **kw)

    def opp(o: Opp) -> rx.Component:
        return pill_button(rx.fragment(rx.cond(o.org != "", o.org_short, o.detail), " ", rx.text.span(o.kind, color=o.kind_colour),
                                       rx.cond((o.org != "") & (o.detail != ""), rx.text.span(" · " + o.detail, color="var(--gray-10)"))),
                           S.t_opps.contains(o.id), S.toggle_task_opp(o.id), title=o.name)

    def pick(text: str, which) -> rx.Component:
        return rx.text(text, size="1", color=PEACH, cursor="pointer", _hover={"text_decoration": "underline"}, on_click=S.pick_task_opps(which), role="button")
    links = rx.vstack(
        rx.hstack(label("For which applications"), small(S.t_opps.length().to_string() + " chosen"), rx.spacer(),
                  pick("All to apply", "all"), rx.foreach(S.t_intakes, lambda k: pick(k.label, k.key)), pick("None", ""),
                  column_gap="12px", row_gap="2px", wrap="wrap", width="100%", align="center"),
        rx.flex(rx.foreach(S.quick_opps, opp), wrap="wrap", gap="6px", width="100%", max_height="190px", overflow_y="auto"),
        rx.cond(S.t_others > 0, small("Also linked to " + S.t_others.to_string() + " closed")), spacing="2", width="100%")
    people = rx.vstack(
        label("For which people"),
        rx.flex(rx.foreach(S.t_people, lambda p: rx.hstack(rx.text(p.name, size="2"), rx.icon("x", size=13, color="var(--gray-10)"), align="center", spacing="1",
                                                           padding="5px 10px", border_radius="999px", background=soft(C["azure"], "26"), cursor="pointer",
                                                           on_click=S.drop_task_person(p.id), title="Take off", role="button")),
                rx.el.select(rx.el.option("Add a person…", value=""),
                             rx.foreach(S.people_groups, lambda g: rx.fragment(rx.foreach(g.people, lambda p: rx.el.option(p.name, value=p.id)))),
                             value="", on_change=S.add_task_person, aria_label="Add a person",
                             style={"background": "var(--gray-a2)", "color": "var(--gray-12)", "border": f"1px solid {C['line']}", "borderRadius": "6px",
                                    "height": "32px", "fontSize": "13px", "padding": "0 8px", "maxWidth": "190px"}), wrap="wrap", gap="6px", align="center"),
        spacing="2", width="100%")
    return rx.dialog.root(rx.dialog.content(
        rx.hstack(rx.dialog.title(rx.cond(S.t_id == "", "New task", "Task"), size="5", margin="0"), rx.spacer(),
                  rx.cond(S.t_url != "", rx.link(rx.icon("external-link", size=15), href=S.t_url, is_external=True, color="var(--gray-11)", title="Open in Notion", display="flex")),
                  align="center", width="100%", padding_bottom="14px"),
        rx.vstack(
            rx.vstack(label("What you have to do"), rx.input(value=S.t_title, on_change=lambda v: S.set_task("title", v), size="3", width="100%",
                                                              placeholder="Ask for a reference letter", aria_label="What you have to do"), spacing="1", width="100%"),
            rx.flex(rx.vstack(label("By when"), rx.input(value=S.t_due, on_change=lambda v: S.set_task("due", v), type="date", width="150px", aria_label="By when"), spacing="1"),
                    rx.vstack(label("How important"), rx.hstack(*[pill_button(t, S.t_importance == k, S.set_task("importance", k), c) for k, t, c in (
                        ("LOW", "Low", C["muted"]), ("NORMAL", "Normal", C["azure"]), ("HIGH", "High", C["red"]))], spacing="1"), spacing="1"),
                    rx.vstack(label("Is it up to you?"), pill_button("Waiting for someone", S.t_waiting, S.toggle_waiting, C["amber"]), spacing="1"),
                    wrap="wrap", gap="14px 20px"),
            links, people,
            rx.vstack(label("Notes"), rx.cond(S.t_reading & (S.t_problem == ""), rx.hstack(rx.spinner(size="1"), small("Reading them in Notion…"), align="center", spacing="2"),
                      rx.text_area(value=S.t_notes, on_change=lambda v: S.set_task("notes", v), rows="4", width="100%", disabled=S.t_reading, aria_label="Notes",
                                   placeholder="What to write or say, links, what they answered")), spacing="1", width="100%"),
            rx.cond(S.t_problem != "", rx.text(S.t_problem, size="2", color=C["red"])),
            spacing="4", width="100%"),
        rx.hstack(rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")),
                  rx.cond(S.t_id != "", rx.button("Not needed any more", variant="ghost", color_scheme="gray", on_click=S.drop_task, disabled=S.busy, margin_left="8px")), rx.spacer(),
                  rx.button(rx.cond(S.t_id == "", "Add", "Save"), on_click=S.save_task, loading=S.busy), width="100%", padding_top="18px", align="center"),
        max_width="620px", background=C["box"], on_open_auto_focus=rx.prevent_default), open=S.task_open, on_open_change=S.set_task_open)


def person_window() -> rx.Component:
    p = S.p

    def talk(t: Talk) -> rx.Component:
        return rx.hstack(rx.text(t.title, size="2", flex="1", min_width="0"), small(t.when, white_space="nowrap"), width="100%", align="center")
    return rx.dialog.root(rx.dialog.content(rx.vstack(
        window_head(p.name, rx.text(p.role + rx.cond((p.role != "") & (p.org != ""), ", ", "") + p.org, size="2", color="var(--gray-11)"), p.url),
        rx.cond(p.summary != "", rx.text(p.summary, size="2")),
        rx.hstack(fact("clock", "Last contact " + p.last, p.last != ""), fact("handshake", p.how, p.how != ""),
                  rx.cond(p.email != "", rx.link(rx.hstack(rx.icon("mail", size=14), rx.text(p.email, size="2"), spacing="2", align="center"),
                                                 href="mailto:" + p.email, color=C["azure"])), column_gap="18px", row_gap="6px", wrap="wrap"),
        rx.cond(p.helps.length() > 0, rx.vstack(rx.text("Could help with", size="2", weight="bold"), rx.foreach(p.helps, lambda h: rx.text(
            h, size="2", color=PEACH, cursor="pointer", _hover={"text_decoration": "underline"}, on_click=S.open_opp_named(h))), spacing="1", width="100%")),
        tasks(S.p_todo, "person"),
        rx.cond(p.talks.length() > 0, rx.vstack(rx.text("You and them", size="2", weight="bold"), rx.foreach(p.talks, talk), spacing="2", width="100%")),
        spacing="4", width="100%"), max_width="520px", background=C["box"], on_open_auto_focus=rx.prevent_default),
        open=S.person_open, on_open_change=S.set_person_open)


def org_window() -> rx.Component:
    g = S.g

    def one(o: Opp) -> rx.Component:
        return rx.hstack(rx.text(o.name, size="2", flex="1", min_width="0"), pill(o.stage_label, o.colour), align="center", spacing="3", width="100%",
                         cursor="pointer", padding="6px 8px", border_radius="8px", _hover={"background": "var(--gray-a3)"}, on_click=S.open_opp(o.id))
    return rx.dialog.root(rx.dialog.content(rx.vstack(
        window_head(g.name, rx.text(g.kind + rx.cond(g.place != "", " · " + g.place, ""), size="2", color="var(--gray-11)"), g.url),
        rx.cond(g.site != "", rx.link(rx.text("Website", size="2"), href=g.site, is_external=True, color=C["teal"])),
        rx.cond(g.people.length() > 0, rx.vstack(rx.text("Who you know there", size="2", weight="bold"), rx.hstack(rx.foreach(g.people, lambda n: rx.box(
            rx.text(n, size="2"), padding="5px 12px", border_radius="999px", background="var(--gray-a3)", cursor="pointer",
            _hover={"background": "var(--gray-a4)"}, on_click=S.open_person_named(n))), spacing="2", wrap="wrap"), spacing="2", width="100%")),
        rx.cond(g.opps.length() > 0, rx.vstack(rx.text("Your applications", size="2", weight="bold"), rx.vstack(rx.foreach(g.opps, one), spacing="0", width="100%"),
                                               spacing="2", width="100%"), rx.text("No applications yet", size="2", color="var(--gray-10)")),
        spacing="4", width="100%"), max_width="540px", background=C["box"], on_open_auto_focus=rx.prevent_default),
        open=S.org_open, on_open_change=S.set_org_open)


def form_window() -> rx.Component:
    def field(title: str, name: str, value, **kw) -> rx.Component:
        return rx.vstack(label(title), rx.input(value=value, on_change=lambda v: S.set_text(name, v), width="100%", **kw), spacing="1", width="100%")
    return rx.dialog.root(rx.dialog.content(
        rx.dialog.title("New application", size="5"),
        rx.vstack(
            field("What", "f_name", S.f_name, size="3", placeholder="MPhil in…, internship at…"),
            rx.grid(rx.vstack(label("Kind"), rx.select.root(rx.select.trigger(width="100%"), rx.select.content(
                        *[rx.select.item(t, value=k) for k, t in CATEGORIES.items()]), value=S.f_category,
                        on_change=lambda v: S.set_text("f_category", v)), spacing="1"),
                    field("Where", "f_org", S.f_org, placeholder="Organization", list="pa-orgs"),
                    field("I want to send it by", "f_apply_by", S.f_apply_by, type="date"), field("Final deadline", "f_deadline", S.f_deadline, type="date"),
                    columns="2", gap="12px", width="100%"),
            field("Link", "f_link", S.f_link, placeholder="https://"), field("Notes", "f_notes", S.f_notes, placeholder="Requirements, referees…"),
            spacing="3", width="100%"),
        rx.hstack(rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")), rx.spacer(),
                  rx.button("Save", on_click=S.save_new, loading=S.busy), width="100%", padding_top="16px"),
        max_width="520px", background=C["box"]), open=S.form_open, on_open_change=S.set_form_open)


def network() -> rx.Component:
    return frame(
        "network",
        page_header("network", "What to apply to, and who can help", rx.cond(S.sample, sample_badge()),
                    rx.button(rx.icon("plus", size=14), "New", size="2", variant="soft", color_scheme="gray", on_click=S.open_form)),
        rx.cond(S.missing, rx.text("Couldn't find Opportunities in Notion: refresh the app, and share the page with the server", size="2", color=C["amber"])),
        rx.el.datalist(rx.foreach(S.org_names, lambda x: rx.el.option(value=x)), id="pa-orgs"),
        top(), tiles(),
        rx.match(S.view, ("people", contacts()), applications()),
        person_window(), org_window(), form_window(), task_window())
