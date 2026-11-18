"""End-of-day Cash Closing. Services never commit; the caller owns the transaction."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, day_bounds_utc, now_utc
from oualimp.modules.audit import record_event
from oualimp.modules.cashdesk.errors import CashdeskError
from oualimp.modules.cashdesk.models import CashClosing, Deposit, DepositMethod
from oualimp.modules.identity import CurrentUser, Role
from oualimp.money import to_str


def lock_cashier(db: Session, cashier_id: uuid.UUID) -> None:
    """Take the per-Cashier transaction lock (released at commit/rollback; re-entrant).

    Recording a Deposit, cancelling one as a Cashier and closing the desk all take it, so a Deposit
    cannot slip in between computing the expected cash and storing the closing.
    """
    db.execute(
        text("select pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": f"cashdesk:{cashier_id}"}
    )


def expected_cash(db: Session, cashier_id: uuid.UUID, day: date) -> tuple[Decimal, int]:
    """Sum and count of the Cashier's non-cancelled cash Deposits received on that Algiers day."""
    start, end = day_bounds_utc(day)
    total, count = db.execute(
        select(func.coalesce(func.sum(Deposit.amount), 0), func.count()).where(
            Deposit.cashier_id == cashier_id,
            Deposit.method == DepositMethod.CASH,
            Deposit.cancelled_at.is_(None),
            Deposit.at >= start,
            Deposit.at < end,
        )
    ).one()
    return Decimal(total), count


def get_closing(db: Session, cashier_id: uuid.UUID, day: date) -> CashClosing | None:
    return db.scalar(select(CashClosing).where(CashClosing.cashier_id == cashier_id, CashClosing.day == day))


def is_closed(db: Session, cashier_id: uuid.UUID, day: date) -> bool:
    return get_closing(db, cashier_id, day) is not None


def check_day(day: date) -> None:
    if day > algiers_day(now_utc()):
        raise CashdeskError("day_in_future")


def close_cash_desk(
    db: Session, *, day: date, counted_cash: Decimal, note: str | None, actor: CurrentUser
) -> CashClosing:
    check_day(day)
    lock_cashier(db, actor.id)
    if is_closed(db, actor.id, day):
        raise CashdeskError("already_closed")
    expected, _ = expected_cash(db, actor.id, day)
    difference = counted_cash - expected
    if difference != 0 and note is None:
        raise CashdeskError("note_required")

    closing = CashClosing(
        cashier_id=actor.id,
        cashier_name=actor.full_name,
        day=day,
        expected_cash=expected,  # a snapshot: later cancellations by a Manager do not rewrite it
        counted_cash=counted_cash,
        difference=difference,
        note=note,
        at=now_utc(),
    )
    try:
        with db.begin_nested():
            db.add(closing)
            db.flush()
    except IntegrityError:
        raise CashdeskError("already_closed") from None
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="cash_closing.created",
        entity_type="cash_closing",
        entity_id=closing.id,
        data={
            "day": day.isoformat(),
            "expected_cash": to_str(expected),
            "counted_cash": to_str(counted_cash),
            "difference": to_str(difference),
        },
    )
    return closing


def list_closings(db: Session, actor: CurrentUser, *, day: date) -> list[CashClosing]:
    stmt = select(CashClosing).where(CashClosing.day == day)
    if actor.role is Role.CASHIER:
        stmt = stmt.where(CashClosing.cashier_id == actor.id)
    return list(db.scalars(stmt.order_by(CashClosing.cashier_name, CashClosing.at)))
