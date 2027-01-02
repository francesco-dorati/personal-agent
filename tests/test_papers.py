"""Deleting a paper: by the user in the app, or proposed by an agent and approved."""
import json
import unittest

import test_proposals as tp
from personal_agent import places, proposals

PAPERS = "c3" * 16


class DeletePaper(unittest.TestCase):
    def setUp(self):
        tp.TYPES[PAPERS] = {"Name": "title", "Cool": "number"}
        self.db = tp.database("Papers", ["Collections"], PAPERS, [tp.prop("Name", "title"), tp.prop("Cool", "number")])
        tp.REGISTRY.databases.append(self.db)
        self.addCleanup(tp.REGISTRY.databases.remove, self.db)
        self.ws = tp.FakeWS()
        self.ws.seed(PAPERS, Name="Soft hands", Cool=4)
        self.ws.seed(PAPERS, Name="Sand")

    def left(self):
        return len([p for p in self.ws.pages_of(PAPERS) if not p.get("in_trash")])

    def propose(self, item="Soft hands", **kw):
        return proposals.propose(self.ws, [{"operation": "DELETE", "database": "Papers", "item": item, **kw}], "It is there twice")

    def test_only_after_the_approval(self):
        out = self.propose()
        self.assertIn("Notion's trash", out)
        self.assertIn("(Cool)", out)                                     # it says that the user's score goes too
        self.assertNotIn("(Cool)", self.propose("Sand"))
        (n, *_) = tp.numbers(out)
        self.assertIn("not APPROVED", proposals.apply(self.ws, ids=[n]))
        self.assertEqual(self.left(), 2)
        self.assertEqual(json.loads(proposals.change(self.ws, n))["op"], "DELETE")
        proposals.approve(self.ws, ids=[n], approved_by="yes")
        self.assertIn("would delete", proposals.apply(self.ws, ids=[n], dry_run=True))
        self.assertEqual(self.left(), 2)
        self.assertIn("deleted Papers: Soft hands", proposals.apply(self.ws, ids=[n]))
        self.assertEqual(self.left(), 1)
        self.assertEqual([i.title for i in self.ws.names.items(self.db).values()], ["Sand"])
        with self.assertRaisesRegex(Exception, "trash"):
            proposals.revert(self.ws, n)

    def test_nothing_else_can_be_deleted(self):
        with self.assertRaisesRegex(Exception, "only for Papers"):
            proposals.propose(self.ws, [{"operation": "DELETE", "database": "Habits", "item": "HAB-1"}], "x")
        with self.assertRaisesRegex(Exception, "no properties"):
            self.propose(properties={"Cool": 1})
        with self.assertRaisesRegex(Exception, "remove_paper"):
            proposals.save(self.ws, [{"operation": "DELETE", "database": "Papers", "item": "Sand"}], "x")

    def test_in_the_app(self):
        with self.assertRaises(Exception):
            places.remove_paper(self.ws, "Sand", source="assistant")
        self.assertIn("Moved to Notion's trash: Sand", places.remove_paper(self.ws, "Sand"))
        self.assertEqual(self.left(), 1)


if __name__ == "__main__":
    unittest.main()
