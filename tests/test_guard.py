"""The app never answers the public internet, and redirects stay on https."""
import asyncio
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from personal_agent_app.guard import private_only

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def call(kind, headers, public="https://jet.example.ts.net:8443"):
    seen, sent = [], []

    async def app(scope, receive, send):
        seen.append(scope["scheme"])

    async def receive():
        return {"type": f"{kind}.connect"}

    async def send(message):
        sent.append(message)
    with mock.patch.dict(os.environ, {"PA_PUBLIC_URL": public}):
        guarded = private_only(app)
    scheme = "http" if kind == "http" else "ws"
    asyncio.run(guarded({"type": kind, "scheme": scheme, "headers": headers}, receive, send))
    return seen, sent


class Guard(unittest.TestCase):
    def test_public_internet_is_refused(self):
        seen, sent = call("http", [(b"Tailscale-Funnel-Request", b"?1")])
        self.assertEqual((seen, sent[0]["status"]), ([], 403))
        seen, sent = call("websocket", [(b"tailscale-funnel-request", b"?1")])
        self.assertEqual((seen, sent), ([], [{"type": "websocket.close", "code": 1008}]))

    def test_https_behind_tailscale_serve(self):
        self.assertEqual(call("http", [(b"host", b"jet.example.ts.net:8443")])[0], ["https"])
        self.assertEqual(call("websocket", [(b"host", b"jet.example.ts.net:8443")])[0], ["wss"])
        self.assertEqual(call("http", [(b"host", b"127.0.0.1:8770")])[0], ["http"])
        self.assertEqual(call("http", [(b"host", b"127.0.0.1:3000")], public="")[0], ["http"])

    def test_home_screen_icons_exist(self):
        manifest = json.loads((ASSETS / "manifest.json").read_text())
        for icon in manifest["icons"]:
            self.assertTrue((ASSETS / icon["src"].lstrip("/")).exists(), icon["src"])
        self.assertTrue((ASSETS / "icons/apple-touch-icon.png").exists())


if __name__ == "__main__":
    unittest.main()
