"""Book covers and film posters, fast: the app keeps its own copy of each picture, in the size
it's shown at. Open Library takes a second or two per cover (it redirects twice); from here it
takes that once. Kept in ~/.cache/personal-agent-app/pics/.

    small(url) / big(url)   the picture's address in the app: /pic?u=…&s=s|b
    with_pictures(app)      answers /pic (fetching a picture the first time it's asked for)
    warm(urls)              fetches the ones not kept yet, a few at a time

Only pictures from the known sites are fetched, so /pic can't be used to reach anything else.
Run in development (two ports) the pages use the original addresses.
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, quote, urljoin, urlsplit

from . import live

SITES = {"covers.openlibrary.org", "image.tmdb.org", "books.google.com"}
ALSO = ("archive.org", ".archive.org", ".googleusercontent.com", ".openlibrary.org")    # where they redirect to
TYPES = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG": "image/png", b"GIF8": "image/gif", b"RIFF": "image/webp"}
LIMIT = 4_000_000
_locks: dict[str, asyncio.Lock] = {}


def known(url: str) -> bool:
    if not re.fullmatch(r"[!-~]+", url or ""):               # no spaces, line breaks or odd characters
        return False
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.hostname in SITES and parts.port in (None, 443)


def sized(url: str, size: str) -> str:
    """The site's own version of the picture nearest the size it's shown at."""
    if "covers.openlibrary.org" in url:
        return re.sub(r"-[SML]\.jpg", "-M.jpg" if size == "s" else "-L.jpg", url)
    if "image.tmdb.org" in url:
        return re.sub(r"/t/p/\w+/", "/t/p/w342/" if size == "s" else "/t/p/w500/", url)
    return url


def _address(url: str, size: str) -> str:
    if not url or not known(url) or not os.environ.get("PA_PICS"):
        return url or ""
    return f"/pic?s={size}&u={quote(url, safe='')}"


def small(url: str) -> str:
    return _address(url, "s")


def big(url: str) -> str:
    return _address(url, "b")


def _file(url: str) -> Path:
    return live.cache_file("x").parent / "pics" / hashlib.sha1(url.encode()).hexdigest()


def _type(data: bytes) -> str:
    return next((t for magic, t in TYPES.items() if data.startswith(magic)), "")


async def _get(client, url: str) -> bytes:
    """The picture's bytes, following redirects only to where these sites keep their files."""
    for _ in range(5):
        async with client.stream("GET", url) as r:
            if r.is_redirect:
                url = urljoin(url, r.headers.get("location", ""))
                host = urlsplit(url).hostname or ""
                if urlsplit(url).scheme != "https" or not (host in SITES or host.endswith(ALSO)):
                    return b""
                continue
            if r.status_code != 200:
                return b""
            data = b""
            async for chunk in r.aiter_bytes():
                data += chunk
                if len(data) > LIMIT:
                    return b""
            return data if _type(data) and len(data) > 100 else b""      # not an error page or a 1×1 stand-in
    return b""


async def picture(url: str, size: str) -> bytes:
    """The picture, from here or (the first time) from its site; empty when there is none."""
    import httpx2 as httpx
    url = sized(url, size)
    path = _file(url)
    try:
        return path.read_bytes()
    except OSError:
        pass
    async with _locks.setdefault(url, asyncio.Lock()):
        if path.exists():
            return path.read_bytes()
        try:
            async with httpx.AsyncClient(timeout=20, headers={"User-Agent": "personal-agent-app"}) as client:
                data = await _get(client, url)
        except httpx.HTTPError:
            data = b""
        if data:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".tmp")
                tmp.write_bytes(data)
                tmp.replace(path)
            except OSError:
                pass
    _locks.pop(url, None)
    return data


async def warm(urls: list[str]) -> None:
    """Fetch the small pictures not kept yet, so the pages have them before you scroll to them."""
    gate = asyncio.Semaphore(6)

    async def one(url):
        async with gate:
            await picture(url, "s")
    await asyncio.gather(*(one(u) for u in dict.fromkeys(urls) if known(u) and not _file(sized(u, "s")).exists()))


def with_pictures(app):
    async def answering(scope, receive, send):
        if scope["type"] != "http" or scope.get("path") != "/pic":
            return await app(scope, receive, send)
        query = parse_qs(scope.get("query_string", b"").decode("latin-1"))
        url, size = query.get("u", [""])[0], query.get("s", ["s"])[0]
        data = await picture(url, size) if known(url) else b""
        if data:
            status, headers = 200, [(b"content-type", _type(data).encode()), (b"x-content-type-options", b"nosniff"),
                                    (b"cache-control", b"private, max-age=31536000, immutable")]
        elif known(url):                                  # couldn't get it: let the page try the site itself
            status, headers = 302, [(b"location", url.encode("ascii", "ignore")), (b"cache-control", b"no-store")]
        else:
            status, headers = 404, []
        await send({"type": "http.response.start", "status": status,
                    "headers": [*headers, (b"content-length", str(len(data)).encode())]})
        await send({"type": "http.response.body", "body": data if scope.get("method") != "HEAD" else b""})
    return answering
