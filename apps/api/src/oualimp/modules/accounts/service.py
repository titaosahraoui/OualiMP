"""The Customer Account ledger. Services never commit; the caller owns the transaction."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from oualimp.clock import now_utc
from oualimp.modules.accounts.models import AccountEntry, EntryKind
from oualimp.modules.identity import CurrentUser


@dataclass(frozen=True)
class StatementLine:
    seq: int
    at: datetime
    kind: EntryKind
    amount: Decimal
    balance_after: Decimal
    label: str | None
    note: str | None
    actor_name: str | None


def post_entry(
    db: Session,
    *,
    customer_id: uuid.UUID,
    kind: EntryKind,
    amount: Decimal,
    actor: CurrentUser | None,
    label: str | None = None,
    ref_type: str | None = None,
    ref_id: uuid.UUID | None = None,
    note: str | None = None,
) -> AccountEntry:
    """Append an entry. Serialised per Customer so a balance read followed by a post is atomic."""
    db.execute(
        text("select pg_advisory_xact_lock(hashtextextended(:customer_id, 0))"), {"customer_id": str(customer_id)}
    )
    entry = AccountEntry(
        customer_id=customer_id,
        at=now_utc(),
        kind=kind,
        amount=amount,
        label=label,
        ref_type=ref_type,
        ref_id=ref_id,
        actor_id=actor.id if actor else None,
        actor_name=actor.username if actor else None,
        note=note,
    )
    db.add(entry)
    db.flush()
    return entry


def balance(db: Session, customer_id: uuid.UUID) -> Decimal:
    total = db.scalar(
        select(func.coalesce(func.sum(AccountEntry.amount), 0)).where(AccountEntry.customer_id == customer_id)
    )
    return Decimal(total)


def statement(
    db: Session, customer_id: uuid.UUID, *, limit: int, before: int | None = None
) -> tuple[list[StatementLine], int | None]:
    """Newest first. `before` is a seq cursor; the second value is the cursor for the next page, if any."""
    running = func.sum(AccountEntry.amount).over(order_by=AccountEntry.seq).label("balance_after")
    # The running balance covers the whole history; paging filters the rows afterwards.
    history = (
        select(
            AccountEntry.seq,
            AccountEntry.at,
            AccountEntry.kind,
            AccountEntry.amount,
            AccountEntry.label,
            AccountEntry.note,
            AccountEntry.actor_name,
            running,
        )
        .where(AccountEntry.customer_id == customer_id)
        .subquery()
    )
    query = select(history).order_by(history.c.seq.desc()).limit(limit + 1)
    if before is not None:
        query = query.where(history.c.seq < before)
    rows = db.execute(query).all()
    lines = [StatementLine(**row._asdict()) for row in rows[:limit]]
    return lines, (lines[-1].seq if len(rows) > limit else None)
