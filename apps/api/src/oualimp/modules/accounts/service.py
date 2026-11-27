"""The Customer Account ledger. Services never commit; the caller owns the transaction."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from oualimp.clock import now_utc
from oualimp.modules.accounts.models import AccountEntry, EntryKind
from oualimp.modules.identity import CurrentUser


HeldProvider = Callable[[Session, uuid.UUID], Decimal]
_HELD_PROVIDER: HeldProvider | None = None


def register_held_provider(fn: HeldProvider) -> None:
    """Called by cashdesk to expose money held in pending Refund Decisions on the Customer Account."""
    global _HELD_PROVIDER
    _HELD_PROVIDER = fn


def held_amount(db: Session, customer_id: uuid.UUID) -> Decimal:
    if _HELD_PROVIDER is None:
        return Decimal("0.00")
    return _HELD_PROVIDER(db, customer_id)


@dataclass(frozen=True)
class StatementLine:
    seq: int
    at: datetime
    kind: EntryKind
    amount: Decimal
    balance_after: Decimal
    label: str | None
    ref_type: str | None
    ref_id: uuid.UUID | None
    note: str | None
    actor_name: str | None


def lock_account(db: Session, customer_id: uuid.UUID) -> None:
    """Take the per-Customer transaction lock (released at commit/rollback; re-entrant).

    Call it before `balance()` whenever a decision depends on the balance and a post may follow,
    so concurrent transactions for the same Customer are serialised.

    Lock order across modules: Cashier (cashdesk) -> order row (concrete `open_charge`) -> Customer
    account (this lock) -> document number counter (`next_number`) -> audit. Take this lock after the
    order row and before numbering, never the other way round.
    """
    db.execute(
        text("select pg_advisory_xact_lock(hashtextextended(:customer_id, 0))"), {"customer_id": str(customer_id)}
    )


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
    """Append an entry, holding the Customer's account lock until the transaction ends.

    The lock is taken here, so it only protects the post itself. A caller whose decision depends on
    the balance (e.g. a credit check) must call `lock_account` BEFORE `balance()`; the lock is
    re-entrant, so post_entry then takes it again harmlessly.
    """
    lock_account(db, customer_id)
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


def balance(db: Session, customer_id: uuid.UUID, *, before: int | None = None) -> Decimal:
    """Sum of the Customer's entries; with `before` (a seq), the balance just before that entry."""
    stmt = select(func.coalesce(func.sum(AccountEntry.amount), 0)).where(AccountEntry.customer_id == customer_id)
    if before is not None:
        stmt = stmt.where(AccountEntry.seq < before)
    return Decimal(db.scalar(stmt))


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
            AccountEntry.ref_type,
            AccountEntry.ref_id,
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
