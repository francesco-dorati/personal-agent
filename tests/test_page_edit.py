"""write_page: the text of an item's page, edited by the user in an app."""
import json
import re
import unittest

import test_proposals as tp
from personal_agent import blocks, bodies, page_edit, proposals

PLACES = "c7" * 16
TEXT = """## Documents
- [ ] CV
- [x] Transcripts
- group
  - inside
## Notes
First thing
Second thing
1. one
2. two"""


class WritePage(unittest.TestCase):
    def setUp(self):
        tp.TYPES[PLACES] = {"Name": "title"}
        self.db = tp.database("Opportunities", ["Collections"], PLACES, [tp.prop("Name", "title")])
        tp.REGISTRY.databases.append(self.db)
        self.addCleanup(tp.REGISTRY.databases.remove, self.db)
        self.ws = tp.FakeWS()
        self.pid = self.ws.seed(PLACES, Name="A course")
        self.ws.api.append_blocks(self.pid, bodies.markdown_to_blocks(TEXT.replace("First thing\n", "First thing\n\n")))

    def text(self):
        return blocks.render_text(self.ws.api, self.pid)

    def ids(self):
        return [b["id"] for b in self.ws.api.block_children(self.pid)]

    def write(self, new, was=None):
        return page_edit.write_page(self.ws, self.pid, "Opportunities", new, self.text() if was is None else was)

    def check(self, new):
        self.write(new)
        self.assertEqual(self.text().split("\n"), new.split("\n"))

    def test_the_same_text_touches_nothing(self):
        ids = self.ids()
        self.assertIn("nothing to change", self.write(TEXT))
        self.assertEqual(self.ids(), ids)

    def test_words_and_boxes_change_in_place(self):
        ids = self.ids()
        self.check(TEXT.replace("[ ] CV", "[x] CV, two pages").replace("Second thing", "Second [thing](https://x.org/a)"))
        self.assertEqual(self.ids(), ids)

    def test_add_remove_move(self):
        ids = self.ids()
        self.check(TEXT.replace("- [x] Transcripts\n", "").replace("First thing", "- [ ] Letter\nFirst thing") + "\n## Links\n- [Site](https://x.org)")
        self.assertEqual(len(set(ids) - set(self.ids())), 1)
        self.check("## Notes\nFirst thing\n## Documents\n- [ ] CV")
        self.check("# Top\n" + self.text())

    def test_a_nested_line(self):
        self.check(TEXT.replace("  - inside", "  - inside it\n  - and more"))

    def test_from_nothing_to_nothing(self):
        self.check("One\nTwo")
        self.write("")
        self.assertEqual(self.text(), "")
        self.check("- a\n- b")

    def test_not_over_a_change_made_in_notion(self):
        was = self.text()
        self.ws.api.append_blocks(self.pid, bodies.markdown_to_blocks("New in Notion"))
        with self.assertRaisesRegex(Exception, "in the meantime"):
            self.write("Gone", was)
        self.assertIn("CV", self.text())

    def test_an_image_is_never_removed(self):
        self.ws.api.blocks[self.pid].insert(1, {"id": "img", "type": "image", "image": {}, "has_children": False})
        new = self.text().replace("- [ ] CV\n", "")
        self.check(new)
        with self.assertRaisesRegex(Exception, "image"):
            self.write(new.replace("[image]\n", ""))

    def test_only_the_user(self):
        with self.assertRaises(Exception):
            page_edit.write_page(self.ws, self.pid, "Opportunities", "x", self.text(), source="assistant")

    def test_a_proposal_can_replace_the_page(self):
        self.ws.api.blocks[self.pid].insert(1, {"id": "img", "type": "image", "image": {}, "has_children": False})
        blocks_ = bodies.markdown_to_blocks("Replaces the page.\n\n## Documents\n- [ ] Transcripts\n- [ ] CV")
        self.assertIn("replaced", proposals._write_body(self.ws, self.pid, blocks_))
        self.assertEqual(self.text(), "[image]\n## Documents\n- [x] Transcripts\n- [ ] CV")
        proposals._write_body(self.ws, self.pid, bodies.markdown_to_blocks("One more"))
        self.assertTrue(self.text().endswith("- [ ] CV\nOne more"))

    def test_an_empty_replacement_removes_nothing(self):
        was = self.text()
        proposals._write_body(self.ws, self.pid, bodies.markdown_to_blocks("Replaces the page."))
        self.assertEqual(self.text(), was)

    def test_through_the_queue(self):
        change = {"operation": "UPDATE", "database": "Opportunities", "item": self.pid, "body": "Replaces the page.\n\nOnly this"}
        out = proposals.propose(self.ws, [change], "test")
        self.assertIn("REPLACES the text", out)
        num = int(re.search(r"#(\d+)", out).group(1))
        proposals.approve(self.ws, [num], approved_by="yes")
        self.assertIn("applied", proposals.apply(self.ws, [num]))
        self.assertEqual(self.text(), "Only this")

    def test_a_change_as_its_page(self):
        body = "Replaces the page.\n\n## Documents\n- [ ] Transcripts\n- [ ] [CV](https://x.org/a)"
        change = {"operation": "UPDATE", "database": "Opportunities", "item": self.pid, "body": body, "properties": {"Name": "A better course"}}
        out = proposals.propose(self.ws, [change], "User: 'do it'", summary="Rewrote the page from the official site")
        num = int(re.search(r"#(\d+)", out).group(1))
        got = json.loads(proposals.change(self.ws, num))
        self.assertEqual(got["summary"], "Rewrote the page from the official site")
        self.assertEqual(got["properties"], [{"name": "Name", "type": "title", "value": "A better course", "before": "A course", "changed": True, "edited": False}])
        self.assertEqual(got["text_before"], self.text())
        self.assertEqual(got["text_after"], "## Documents\n- [x] Transcripts\n- [ ] [CV](https://x.org/a)")
        proposals.approve(self.ws, [num], approved_by="yes")
        proposals.apply(self.ws, [num])
        self.assertEqual(self.text(), got["text_after"])
        with self.assertRaisesRegex(Exception, "nothing left"):
            proposals.change(self.ws, num)

    def test_a_new_item_and_an_added_text(self):
        for change, before, after in (({"operation": "CREATE", "properties": {"Name": "New"}, "body": "Hello"}, "", "Hello"),
                                      ({"operation": "UPDATE", "item": self.pid, "body": "More"}, self.text(), self.text() + "\nMore")):
            out = proposals.propose(self.ws, [{"database": "Opportunities", **change}], "test")
            got = json.loads(proposals.change(self.ws, int(re.search(r"#(\d+)", out).group(1))))
            self.assertEqual((got["text_before"], got["text_after"]), (before, after))

    def test_the_summary_is_short(self):
        with self.assertRaisesRegex(Exception, "fewer than 20"):
            proposals.propose(self.ws, [{"operation": "UPDATE", "database": "Opportunities", "item": self.pid, "body": "x"}], "test", summary="word " * 20)


if __name__ == "__main__":
    unittest.main()
