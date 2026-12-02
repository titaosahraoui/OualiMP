"""Origin check (issue #91), defence in depth behind the SameSite=Strict session cookie: a
state-changing `/api` request whose `Origin` header names another site gets 403 `origin_forbidden`.

"Another site" means the Origin's host[:port] differs from the request's own Host header, so nothing
needs configuring per environment: Caddy passes the browser's Host through in production, and Vite's
dev proxy keeps it too. A cross-site request to us still carries our Host but the other site's
Origin. `Origin: null` (sandboxed frames, some redirects) is refused. A request without Origin
passes: some clients don't send it on same-origin requests, and the cookie stays SameSite=Strict.

Built here rather than through the DomainError handler because it answers before routing, like
ratelimit.py's `rate_limited`."""

from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _same_origin(origin: str, host: str) -> bool:
    if not host or origin == "null":
        return False
    try:
        netloc = urlsplit(origin).netloc
    except ValueError:
        return False
    return netloc.lower() == host.lower()


class OriginCheckMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in SAFE_METHODS and scope["path"].startswith("/api/"):
            headers = Headers(scope=scope)
            origin = headers.get("origin")
            if origin is not None and not _same_origin(origin, headers.get("host", "")):
                await JSONResponse({"detail": "origin_forbidden"}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)
