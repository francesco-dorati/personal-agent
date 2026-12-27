"""The shape of an opportunity's page: an agent's text that doesn't follow it is refused."""
import types
import unittest
from unittest import mock

import test_proposals as tp
from personal_agent import guide, page_shape, server

OPPS = "0e" * 16
DATED = ("Deadline", "Start Date", "Apply By")
SELECTS = {"Category": ["MPHIL", "JOB"], "Status": ["WATCHING", "TO-APPLY"], "Priority": ["FIRST"]}
GOOD = """## What it is
2 years, a research master.
## Dates
- Round 2: 12 Jan 2027
## Requirements
- [ ] IELTS 6.5 (5.5 each part)
## Documents
- [ ] CV
## Money
- Stipend: 2,000 / month
## Links
- [Apply](https://example.org/apply)"""


class Shape(unittest.TestCase):
    def test_the_shape_itself_passes(self):
        self.assertEqual(page_shape.problems(page_shape.SHAPE, True), [])
        self.assertEqual(page_shape.problems(GOOD, True), [])

    def test_what_is_refused(self):
        for text, says in ((GOOD + "\n## Useful info\nx", "not one of the headings"), ("Hello\n" + GOOD, "above the first heading"),
                           (GOOD.replace("- [ ] CV", "- [ ] CV\n- [ ] IELTS certificate: 6.5\n- [ ] IELTS"), "says again"),
                           (GOOD.replace("- [ ] CV", "- CV"), "a box to tick"), (GOOD.replace("- [Apply](https://example.org/apply)", "- https://example.org"), "a named link"),
                           (GOOD.replace("- Round 2: 12 Jan 2027", ""), "`Dates` is empty"), (GOOD.replace("research master.", "word " * 40), "too long"),
                           (GOOD + "\n## Dates\n- x", "there twice"), ("## Money\n- x\n## What it is\nx", "another order"),
                           ("## What it is\nx", "missing: Dates"), (GOOD.replace("## Dates", "### Dates"), "write it `## Dates`")):
            self.assertIn(says, " / ".join(page_shape.problems(text, True)), text)

    def test_what_the_user_wrote_may_stay(self):
        was = "## Original text\n" + "long " * 60 + "\n## Requirements\n- no box here"
        self.assertEqual(page_shape.problems(was.replace("## Original", "## What it is\nx\n## Original"), was=was), [])

    def test_the_deadline_is_the_final_one(self):
        rounds = "## Dates\n- Round 2: 12 Jan 2027 (interview 18 Feb 2027)\n- Round 3, last: 31 Mar 2027\n- Results: 1 May 2027\n- Start: 1 Sep 2027"
        said = page_shape.deadline_problem(rounds, "2027-01-12", "2027-09-01")
        self.assertIn("the last day to apply is 2027-03-31", said)
        self.assertIn("only a round", said)
        self.assertEqual(page_shape.deadline_problem(rounds, "2027-03-31", None), "")
        self.assertIn("only a round", page_shape.deadline_problem(rounds, None, None, saved="2027-01-12"))
        self.assertEqual(page_shape.deadline_problem(rounds, None, None, saved="2027-02-20"), "")       # the user's own day
        self.assertIn("missing", page_shape.deadline_problem(rounds, None, None))
        self.assertEqual(page_shape.deadline_problem("## Dates\n- Late ones: any time", None, None), "")

    def test_the_deadline_of_the_intake_the_user_aims_for(self):
        text = "## Dates\n- Aug 2027 intake: 31 Jan 2027\n- Jan 2028 intake: 31 Jul 2027"
        for start, right in (("2027-08-01", "2027-01-31"), ("2028-01-01", "2027-07-31")):
            self.assertEqual(page_shape.deadline_problem(text, right, start), "")
        self.assertIn("2027-07-31", page_shape.deadline_problem(text, "2027-01-31", "2028-01-01"))


class Door(unittest.TestCase):
    """Through the tool the agents call."""

    def setUp(self):
        props = [tp.prop("Name", "title"), *[tp.prop(k, "select", v) for k, v in SELECTS.items()], *[tp.prop(k, "date") for k in DATED]]
        tp.TYPES[OPPS] = {"Name": "title", **{k: "select" for k in SELECTS}, **{k: "date" for k in DATED}}
        self.db = tp.database("Opportunities", ["Collections"], OPPS, props)
        tp.REGISTRY.databases.append(self.db)
        self.addCleanup(tp.REGISTRY.databases.remove, self.db)
        self.ws = tp.FakeWS()
        self.pid = self.ws.seed(OPPS, Name="A course", Category="MPHIL")
        patch = mock.patch.object(server, "_workspace", lambda: self.ws)
        patch.start()
        self.addCleanup(patch.stop)

    def propose(self, **change):
        return server.propose([{"database": "Opportunities", **change}], "User: 'add it'", "Adds it")

    def test_a_new_one(self):
        with self.assertRaisesRegex(Exception, "(?s)`Priority` is missing.*missing: What it is.*## What it is"):
            self.propose(operation="CREATE", properties={"Name": "B", "Category": "MPHIL", "Status": "TO-APPLY"})
        out = self.propose(operation="CREATE", body=GOOD, properties={"Name": "B", "Category": "MPHIL", "Status": "TO-APPLY", "Priority": "FIRST", "Deadline": "2027-01-12"})
        self.assertIn("Proposed 1", out)

    def test_a_change(self):
        with self.assertRaisesRegex(Exception, "land at the end"):
            self.propose(operation="UPDATE", item=self.pid, body="## Notes\nx")
        with self.assertRaisesRegex(Exception, "missing: Dates"):           # its Category, read from Notion, says it's a course
            self.propose(operation="UPDATE", item=self.pid, body="Replaces the page.\n\n## What it is\nx")
        self.assertIn("Proposed 1", self.propose(operation="UPDATE", item=self.pid, body="Replaces the page.\n\n" + GOOD, properties={"Deadline": "2027-01-12"}))
        self.assertIn("Proposed 1", self.propose(operation="UPDATE", item=self.pid, properties={"Status": "WATCHING"}))

    def test_only_the_deadline(self):
        self.propose(operation="UPDATE", item=self.pid, properties={"Deadline": "2027-05-01"})      # its page says nothing about dates
        with mock.patch.object(page_shape.bodies, "plain", lambda *a, **k: "## Dates\n- Round 1: 1 Oct 2026\n- Round 2: 12 Jan 2027"):
            with self.assertRaisesRegex(Exception, "always the FINAL one"):
                self.propose(operation="UPDATE", item=self.pid, properties={"Deadline": "2026-10-01"})

    def test_apply_by_is_the_users(self):
        with self.assertRaisesRegex(Exception, "the user chose"):
            self.propose(operation="UPDATE", item=self.pid, properties={"Apply By": "2027-01-05"})

    def test_the_guide_shows_it(self):
        self.assertIn('find("Commitments", {"Status": "OPEN"})', guide.guide_text(types.SimpleNamespace(user_name="Sam", timezone="Europe/Rome")))
        self.assertIn(page_shape.DATES, guide.guide_text(types.SimpleNamespace(user_name="Sam", timezone="Europe/Rome")))
        self.assertIn(page_shape.SHAPE, guide.guide_text(types.SimpleNamespace(user_name="Sam", timezone="Europe/Rome")))


if __name__ == "__main__":
    unittest.main()
