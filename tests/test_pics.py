"""Pictures: which addresses are kept, in which size, and what /pic answers."""
import asyncio
import os
import tempfile
import unittest
from unittest import mock

from personal_agent_app import pics

COVER = "https://covers.openlibrary.org/b/id/1-L.jpg"
JPEG = b"\xff\xd8\xff" + b"x" * 500


def ask(query):
    sent = []

    async def app(scope, receive, send):
        raise AssertionError("not for the app")

    async def send(message):
        sent.append(message)
    asyncio.run(pics.with_pictures(app)({"type": "http", "path": "/pic", "method": "GET",
                                         "query_string": query.encode()}, None, send))
    return sent[0]["status"], dict(sent[0]["headers"]), sent[1]["body"]


class Pics(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": tmp.name, "PA_PICS": "1"})
        env.start()
        self.addCleanup(env.stop)

    def test_addresses(self):
        self.assertTrue(pics.small(COVER).startswith("/pic?s=s&u=https%3A%2F%2Fcovers"))
        self.assertEqual(pics.small(""), "")
        self.assertEqual(pics.small("https://example.com/a.jpg"), "https://example.com/a.jpg")
        with mock.patch.dict(os.environ, {"PA_PICS": ""}):
            self.assertEqual(pics.big(COVER), COVER)
        self.assertEqual(pics.sized(COVER, "s"), COVER.replace("-L", "-M"))
        self.assertEqual(pics.sized("https://image.tmdb.org/t/p/w500/a.jpg", "s"), "https://image.tmdb.org/t/p/w342/a.jpg")

    def test_only_known_sites(self):
        for bad in ("http://covers.openlibrary.org/a", "https://127.0.0.1/a", "https://covers.openlibrary.org:8/a",
                    "https://covers.openlibrary.org.evil.com/a", COVER + "\r\nX: y", "file:///etc/passwd", ""):
            self.assertFalse(pics.known(bad), bad)
        self.assertEqual(ask("u=http://127.0.0.1:8765/mcp")[0], 404)

    def test_fetched_once_then_kept(self):
        got = mock.AsyncMock(return_value=JPEG)
        with mock.patch.object(pics, "_get", got):
            for _ in range(2):
                status, headers, body = ask("s=s&u=" + COVER)
                self.assertEqual((status, headers[b"content-type"], body), (200, b"image/jpeg", JPEG))
        self.assertEqual(got.await_count, 1)

    def test_missing_picture_falls_back_to_the_site(self):
        with mock.patch.object(pics, "_get", mock.AsyncMock(return_value=b"")):
            status, headers, _ = ask("s=s&u=" + COVER)
        self.assertEqual((status, headers[b"location"]), (302, COVER.encode()))


if __name__ == "__main__":
    unittest.main()
