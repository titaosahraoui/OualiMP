"""Structured logging: one JSON object per line on stdout, tagged with the request's ID.

Only the method, path, status and timing of a request are logged, never its body, query string,
headers or cookies, so passwords and session cookies cannot reach the logs.
"""

import contextvars
import json
import logging
import re
import sys
import time
import uuid
from datetime import UTC, datetime

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "X-Request-ID"
# An ID sent by the client (or a proxy) is kept only if it is short and harmless to log.
_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,128}")
# Health checks run every few seconds: logged only when they fail.
HEALTH_PATH_PREFIX = "/api/health"
_QUIET_PATHS = (HEALTH_PATH_PREFIX,)

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)

logger = logging.getLogger("oualimp.http")

# Attributes every LogRecord has; anything else on a record came from `extra=` and is logged as a field
# (except uvicorn's `color_message`, the same message with terminal colour codes).
_RECORD_ATTRS = set(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {
    "message",
    "asctime",
    "taskName",
    "color_message",
}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if (request_id := request_id_var.get()) is not None:
            entry["request_id"] = request_id
        for key, value in vars(record).items():
            if key not in _RECORD_ATTRS and not key.startswith("_"):
                entry[key] = value
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str, ensure_ascii=False)


class _OurHandler(logging.StreamHandler):
    """Marks the handler configure_logging installs, so calling it again replaces it."""


def configure_logging(level: str = "INFO") -> None:
    """JSON lines on stdout for the application and uvicorn. Safe to call more than once."""
    root = logging.getLogger()
    for h in [h for h in root.handlers if isinstance(h, _OurHandler)]:
        root.removeHandler(h)
    handler = _OurHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(level.upper())
    # uvicorn installs its own text handlers; route its loggers through ours instead.
    for name in ("uvicorn", "uvicorn.error"):
        uv = logging.getLogger(name)
        uv.handlers.clear()
        uv.propagate = True
    # RequestContextMiddleware logs each request (with its ID): silence uvicorn's access log,
    # which uvicorn skips when the logger has no handler to reach.
    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.propagate = False


def _incoming_request_id(scope: Scope) -> str | None:
    for name, value in scope.get("headers", []):
        if name == b"x-request-id":
            candidate = value.decode("latin-1")
            return candidate if _VALID_REQUEST_ID.fullmatch(candidate) else None
    return None


class RequestContextMiddleware:
    """Gives every request an ID (the client's `X-Request-ID` if valid, else a new one), echoes it
    in the response, logs one line per request, and turns an unhandled error into a logged
    traceback plus `{"detail": "internal_error"}`."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = _incoming_request_id(scope) or uuid.uuid4().hex
        token = request_id_var.set(request_id)
        status = 500
        started = False
        t0 = time.perf_counter()

        async def send_with_id(message: Message) -> None:
            nonlocal status, started
            if message["type"] == "http.response.start":
                started = True
                status = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception:
            logger.exception("unhandled_error", extra={"method": scope["method"], "path": scope["path"]})
            if started:
                raise
            status = 500
            response = JSONResponse({"detail": "internal_error"}, status_code=500)
            response.headers[REQUEST_ID_HEADER] = request_id
            await response(scope, receive, send)
        finally:
            path = scope["path"]
            if status >= 400 or not path.startswith(_QUIET_PATHS):
                logger.log(
                    logging.WARNING if status >= 500 else logging.INFO,
                    "request",
                    extra={
                        "method": scope["method"],
                        "path": path,
                        "status": status,
                        "duration_ms": round((time.perf_counter() - t0) * 1000, 1),
                    },
                )
            request_id_var.reset(token)
