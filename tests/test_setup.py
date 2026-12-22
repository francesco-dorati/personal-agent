"""setup.py: reading page links, keeping .env intact, people's settings, ID prefixes."""
from __future__ import annotations

import importlib.util
import stat
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("agent_setup", ROOT / "setup.py")
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)

import set_id_prefixes as P  # noqa: E402
from personal_agent.notion_api import NotionError  # noqa: E402

ID = "43e3920e80bd811c9062fa7aef8f0070"


class PageLinks(unittest.TestCase):
    def test_forms(self):
        dashed = f"{ID[:8]}-{ID[8:12]}-{ID[12:16]}-{ID[16:20]}-{ID[20:]}"
        for text in (ID, ID.upper(), dashed, f"https://www.notion.so/{ID}",
                     # a title ending in a hex letter must not leak into the ID
                     f"https://www.notion.so/Personal-Agent-Blank-template-{ID}?pvs=4",
                     f"https://app.notion.com/p/me/My-cafe-{ID}#abc",
                     f"https://www.notion.so/x-{ID}?v={'a' * 32}",
                     f"https://www.notion.so/x-{'b' * 32}?p={ID}&pm=s"):
            self.assertEqual(S.parse_page_id(text), ID, text)

    def test_not_a_page(self):
        for text in ("", "hello", "https://www.notion.so/My-page"):
            self.assertEqual(S.parse_page_id(text), "")


class EnvFile(unittest.TestCase):
    def test_keeps_comments_and_other_keys_and_is_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / ".env"
            env.write_text("# mine\nUSER_NAME=Old\nTMDB_API_KEY=k\n")
            S.write_env(env, {"USER_NAME": "Zoë", "NOTION_TOKEN": "t"})
            self.assertEqual(env.read_text(encoding="utf-8"), "# mine\nUSER_NAME=Zoë\nTMDB_API_KEY=k\nNOTION_TOKEN=t\n")
            self.assertEqual(stat.S_IMODE(env.stat().st_mode), 0o600)

    def test_secrets_are_created_once(self):
        values = {}
        S.add_server_secrets(values)
        before = dict(values)
        S.add_server_secrets(values)
        self.assertEqual(values, before)
        self.assertGreaterEqual(len(values["PERSONAL_AGENT_TOKEN"]), 24)
        self.assertGreaterEqual(len(values["PERSONAL_AGENT_OWNER_PASSWORD"]), 12)


class People(unittest.TestCase):
    def test_each_person_gets_their_own_port_and_folder(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(S, "PEOPLE", Path(tmp)):
            ports = []
            for name in ("anna", "marco"):
                env, values = S.person_env(name), {}
                S.add_person_paths(values, env)
                S.write_env(env, values)
                ports.append(values["PERSONAL_AGENT_PORT"])
                self.assertIn(f"/{name}/", values["PERSONAL_AGENT_STATE_DIR"])
            self.assertEqual(ports, ["8766", "8767"])
            again = S.read_env(S.person_env("anna"))
            S.add_person_paths(again, S.person_env("anna"))
            self.assertEqual(again["PERSONAL_AGENT_PORT"], "8766")

    def test_names_cannot_leave_the_folder(self):
        for name in ("../x", "A b", ""):
            with self.assertRaises(SystemExit):
                S.person_env(name)


class Prefixes(unittest.TestCase):
    def test_only_missing_ones_and_failures_are_reported(self):
        def db(name, prefix, kind="unique_id"):
            return types.SimpleNamespace(name=name, data_source_id=name, properties=[
                types.SimpleNamespace(name="ID", type=kind, prefix=prefix)])

        registry = types.SimpleNamespace(databases=[
            db("Habits", ""), db("People", "PER"), db("Goals", ""), db("My own", ""), db("Movies", "", "title")])
        todo = P.missing_prefixes(registry)
        self.assertEqual([(d.name, p) for d, _, p in todo], [("Habits", "HAB"), ("Goals", "GOAL")])

        class Api:
            calls = []

            def request(self, method, path, json):
                self.calls.append((method, path, json))
                if "Goals" in path:
                    raise NotionError(400, "validation_error", "prefix in use", path)

        failed = P.apply_prefixes(Api(), todo)
        self.assertEqual(Api.calls[0], ("PATCH", "/data_sources/Habits", {"properties": {"ID": {"unique_id": {"prefix": "HAB"}}}}))
        self.assertEqual(len(failed), 1)
        self.assertIn("Goals", failed[0])


if __name__ == "__main__":
    unittest.main()
