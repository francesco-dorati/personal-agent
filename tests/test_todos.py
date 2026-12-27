"""Links in a page's text, and tick_todo: the user ticks a box inside an item's page."""
import unittest

import test_proposals as tp
from personal_agent import blocks, bodies, todos

PLACES = "c7" * 16


def part(text, href=None):
    return {"plain_text": text, "href": href}


class Links(unittest.TestCase):
    def test_the_address_stays(self):
        self.assertEqual(blocks.linked_text([part("Fees "), part("here", "https://x.org/a(b)")]), "Fees [here](https://x.org/a%28b%29)")
        self.assertEqual(blocks.linked_text([part("the "), part("full ", "https://x.org"), part("list", "https://x.org"), part(".")]),
                         "the [full list](https://x.org).")
        self.assertEqual(blocks.linked_text([part("https://x.org", "https://x.org")]), "https://x.org")
        self.assertEqual(blocks.linked_text([part("Notes", "/abc")]), "[Notes](https://www.notion.so/abc)")
        self.assertEqual(blocks.linked_text([part("odd", "javascript:x")]), "odd")
        self.assertEqual(blocks.linked_text(None), "")


class Tick(unittest.TestCase):
    def setUp(self):
        tp.TYPES[PLACES] = {"Name": "title"}
        self.db = tp.database("Opportunities", ["Collections"], PLACES, [tp.prop("Name", "title")])
        tp.REGISTRY.databases.append(self.db)
        self.addCleanup(tp.REGISTRY.databases.remove, self.db)
        self.ws = tp.FakeWS()
        self.pid = self.ws.seed(PLACES, Name="A course")
        self.ws.api.append_blocks(self.pid, bodies.markdown_to_blocks("Documents:\n- [ ] Two  referees\n- [x] CV\n- group\n  - [ ] Letter"))

    def text(self):
        return blocks.render_text(self.ws.api, self.pid)

    def test_only_that_box(self):
        self.assertIn("Ticked in A course", todos.tick_todo(self.ws, self.pid, "Opportunities", "two referees"))
        todos.tick_todo(self.ws, "A course", "Opportunities", "Letter")
        self.assertIn("[x] Two", self.text())
        self.assertIn("[x] Letter", self.text())
        todos.tick_todo(self.ws, self.pid, "Opportunities", "CV", done=False)
        self.assertIn("[ ] CV", self.text())

    def test_text_added_shows_at_once(self):
        from personal_agent import proposals, tools
        tools.data(self.ws, item=self.pid)                      # kept from now on
        proposals.save(self.ws, [{"operation": "UPDATE", "database": "Opportunities", "item": self.pid, "body": "- [ ] Portfolio"}], "app")
        self.assertIn("Portfolio", tools.data(self.ws, item=self.pid))

    def test_not_found_and_not_the_user(self):
        for kw in ({"text": "Something else"}, {"text": "CV", "source": "assistant"}):
            with self.assertRaises(Exception):
                todos.tick_todo(self.ws, self.pid, "Opportunities", **kw)


if __name__ == "__main__":
    unittest.main()
