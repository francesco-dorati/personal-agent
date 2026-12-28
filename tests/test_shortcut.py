"""The Shortcut made on the Mac: that it is whole.   python -m unittest discover tests"""
import importlib.util
import json
import plistlib
import re
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("maker", Path(__file__).resolve().parents[1] / "macos" / "screen_time_shortcut.py")
maker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(maker)


class Shortcut(unittest.TestCase):
    def setUp(self):
        self.made = plistlib.loads(plistlib.dumps(maker.build("https://x.example/health/screen"), fmt=plistlib.FMT_BINARY))
        self.actions = self.made["WFWorkflowActions"]

    def test_every_variable_comes_from_an_earlier_action(self):
        seen = set()
        for a in self.actions:
            used = set(re.findall(r'"OutputUUID": "([^"]+)"', json.dumps(a)))
            self.assertLessEqual(used, seen, a["WFWorkflowActionIdentifier"])
            seen.add(a["WFWorkflowActionParameters"]["UUID"])
        self.assertEqual(len(seen), len(self.actions))

    def test_the_loops_open_and_close(self):
        open_ = []
        for a in self.actions:
            p = a["WFWorkflowActionParameters"]
            if p.get("WFControlFlowMode") == 0:
                open_.append(p["GroupingIdentifier"])
            elif p.get("WFControlFlowMode") == 2:
                self.assertEqual(open_.pop(), p["GroupingIdentifier"])
        self.assertEqual(open_, [])

    def test_variables_sit_where_the_text_leaves_room(self):
        def look(x):
            if isinstance(x, dict):
                if "attachmentsByRange" in x:
                    for place in x["attachmentsByRange"]:
                        self.assertEqual(x["string"][int(re.match(r"\{(\d+), 1\}", place)[1])], maker.SLOT)
                    self.assertEqual(x["string"].count(maker.SLOT), len(x["attachmentsByRange"]))
                for v in x.values():
                    look(v)
            elif isinstance(x, list):
                for v in x:
                    look(v)
        look(self.actions)

    def test_the_questions_fill_the_two_first_texts(self):
        for q in self.made["WFWorkflowImportQuestions"]:
            self.assertEqual(self.actions[q["ActionIndex"]]["WFWorkflowActionIdentifier"], "is.workflow.actions.gettext")

    def test_the_address_comes_from_the_settings_and_the_token_does_not(self):
        with tempfile.TemporaryDirectory() as folder:
            env = Path(folder) / ".env"
            env.write_text("PA_SERVER_TOKEN=secret-token\nPA_SERVER_URL=https://a.example.ts.net/mcp\n")
            self.assertEqual(maker.my_address(env), "https://a.example.ts.net/health/screen")
            self.assertNotIn("secret-token", str(maker.build(maker.my_address(env))))
        self.assertEqual(maker.my_address(Path("/nowhere")), "")


if __name__ == "__main__":
    unittest.main()
