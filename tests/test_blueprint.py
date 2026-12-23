"""The templates: every block can be drawn, and the tabs agree everywhere they are listed."""
import pathlib
import re
import unittest

from personal_agent_app import blueprint as b
from personal_agent_app.pages import template
from personal_agent_app.theme import TAB, TABS

ROOT = pathlib.Path(__file__).parent.parent


class Blueprint(unittest.TestCase):
    def test_every_block_draws(self):
        blocks = [*b.AREA_TOP, *b.AREA_BOTTOM, *(x for p in b.PAGES.values() for x in p.blocks),
                  *(x for k in b.KINDS for x in k.blocks)]
        for x in blocks:
            with self.subTest(x.title):
                template.sketch(x.shape, "#ffffff")
                self.assertTrue(x.text and x.source and 3 <= x.cols <= 12)
        self.assertTrue(set(b.PAGES) <= set(TAB))

    def test_rows_are_full(self):
        for rows in [b.AREA_TOP, b.AREA_BOTTOM, *(p.blocks for p in b.PAGES.values()), *(k.blocks for k in b.KINDS)]:
            at = 0
            for x in rows:
                at += x.cols
                self.assertLessEqual(at, 12, x.title)
                at %= 12
            self.assertEqual(at, 0)

    def test_keys_and_mac_menu_follow_the_sidebar(self):
        keys = re.search(r"const TABS = \[(.*?)\]", (ROOT / "assets/keys.js").read_text()).group(1)
        self.assertEqual(re.findall(r'"(\w+)"', keys), [t.id for t in TABS])
        menu = re.search(r'let tabs = \[(.*?)\]', (ROOT / "macos/app/main.swift").read_text()).group(1)
        self.assertEqual([m.lower() for m in re.findall(r'"([\w ]+)"', menu)], [*(t.label.lower() for t in TABS), "connection"])


if __name__ == "__main__":
    unittest.main()
