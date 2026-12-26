"""The connection that stays open: calls sent again after a drop, and only when that's safe."""
import asyncio
import types
import unittest
from unittest import mock

from personal_agent_app import live, state, toast


class FakeClient:
    def __init__(self, server):
        self.server = server

    async def call_tool(self, tool, args):
        self.server.calls.append((tool, args.get("request_id")))
        await asyncio.sleep(0)
        if self.server.drops:
            self.server.drops -= 1
            raise ConnectionError("dropped")
        return types.SimpleNamespace(is_error=False, content=[types.SimpleNamespace(text="done")])


class Link(live._Link):
    """The real thing, with a made-up server at the other end."""
    def __init__(self, drops=0):
        super().__init__()
        self.drops, self.calls, self.opened = drops, [], 0

    async def _hold(self, url, token, ready, stop):
        self.opened += 1
        ready.set_result(FakeClient(self))
        await stop.wait()


class TestLink(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for p in (mock.patch.object(live, "settings", lambda: ("http://x/mcp", "t")),
                  mock.patch.object(live.asyncio, "sleep", mock.AsyncMock())):
            p.start()
            self.addCleanup(p.stop)

    async def test_one_connection_for_many_calls(self):
        link = Link()
        for _ in range(3):
            await link.call_tool("data", {})
        await asyncio.gather(*[link.call_tool("data", {}) for _ in range(5)])
        self.assertEqual((link.opened, len(link.calls)), (1, 8))

    async def test_a_click_is_sent_again_with_the_same_name(self):
        link = Link(drops=1)
        await link.call_tool("log_habit", {"request_id": "abc"})
        self.assertEqual(link.calls, [("log_habit", "abc")] * 2)
        self.assertEqual(link.opened, 2)

    async def test_a_change_without_a_name_is_not_repeated(self):
        link = Link(drops=1)
        with self.assertRaises(ConnectionError):
            await link.call_tool("import_letterboxd", {})
        self.assertEqual(len(link.calls), 1)

    async def test_it_says_when_it_tries_again(self):
        said = mock.AsyncMock()
        await Link(drops=1).call_tool("snapshot", {}, said)
        said.assert_awaited_once_with("No answer yet, trying again (2 of 3)…")

    async def test_it_gives_up_in_the_end(self):
        link = Link(drops=9)
        with self.assertRaises(ConnectionError):
            await link.call_tool("data", {})
        self.assertEqual(len(link.calls), link.TRIES)


class TestJobs(unittest.IsolatedAsyncioTestCase):
    async def test_an_interrupted_update_is_not_still_going(self):
        """The phone locks: Reflex cancels the update, and the "updating" flag stays on."""
        window = types.SimpleNamespace(router=types.SimpleNamespace(session=types.SimpleNamespace(client_token="w1")))
        other = types.SimpleNamespace(router=types.SimpleNamespace(session=types.SimpleNamespace(client_token="w2")))

        async def update():
            state._starts(window, "update")
            await asyncio.Event().wait()
        task = asyncio.create_task(update())
        await asyncio.sleep(0)
        self.assertTrue(state._running(window, "update"))
        self.assertFalse(state._running(other, "update"))
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        self.assertFalse(state._running(window, "update"))


class TestToast(unittest.TestCase):
    def test_the_reason_is_shown_too(self):
        shown = str(toast.error("The server is off", title="Couldn't log Gym"))
        self.assertIn("Couldn't log Gym", shown)
        self.assertRegex(shown, "description.*The server is off")


if __name__ == "__main__":
    unittest.main()
