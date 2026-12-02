"""Per-minute request budgets (issue #89), answered with 429 `rate_limited` before the request reaches
the app (so built here rather than through the DomainError handler, like logs.py's `internal_error`).

In memory: one API process on one VPS, so counters need no shared store; they reset with the process,
which is acceptable. Fixed one-minute windows: a client can fit up to twice a budget across a minute
boundary, which is accepted for these generous limits.

- `POST /api/auth/login`: per client IP. uvicorn runs with --proxy-headers. On the VPS only Caddy can
  reach the API, so `scope["client"]` is the client Caddy saw (Caddy replaces any X-Forwarded-For the
  client sends; keep it that way, see docs/architecture/overview.md §Security). On the pilot (Render),
  FORWARDED_ALLOW_IPS lists the proxies, so uvicorn takes the right-most untrusted address and a
  forged X-Forwarded-For entry changes nothing (tests/test_client_ip.py).
- Every other `/api` request: reads (GET/HEAD/OPTIONS) and writes have separate budgets, per session
  cookie when the cookie has a real token's shape (users behind one office IP don't share), otherwise
  per IP. Keyed by the cookie, not the user, so no database lookup happens here. A made-up cookie per
  request buys nothing: every request also counts toward a per-IP ceiling of IP_FACTOR budgets.
- Never limited: `/api/health*` (the compose healthcheck polls it) and logout (always lets a user out).

The paths are pinned by tests/test_rate_limit.py, which goes through the real routes."""

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from oualimp.clock import now_utc
from oualimp.logs import HEALTH_PATH_PREFIX
from oualimp.modules.identity import SESSION_COOKIE

LOGIN_PATH = "/api/auth/login"
LOGOUT_PATH = "/api/auth/logout"
READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
IP_FACTOR = 10  # per-IP ceiling, in per-session budgets: room for an office of users behind one IP
TOKEN_SHAPE = re.compile(r"[A-Za-z0-9_-]{43}")  # secrets.token_urlsafe(32), as identity issues it

Budget = Literal["login", "read", "write"]


@dataclass(frozen=True)
class RateLimits:
    """Requests per minute: login per client IP; reads and writes per session."""

    login: int
    reads: int
    writes: int


class RateLimitMiddleware:
    def __init__(self, app: ASGIApp, *, limits: RateLimits) -> None:
        self.app = app
        self.limits: dict[Budget, int] = {"login": limits.login, "read": limits.reads, "write": limits.writes}
        self._minute = -1
        self._counts: defaultdict[tuple[str, str], int] = defaultdict(int)

    def _count(self, budget: str, key: str, limit: int) -> bool:
        """Count one request; True while within `limit`."""
        self._counts[(budget, key)] += 1
        return self._counts[(budget, key)] <= limit

    def _allowed(self, scope: Scope) -> bool:
        path, method = scope["path"], scope["method"]
        if not path.startswith("/api/") or path.startswith(HEALTH_PATH_PREFIX) or path == LOGOUT_PATH:
            return True
        minute = int(now_utc().timestamp() // 60)
        if minute != self._minute:  # a new window: forget the previous minute's counters
            self._minute = minute
            self._counts.clear()

        ip = scope["client"][0] if scope.get("client") else "unknown"
        if method == "POST" and path == LOGIN_PATH:
            return self._count("login", ip, self.limits["login"])
        budget: Budget = "read" if method in READ_METHODS else "write"
        limit = self.limits[budget]
        within_ip = self._count(f"{budget}:ip", ip, limit * IP_FACTOR)
        session = Request(scope).cookies.get(SESSION_COOKIE, "")
        key = f"session:{session}" if TOKEN_SHAPE.fullmatch(session) else f"ip:{ip}"
        return self._count(budget, key, limit) and within_ip

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and not self._allowed(scope):
            await JSONResponse({"detail": "rate_limited"}, status_code=429)(scope, receive, send)
            return
        await self.app(scope, receive, send)
