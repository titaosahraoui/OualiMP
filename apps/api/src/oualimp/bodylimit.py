"""Request body cap (issue #93): a body over `max_bytes` gets 413 `request_too_large` before the
route runs. On the VPS Caddy caps /api/* bodies first; the pilot (ADR 0007) has nothing in front of
the API that caps at 1 MB, so the API enforces it too.

A declared Content-Length over the cap is refused before the app is called. A body without one
(chunked) is counted as the app reads it: once over, the client gets the 413, the app is told the
client disconnected, and whatever the app sends afterwards is dropped.

Pure ASGI, like ratelimit.py, so it answers before routing and never buffers the body."""

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

TOO_LARGE = JSONResponse({"detail": "request_too_large"}, status_code=413)


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp, *, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = Headers(scope=scope).get("content-length")
        if declared is not None and declared.isdigit() and int(declared) > self.max_bytes:
            await TOO_LARGE(scope, receive, send)
            return

        received = 0
        refused = False  # over the cap: the app reads a disconnect from now on
        answered = False  # the 413 went out: the app's own response is dropped
        response_started = False

        async def counting_receive() -> Message:
            nonlocal received, refused, answered
            if refused:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    refused = True
                    if not response_started:
                        await TOO_LARGE(scope, receive, send)
                        answered = True
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal response_started
            if answered:
                return
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        await self.app(scope, counting_receive, guarded_send)
