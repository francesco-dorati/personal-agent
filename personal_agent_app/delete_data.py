"""Deleting something for good (Notion keeps it in its trash for 30 days): what the window says about what hangs from it."""
from __future__ import annotations

from .network_data import _key, _names, _props, rows

ONE = {"Supervisors": "supervisor", "People": "person", "Organizations": "organization", "Commitments": "task", "Experiences": "experience", "Books": "book", "Movies": "film",
       "Goals": "goal", "Open Questions": "question"}
# what only makes sense with it: the database, its property, one and many
WITH = {"Supervisors": [("Students", "Student Of", "student", "students"), ("Papers", "Supervisor", "paper", "papers")], "People": [("Reference Letters", "Person", "reference letter", "reference letters")]}
# what stays, without it: the database, its properties, one and many
STAYS = {"People": [("Opportunities", ("People",), "application", "applications"), ("Commitments", ("People",), "task", "tasks"), ("Supervisors", ("Person",), "possible supervisor", "possible supervisors")],
         "Organizations": [("Opportunities", ("Organizations",), "application", "applications"), ("People", ("Organization",), "person", "people"), ("Supervisors", ("Organization",), "possible supervisor", "possible supervisors")]}
NOTES = {"Supervisors": "The applications they were for stay.",
         "Movies": "If it's still in your Letterboxd diary, the next sync can bring it back: delete it there too.",
         "Commitments": "To keep a trace of it, choose Not needed any more instead."}


def _linked(bundle: dict | None, database: str, props: tuple, name: str) -> list[str]:
    return [_key(r) for r in rows(bundle, database) if any(name in _names(_props(r).get(p)) for p in props)]


def about(bundle: dict | None, database: str, item: str, name: str) -> dict:
    """{extras: [database, id] of what can go with it, extras_label, note}. Links are by name: with two of the same name nothing goes along."""
    row = next((r for r in rows(bundle, database) if _key(r) == item), None)
    if database == "Supervisors" and row and (_props(row).get("Student Of") or _props(row).get("Role")):
        return {"extras": [], "extras_label": "", "note": "Their professor stays."}
    alone = sum((r.get("title") or "") == name for r in rows(bundle, database)) == 1
    extras, label, note = [], "", []
    if alone and database in WITH:
        said = []
        for other, prop, one, many in WITH[database]:
            other = "Supervisors" if other == "Students" else other           # (they're in the same database)
            found = _linked(bundle, other, (prop,), name)
            extras += [[other, x] for x in found]
            said += [f"{len(found)} {one if len(found) == 1 else many}"] if found else []
        label = f"Delete {' and '.join(said)} of theirs too" if extras else ""
    if alone:
        found = [(len(_linked(bundle, other, props, name)), one, many) for other, props, one, many in STAYS.get(database, [])]
        parts = [f"{n} {one if n == 1 else many}" for n, one, many in found if n]
        if parts:
            many = len(parts) > 1 or not parts[0].startswith("1 ")
            note.append(f"{', '.join(parts[:-1]) + ' and ' + parts[-1] if len(parts) > 1 else parts[0]} linked to it {'stay' if many else 'stays'}, without the link.")
    if database in NOTES:
        note.append(NOTES[database])
    return {"extras": extras, "extras_label": label, "note": " ".join(note)}
