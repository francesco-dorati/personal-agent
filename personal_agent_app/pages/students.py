"""The students of a professor, on the professor's page: who they are, and where you are with them."""
import reflex as rx

from ..layout import card, delete_button
from ..network_state import NetworkState, Student
from ..supervisors_data import STATES
from ..theme import C, soft
from .papers import small
from .supervisors import states, wrote

S = NetworkState


def one(s: Student) -> rx.Component:
    return card(rx.vstack(
        rx.hstack(
            rx.vstack(rx.text(s.name, size="3", weight="bold", line_height="1.25"), rx.cond(s.role != "", rx.text(s.role, size="1", weight="medium", color="var(--gray-11)")),
                      rx.cond(s.works != "", rx.text(s.works, size="2", color="var(--gray-11)", line_height="1.4")), spacing="1", min_width="0", flex="1"),
            rx.cond(s.email != "", rx.link(rx.icon("mail", size=15), href="mailto:" + s.email, color="var(--gray-11)", title=s.email, display="flex", padding_top="3px")),
            rx.cond(s.link != "", rx.link(rx.icon("external-link", size=15), href=s.link, is_external=True, color="var(--gray-11)", title="Website", display="flex", padding_top="3px")),
            rx.icon_button(rx.icon("pencil", size=14), variant="ghost", color_scheme="gray", size="1", title="Change", aria_label="Change " + s.name, on_click=S.open_student(s.id)),
            align="start", spacing="3", width="100%"),
        rx.cond(s.notes != "", rx.text(s.notes, size="2", line_height="1.5", white_space="pre-line", overflow_wrap="anywhere")),
        rx.spacer(),
        rx.flex(states(s), rx.cond(s.wrote != "", small(s.wrote, color=rx.cond(s.quiet, C["amber"], "var(--gray-10)"), title=rx.cond(s.quiet, "No answer for a while: write again, or set No reply", "Last contact"))),
                rx.spacer(), wrote(s), wrap="wrap", align="center", column_gap="14px", row_gap="8px", width="100%"),
        spacing="3", width="100%", height="100%"), class_name="pa-student", padding="14px 16px", min_width="0", height="100%", opacity=rx.cond((s.state == "DECLINED") | (s.state == "NO-REPLY"), "0.6", "1"))


def its_students() -> rx.Component:
    return rx.vstack(
        rx.hstack(rx.text("Students", size="4", weight="bold"), rx.cond(S.v_students.length() > 0, small(S.v_students.length())), rx.cond(S.v_so_far != "", small(S.v_so_far)), rx.spacer(),
                  rx.button(rx.icon("plus", size=14), "Student", size="2", variant="soft", color_scheme="gray", on_click=S.open_student("")), align="center", spacing="3", width="100%"),
        rx.cond(S.v_students.length() > 0, rx.grid(rx.foreach(S.v_students, one), gap="12px", width="100%", grid_template_columns="repeat(auto-fill, minmax(min(100%, 390px), 1fr))"),
                rx.text("Nobody yet. Add one or two to ask how it is to work there.", size="2", color="var(--gray-10)")),
        spacing="3", width="100%")


def student_window() -> rx.Component:
    def text(title: str, name: str, **kw) -> rx.Component:
        return rx.vstack(rx.text(title, size="1", color="var(--gray-11)"), rx.input(value=S.z_form[name], on_change=lambda v: S.set_z(name, v), width="100%", aria_label=title, **kw), spacing="1", width="100%", min_width="0")

    def pill(k: str, t: str, c: str) -> rx.Component:
        on = S.z_form["state"] == k
        return rx.el.button(t, type="button", on_click=S.set_z("state", k), aria_pressed=on, style={"padding": "6px 12px", "borderRadius": "999px", "cursor": "pointer", "fontSize": "12.5px",
                            "color": rx.cond(on, "var(--gray-12)", "var(--gray-11)"), "background": rx.cond(on, soft(c, "30"), "var(--gray-a2)"), "border": rx.cond(on, f"1px solid {c}", f"1px solid {C['line']}")})

    def two(*children) -> rx.Component:
        return rx.grid(*children, columns=rx.breakpoints(initial="1", sm="2"), gap="12px", width="100%")
    return rx.dialog.root(rx.dialog.content(
        rx.hstack(rx.dialog.title(rx.cond(S.z_id == "", "New student of ", "Student of ") + S.v.name, size="5", margin="0"), rx.spacer(),
                  rx.cond(S.z_url != "", rx.link(rx.icon("external-link", size=15), href=S.z_url, is_external=True, color="var(--gray-11)", title="Open in Notion", display="flex")),
                  align="center", width="100%", padding_bottom="14px"),
        rx.vstack(
            two(text("Name", "name"), text("Role", "role", placeholder="MPhil since 2026")),
            text("Works on", "works", placeholder="Their project, in a few words"),
            two(text("Email", "email", placeholder="name@university.edu"), text("Website", "link", placeholder="Their page or LinkedIn")),
            rx.vstack(rx.text("Where you are", size="1", color="var(--gray-11)"), rx.flex(*[pill(*x) for x in STATES], wrap="wrap", gap="4px"), spacing="1"),
            two(text("Last contact", "contacted", type="date")),
            rx.vstack(rx.text("Notes", size="1", color="var(--gray-11)"), rx.text_area(value=S.z_form["notes"], on_change=lambda v: S.set_z("notes", v), rows="5", width="100%", aria_label="Notes",
                                                                                       placeholder="What to ask them, what they answered"), spacing="1", width="100%"),
            rx.cond(S.z_problem != "", rx.text(S.z_problem, size="2", color=C["red"])), spacing="4", width="100%"),
        rx.hstack(rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")), rx.spacer(), rx.cond(S.z_id != "", delete_button("Supervisors", S.z_id, S.z_form["name"])),
                  rx.button(rx.cond(S.z_id == "", "Add", "Save"), on_click=S.save_student, loading=S.busy), width="100%", padding_top="18px", align="center"),
        max_width="560px", background=C["box"], on_open_auto_focus=rx.prevent_default), open=S.z_open, on_open_change=S.set_z_open)
