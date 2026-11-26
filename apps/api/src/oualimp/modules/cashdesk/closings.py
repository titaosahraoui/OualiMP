"""End-of-day Cash Closing. Services never commit; the caller owns the transaction."""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, day_bounds_utc, now_utc
from oualimp.modules.audit import record_event
from oualimp.modules.cashdesk.errors import CashdeskError
from oualimp.modules.cashdesk.models import (
    CashClosing,
    Deposit,
    DepositMethod,
    OrderPayment,
    OrderPaymentMethod,
    Refund,
)
from oualimp.modules.identity import CurrentUser, Role
from oualimp.money import to_str


def lock_cashier(db: Session, cashier_id: uuid.UUID) -> None:
    """Take the per-Cashier transaction lock (released at commit/rollback; re-entrant).

    Recording an Account Top-up or an Order Payment, paying a Refund, cancelling a Top-up as a Cashier,
    cancelling an Order Payment (whoever cancels it) and closing the desk all take it, so no movement
    slips in between computing the expected cash and storing the closing.
    """
    db.execute(
        text("select pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": f"cashdesk:{cashier_id}"}
    )


@dataclass(frozen=True)
class CashSummary:
    """A Cashier's money movements of one Algiers day, as the Cash Closing counts them (ADR 0004).
    Account Debit and Internal payments move no money and are left out."""

    cash_top_ups: Decimal
    cash_top_up_count: int
    cash_order_payments: Decimal
    cash_order_payment_count: int
    cash_refunds: Decimal  # cash Refunds paid out
    cash_refund_count: int
    cheque_total: Decimal  # cheque Top-ups and Order Payments, taken to the bank
    cheque_count: int

    @property
    def expected_cash(self) -> Decimal:
        return self.cash_top_ups + self.cash_order_payments - self.cash_refunds


def _sum_count(db: Session, model, *where) -> tuple[Decimal, int]:
    total, count = db.execute(select(func.coalesce(func.sum(model.amount), 0), func.count()).where(*where)).one()
    return Decimal(total).quantize(Decimal("0.01")), count


def cash_summary(db: Session, cashier_id: uuid.UUID, day: date) -> CashSummary:
    """The Cashier's non-cancelled Top-ups and Order Payments, and paid cash Refunds, of that Algiers day."""
    start, end = day_bounds_utc(day)

    def deposits(method: DepositMethod) -> tuple[Decimal, int]:
        return _sum_count(
            db,
            Deposit,
            Deposit.cashier_id == cashier_id,
            Deposit.method == method,
            Deposit.cancelled_at.is_(None),
            Deposit.at >= start,
            Deposit.at < end,
        )

    def payments(method: OrderPaymentMethod) -> tuple[Decimal, int]:
        return _sum_count(
            db,
            OrderPayment,
            OrderPayment.cashier_id == cashier_id,
            OrderPayment.method == method,
            OrderPayment.cancelled_at.is_(None),
            OrderPayment.at >= start,
            OrderPayment.at < end,
        )

    top_ups, top_up_count = deposits(DepositMethod.CASH)
    order_payments, order_payment_count = payments(OrderPaymentMethod.CASH)
    refunds, refund_count = _sum_count(
        db, Refund, Refund.cashier_id == cashier_id, Refund.paid_at >= start, Refund.paid_at < end
    )
    cheque_top_ups, cheque_top_up_count = deposits(DepositMethod.CHEQUE)
    cheque_payments, cheque_payment_count = payments(OrderPaymentMethod.CHEQUE)
    return CashSummary(
        cash_top_ups=top_ups,
        cash_top_up_count=top_up_count,
        cash_order_payments=order_payments,
        cash_order_payment_count=order_payment_count,
        cash_refunds=refunds,
        cash_refund_count=refund_count,
        cheque_total=cheque_top_ups + cheque_payments,
        cheque_count=cheque_top_up_count + cheque_payment_count,
    )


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
    summary = cash_summary(db, actor.id, day)
    expected = summary.expected_cash
    difference = counted_cash - expected
    if difference != 0 and note is None:
        raise CashdeskError("note_required")

    closing = CashClosing(
        cashier_id=actor.id,
        cashier_name=actor.full_name,
        day=day,
        expected_cash=expected,  # a snapshot: later cancellations by a Manager or Admin do not rewrite it
        cash_top_ups=summary.cash_top_ups,
        cash_order_payments=summary.cash_order_payments,
        cash_refunds=summary.cash_refunds,
        cheque_count=summary.cheque_count,
        cheque_total=summary.cheque_total,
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
