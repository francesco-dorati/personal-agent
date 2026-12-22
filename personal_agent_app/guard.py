"""The app has no login, so it must never answer the public internet. It listens on this
computer only; a phone reaches it through Tailscale Serve, which is private to your own
devices. Should its port ever be published with Tailscale Funnel by mistake, Tailscale marks
each public request with a header, and every such request is refused here.

Tailscale Serve answers https and passes requests on as plain http; those for the public
address (PA_PUBLIC_URL) are marked https again, or a redirect would send the phone to http."""
from __future__ import annotations

import os
from urllib.parse import urlsplit

FUNNEL = b"tailscale-funnel-request"


def private_only(app):
    public = urlsplit(os.environ.get("PA_PUBLIC_URL", ""))
    public_host = public.netloc.lower().encode() if public.scheme == "https" else b""

    async def guarded(scope, receive, send):
        if scope["type"] in ("http", "websocket") and any(k.lower() == FUNNEL for k, _ in scope.get("headers", [])):
            if scope["type"] == "websocket":
                await receive()
                await send({"type": "websocket.close", "code": 1008})
                return
            await send({"type": "http.response.start", "status": 403, "headers": [(b"content-type", b"text/plain")]})
            await send({"type": "http.response.body", "body": b"Not available from the public internet."})
            return
        if public_host and scope["type"] in ("http", "websocket") \
                and any(k.lower() == b"host" and v.lower() == public_host for k, v in scope.get("headers", [])):
            scope = {**scope, "scheme": "https" if scope["type"] == "http" else "wss"}
        await app(scope, receive, send)
    return guarded
