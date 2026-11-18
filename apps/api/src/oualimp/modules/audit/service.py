"""Writing and checking the audit trail.

Each event's hash covers the previous event's hash and the event's own content, so changing or
removing any past event breaks every hash after it (`verify_chain` finds the first break).
Writers take a transaction-scoped advisory lock so the chain stays linear under concurrency.
"""

import hashlib
import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from oualimp.modules.audit.models import AuditEvent

GENESIS = "0" * 64
_CHAIN_LOCK = 0x0A0D17  # arbitrary constant key for pg_advisory_xact_lock


def _digest(prev_hash: str, *, at: datetime, actor_id: uuid.UUID | None, actor_name: str | None,
            action: str, entity_type: str, entity_id: uuid.UUID | None, data: dict[str, Any]) -> str:
    canonical = json.dumps(
        [prev_hash, at.isoformat(), str(actor_id) if actor_id else None, actor_name, action, entity_type,
         str(entity_id) if entity_id else None, data],
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def record_event(
    db: Session,
    *,
    actor_id: uuid.UUID | None,
    actor_name: str | None,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None,
    data: dict[str, Any],
) -> AuditEvent:
    """Append an event in the caller's transaction (never commits). `action` is `<entity>.<verb>`."""
    db.execute(text("select pg_advisory_xact_lock(:k)"), {"k": _CHAIN_LOCK})
    prev = db.scalar(select(AuditEvent.hash).order_by(AuditEvent.seq.desc()).limit(1)) or GENESIS
    at = datetime.now(UTC)
    fields = dict(at=at, actor_id=actor_id, actor_name=actor_name, action=action, entity_type=entity_type,
                  entity_id=entity_id, data=data)
    event = AuditEvent(**fields, prev_hash=prev, hash=_digest(prev, **fields))
    db.add(event)
    db.flush()
    return event


def _in_order(db: Session) -> Iterator[AuditEvent]:
    return db.scalars(select(AuditEvent).order_by(AuditEvent.seq).execution_options(yield_per=500))


def verify_chain(db: Session) -> int | None:
    """Return the seq of the first event whose hash does not match, or None if the chain is intact."""
    prev = GENESIS
    for e in _in_order(db):
        expected = _digest(prev, at=e.at, actor_id=e.actor_id, actor_name=e.actor_name, action=e.action,
                           entity_type=e.entity_type, entity_id=e.entity_id, data=e.data)
        if e.prev_hash != prev or e.hash != expected:
            return e.seq
        prev = e.hash
    return None


def count_events(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(AuditEvent)) or 0


def list_events(db: Session, *, limit: int, before: int | None) -> tuple[list[AuditEvent], int | None]:
    """Newest first. Returns the page and the cursor for the next (older) page, if any."""
    q = select(AuditEvent).order_by(AuditEvent.seq.desc()).limit(limit + 1)
    if before is not None:
        q = q.where(AuditEvent.seq < before)
    rows = list(db.scalars(q))
    page = rows[:limit]
    return page, (page[-1].seq if len(rows) > limit else None)
