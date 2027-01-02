"""Deleting: what the window says goes along, and what stays."""
import datetime as dt
import unittest

from personal_agent_app import delete_data as dd, sample


class Delete(unittest.TestCase):
    def setUp(self):
        self.b = sample.network_bundle(dt.date(2027, 1, 10))

    def about(self, database, name):
        return dd.about(self.b, database, "x", name)

    def test_a_supervisor_with_their_papers(self):
        got = self.about("Supervisors", "Prof. Ada Moss")
        self.assertEqual((len(got["extras"]), got["extras_label"]), (4, "Delete 2 students and 2 papers of theirs too"))
        self.assertEqual(self.about("Supervisors", "Tom Reed")["extras_label"], "Delete 1 paper of theirs too")

    def test_a_student(self):
        row = next(r for r in self.b["rows"]["Supervisors"] if r["title"] == "Ben Okoro")
        from personal_agent_app.network_data import _key
        self.assertEqual(dd.about(self.b, "Supervisors", _key(row), "Ben Okoro"), {"extras": [], "extras_label": "", "note": "Their professor stays."})

    def test_two_of_the_same_name(self):
        """Links are by name: the papers could be the other one's."""
        self.b["rows"]["Supervisors"].append({**self.b["rows"]["Supervisors"][0], "page_id": "other"})
        self.assertEqual(self.about("Supervisors", "Prof. Ada Moss")["extras"], [])

    def test_what_stays(self):
        self.assertRegex(self.about("Organizations", "Northbridge University")["note"], r"^\d+ applications?.* without the link\.$")
        self.assertIn("Not needed any more", self.about("Commitments", "Ask the referees")["note"])
        self.assertEqual(self.about("Books", "Dune"), {"extras": [], "extras_label": "", "note": ""})

    def test_a_link_to_something_deleted(self):
        from personal_agent_app.network_data import _names
        self.assertEqual(_names(["(unknown 3fd3920e)", "Mia Novak"]), ["Mia Novak"])


if __name__ == "__main__":
    unittest.main()
