"""Origin check (issue #91), defence in depth behind the SameSite=Strict session cookie: a
state-changing `/api` request whose `Origin` header names another site gets 403 `origin_forbidden`.

"Another site" means the Origin's host[:port] differs from the request's own Host header, so nothing
needs configuring per environment: Caddy passes the browser's Host through in production, and Vite's
dev proxy keeps it too. A cross-site request to us still carries our Host but the other site's
Origin. `Origin: null` (sandboxed frames, some redirects) is refused. A request without Origin
passes: some clients don't send it on same-origin requests, and the cookie stays SameSite=Strict.

`allowed_origins` (setting OUALIMP_ALLOWED_ORIGINS, empty by default) lists origins that pass as well.
It exists for the pilot (ADR 0007): the web app's rewrite forwards /api/* to the API with the API's
own Host, so the browser's Origin (the web app) never matches it. A fixed list is used rather than a
forwarded header, which a client could set itself. Compared on scheme, host and port, ignoring case.

Built here rather than through the DomainError handler because it answers before routing, like
ratelimit.py's `rate_limited`."""

from collections.abc import Iterable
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


def normalised_origin(origin: str) -> str | None:
    """`scheme://host[:port]` in lower case, or None when `origin` is not exactly that."""
    try:
        parts = urlsplit(origin)
        parts.port  # noqa: B018 - raises ValueError on a malformed port
    except ValueError:
        return None
    if not parts.scheme or not parts.netloc or parts.path or parts.query or parts.fragment:
        return None
    return f"{parts.scheme}://{parts.netloc}".lower()


class OriginCheckMiddleware:
    def __init__(self, app: ASGIApp, *, allowed_origins: Iterable[str] = ()) -> None:
        self.app = app
        self.allowed = {normalised_origin(o) for o in allowed_origins}  # checked when Settings load

    def _allowed(self, origin: str, host: str) -> bool:
        return _same_origin(origin, host) or (origin != "null" and normalised_origin(origin) in self.allowed)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in SAFE_METHODS and scope["path"].startswith("/api/"):
            headers = Headers(scope=scope)
            origin = headers.get("origin")
            if origin is not None and not self._allowed(origin, headers.get("host", "")):
                await JSONResponse({"detail": "origin_forbidden"}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)
