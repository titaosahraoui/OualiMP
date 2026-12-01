"""Writing and checking the audit trail.

Each event's hash covers the previous event's hash and the event's own content, so changing or
removing any past event breaks every hash after it (`verify_chain` finds the first break).
Writers take a transaction-scoped advisory lock so the chain stays linear under concurrency.

What this does and does not protect against (ADR 0003): the DB trigger stops the application and
anyone using it from editing or deleting events; the chain detects edits made around the trigger.
Someone holding the database owner's credentials can still drop the newest events or rewrite the
tail and recompute hashes. `audit-verify` prints the head (seq + hash) so it can be recorded
outside the database (e.g. with each nightly backup) and compared later.

Rules for writers:
- `data` holds only str, int, bool, None, lists and dicts with str keys. Money and other decimals
  go in as strings ("12500.00"): floats/Decimal do not survive a JSONB round-trip unchanged.
- Transactions must run at READ COMMITTED (PostgreSQL's default); see `record_event`.
"""

import hashlib
import json
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from oualimp.clock import day_bounds_utc
from oualimp.modules.audit.models import AuditEvent

GENESIS = "0" * 64
_CHAIN_LOCK = 0x0A0D17  # arbitrary constant key for pg_advisory_xact_lock


def _digest(
    prev_hash: str,
    *,
    at: datetime,
    actor_id: uuid.UUID | None,
    actor_name: str | None,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None,
    data: dict[str, Any],
) -> str:
    canonical = json.dumps(
        # Always UTC: the DB hands timestamps back in the session's time zone.
        [
            prev_hash,
            at.astimezone(UTC).isoformat(),
            str(actor_id) if actor_id else None,
            actor_name,
            action,
            entity_type,
            str(entity_id) if entity_id else None,
            data,
        ],
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def _check_data(value: Any, path: str = "data") -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, list):
        for i, v in enumerate(value):
            _check_data(v, f"{path}[{i}]")
        return
    if isinstance(value, dict):
        for k, v in value.items():
            if not isinstance(k, str):
                raise TypeError(f"audit data keys must be strings: {path}")
            _check_data(v, f"{path}.{k}")
        return
    raise TypeError(
        f"audit data must hold only str/int/bool/None/list/dict (money as strings): {path} is {type(value).__name__}"
    )


def changes(before: dict[str, Any], after: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Only the fields whose value changed, as {field: {"from": old, "to": new}}."""
    return {k: {"from": before[k], "to": after[k]} for k in after if before[k] != after[k]}


def head(db: Session) -> tuple[int, str] | None:
    """The newest event's (seq, hash), to be recorded outside the database."""
    row = db.execute(select(AuditEvent.seq, AuditEvent.hash).order_by(AuditEvent.seq.desc()).limit(1)).first()
    return (row.seq, row.hash) if row else None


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
    _check_data(data)
    # Under REPEATABLE READ/SERIALIZABLE the "last hash" read below would use a snapshot taken
    # before the lock wait, so two writers could chain onto the same predecessor.
    if db.scalar(text("select current_setting('transaction_isolation')")) != "read committed":
        raise RuntimeError("record_event requires READ COMMITTED isolation")
    db.execute(text("select pg_advisory_xact_lock(:k)"), {"k": _CHAIN_LOCK})
    prev = db.scalar(select(AuditEvent.hash).order_by(AuditEvent.seq.desc()).limit(1)) or GENESIS
    at = datetime.now(UTC)
    fields = dict(
        at=at,
        actor_id=actor_id,
        actor_name=actor_name,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        data=data,
    )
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
        expected = _digest(
            prev,
            at=e.at,
            actor_id=e.actor_id,
            actor_name=e.actor_name,
            action=e.action,
            entity_type=e.entity_type,
            entity_id=e.entity_id,
            data=e.data,
        )
        if e.prev_hash != prev or e.hash != expected:
            return e.seq
        prev = e.hash
    return None


def count_events(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(AuditEvent)) or 0


def list_events(
    db: Session,
    *,
    limit: int,
    page: int,
    actor: str | None = None,
    entity_type: str | None = None,
    day_from: date | None = None,
    day_to: date | None = None,
) -> tuple[list[AuditEvent], int]:
    """Newest first. Returns page `page` (1-based, `limit` events each) and how many events match.

    Numbered pages, unlike the keyset paging of the other growing lists: the Journal is browsed by
    page number, and the log only ever grows at the front, so offsets stay stable while reading.
    `actor` is the exact username; `day_from` / `day_to` are Algiers calendar days, both inclusive.
    """
    q = select(AuditEvent)
    if actor is not None:
        q = q.where(AuditEvent.actor_name == actor)
    if entity_type is not None:
        q = q.where(AuditEvent.entity_type == entity_type)
    if day_from is not None:
        q = q.where(AuditEvent.at >= day_bounds_utc(day_from)[0])
    if day_to is not None:
        q = q.where(AuditEvent.at < day_bounds_utc(day_to)[1])
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    events = db.scalars(q.order_by(AuditEvent.seq.desc()).offset((page - 1) * limit).limit(limit))
    return list(events), total
