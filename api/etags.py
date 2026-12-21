import asyncio
import hashlib
from typing import Iterable, List, Tuple

from starlette.types import ASGIApp, Message, Receive, Scope, Send

REVALIDATE = (b"cache-control", b"private, no-cache")
DROPPED_ON_304 = {b"content-length", b"content-type", b"content-encoding"}


def body_tag(body: bytes) -> bytes:
    return b'W/"' + hashlib.sha256(body).hexdigest()[:32].encode() + b'"'


def _matches(if_none_match: bytes, tag: bytes) -> bool:
    return any(candidate.strip() in (tag, b"*") for candidate in if_none_match.split(b","))


class ETagMiddleware:
    def __init__(self, app: ASGIApp, prefixes: Iterable[str]):
        self.app = app
        self.prefixes = tuple(prefixes)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "GET" or not scope["path"].startswith(self.prefixes):
            await self.app(scope, receive, send)
            return
        if_none_match = dict(scope["headers"]).get(b"if-none-match", b"")
        start: Message = {}
        body: List[bytes] = []

        async def tagging_send(message: Message) -> None:
            nonlocal start
            if message["type"] == "http.response.start":
                start = message
                return
            if message["type"] != "http.response.body":
                await send(message)
                return
            body.append(message.get("body", b""))
            if message.get("more_body", False):
                return
            await self._finish(send, start, b"".join(body), if_none_match)

        await self.app(scope, receive, tagging_send)

    @staticmethod
    async def _finish(send: Send, start: Message, body: bytes, if_none_match: bytes) -> None:
        headers: List[Tuple[bytes, bytes]] = list(start.get("headers", []))
        if start["status"] != 200:
            await send(start)
            await send({"type": "http.response.body", "body": body})
            return
        tag = await asyncio.to_thread(body_tag, body)
        headers += [(b"etag", tag), REVALIDATE]
        if if_none_match and _matches(if_none_match, tag):
            kept = [(name, value) for name, value in headers if name.lower() not in DROPPED_ON_304]
            await send({"type": "http.response.start", "status": 304, "headers": kept})
            await send({"type": "http.response.body", "body": b""})
            return
        await send({**start, "headers": headers})
        await send({"type": "http.response.body", "body": body})
