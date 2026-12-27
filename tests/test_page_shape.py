"""The shape of an opportunity's page: an agent's text that doesn't follow it is refused."""
import types
import unittest
from unittest import mock

import test_proposals as tp
from personal_agent import guide, page_shape, server

OPPS = "0e" * 16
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


class Door(unittest.TestCase):
    """Through the tool the agents call."""

    def setUp(self):
        props = [tp.prop("Name", "title"), *[tp.prop(k, "select", v) for k, v in SELECTS.items()]]
        tp.TYPES[OPPS] = {"Name": "title", **{k: "select" for k in SELECTS}}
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
        out = self.propose(operation="CREATE", body=GOOD, properties={"Name": "B", "Category": "MPHIL", "Status": "TO-APPLY", "Priority": "FIRST"})
        self.assertIn("Proposed 1", out)

    def test_a_change(self):
        with self.assertRaisesRegex(Exception, "land at the end"):
            self.propose(operation="UPDATE", item=self.pid, body="## Notes\nx")
        with self.assertRaisesRegex(Exception, "missing: Dates"):           # its Category, read from Notion, says it's a course
            self.propose(operation="UPDATE", item=self.pid, body="Replaces the page.\n\n## What it is\nx")
        self.assertIn("Proposed 1", self.propose(operation="UPDATE", item=self.pid, body="Replaces the page.\n\n" + GOOD))
        self.assertIn("Proposed 1", self.propose(operation="UPDATE", item=self.pid, properties={"Status": "WATCHING"}))

    def test_the_guide_shows_it(self):
        self.assertIn(page_shape.SHAPE, guide.guide_text(types.SimpleNamespace(user_name="Sam", timezone="Europe/Rome")))


if __name__ == "__main__":
    unittest.main()
