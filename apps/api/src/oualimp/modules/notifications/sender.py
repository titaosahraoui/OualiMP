"""Sends one Web Push message to one device (ADR 0005). Runs on the pool's threads, after the commit that
queued it; nothing waits for it and nothing retries it. Logs carry the push service's host, never the
endpoint's path or the device's keys."""

import json
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from pywebpush import WebPushException, webpush
from sqlalchemy import delete
from sqlalchemy.orm import Session

from oualimp.config import get_settings
from oualimp.modules.notifications.models import PushSubscription

logger = logging.getLogger("oualimp.notifications")

TTL_SECONDS = 3600  # an approval request is not worth delivering an hour late
GONE = (404, 410)  # the push service no longer knows this subscription


@dataclass(frozen=True)
class Target:
    """A subscription read before the commit, so the pool's threads never touch the request's session."""

    id: uuid.UUID
    endpoint: str
    p256dh: str
    auth: str


def host(endpoint: str) -> str:
    """The push service's host, for logs; never raises (a malformed URL gives "?")."""
    try:
        return urlsplit(endpoint).hostname or "?"
    except ValueError:
        return "?"


def dispatch(sub: Target, payload: dict[str, Any], session_factory: Callable[[], Session]) -> None:
    """Push `payload` to one device; a 404/410 deletes its subscription in a session of its own."""
    try:
        settings = get_settings()
        webpush(
            subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
            data=json.dumps(payload, ensure_ascii=False),
            vapid_private_key=settings.vapid_private_key,
            vapid_claims={"sub": settings.vapid_subject},  # a new dict each time: webpush adds aud and exp to it
            ttl=TTL_SECONDS,
            headers={"Urgency": "high"},
            timeout=10,
        )
    except WebPushException as e:  # its text holds the response body: not logged
        status = getattr(e.response, "status_code", None)
        if status in GONE:
            try:
                _forget(sub, session_factory)
            except Exception as err:
                logger.warning("push_forget_failed", extra={"host": host(sub.endpoint), "error": type(err).__name__})
                return
            logger.info("push_subscription_gone", extra={"host": host(sub.endpoint), "status": status})
        else:
            logger.warning("push_failed", extra={"host": host(sub.endpoint), "status": status})
    except Exception as e:  # network errors name the full URL in their text: log the type only
        logger.warning("push_failed", extra={"host": host(sub.endpoint), "error": type(e).__name__})


def _forget(sub: Target, session_factory: Callable[[], Session]) -> None:
    # By id: if the device has subscribed again since (a new row), that subscription stays.
    with session_factory() as s:
        s.execute(delete(PushSubscription).where(PushSubscription.id == sub.id))
        s.commit()
