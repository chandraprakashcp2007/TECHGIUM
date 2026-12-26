"""The pages may be served by another host, which forwards /api to this server.

The browser then talks to one site only, so no cross-origin access is opened and the strict session
cookie keeps working. The forwarding host proves itself with a secret header. Only then are the
visitor's address (for rate limits) and the other site's Origin believed.
"""

from __future__ import annotations

import hmac

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from healthhalo.settings import Settings

SECRET_HEADER = b"x-healthhalo-origin-secret"


class Forwarded:
    def __init__(self, app: ASGIApp, settings: Settings, max_body: int):
        self.app, self.max_body = app, max_body
        self.secret = settings.origin_secret.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = scope["headers"]
        sent = [v for k, v in headers if k == SECRET_HEADER]
        trusted = bool(self.secret) and len(sent) == 1 and hmac.compare_digest(sent[0], self.secret)
        scope = {
            **scope,
            "headers": [(k, v) for k, v in headers if k != SECRET_HEADER],
            "healthhalo.forwarded": trusted,
        }
        if trusted:
            address = [v.decode("latin-1").strip() for k, v in headers if k == b"x-real-ip"]
            if len(address) == 1 and address[0]:
                scope["client"] = (address[0][:45], 0)
        if any(k == b"transfer-encoding" for k, _ in headers):
            receive = await self._measured(scope, receive)
        await self.app(scope, receive, send)

    async def _measured(self, scope: Scope, receive: Receive) -> Receive:
        """A forwarder may leave out the length. Read the body up to the limit and add it."""
        body, more = b"", True
        while more and len(body) <= self.max_body:
            message = await receive()
            if message["type"] != "http.request":
                break
            body += message.get("body", b"")
            more = message.get("more_body", False)
        scope["headers"] = [
            (k, v) for k, v in scope["headers"] if k not in (b"transfer-encoding", b"content-length")
        ] + [(b"content-length", str(len(body)).encode())]  # fmt: skip
        first = True

        async def replay() -> Message:
            nonlocal first
            if first:
                first = False
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        return replay
