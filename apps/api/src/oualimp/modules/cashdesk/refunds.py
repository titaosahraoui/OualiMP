"""Refund Decisions and cash Refunds (ADR 0004). Services never commit; the caller owns the transaction."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, day_bounds_utc, now_utc
from oualimp.modules.accounts import EntryKind, balance, lock_account, post_entry
from oualimp.modules.audit import record_event
from oualimp.modules.cashdesk.closings import is_closed, lock_cashier
from oualimp.modules.cashdesk.confirmations import amount_paid
from oualimp.modules.cashdesk.deposits import sees_all
from oualimp.modules.cashdesk.errors import CashdeskError
from oualimp.modules.cashdesk.models import Refund, RefundDecision, RefundDecisionStatus, RefundSource
from oualimp.modules.concrete import Order, OrderIncrease, OrderKind, PendingReturn
from oualimp.modules.identity import CurrentUser
from oualimp.modules.notifications import notify_admins
from oualimp.modules.numbering import next_number
from oualimp.money import to_str


def record_refund_decision(db: Session, ret: PendingReturn, actor: CurrentUser) -> None:
    """Create a pending Refund Decision for money going back to a Customer."""
    if ret.amount <= 0 or ret.order.customer_id is None:
        return
    decision = RefundDecision(
        order_id=ret.order.id,
        order_number=ret.order.number,
        customer_id=ret.order.customer_id,
        source=RefundSource(ret.source),
        ref_type=ret.ref_type,
        ref_id=ret.ref_id,
        label=ret.label,
        amount=ret.amount,
        reason=ret.reason,
        status=RefundDecisionStatus.PENDING,
        created_by=actor.id,
        created_by_name=actor.full_name,
        created_at=now_utc(),
    )
    db.add(decision)
    db.flush()
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="refund_decision.created",
        entity_type="refund_decision",
        entity_id=decision.id,
        data={
            "order": ret.order.number,
            "customer_id": str(ret.order.customer_id),
            "source": ret.source,
            "amount": to_str(ret.amount),
            "reason": ret.reason,
        },
    )
    # Every Refund Decision is created here, pending: the one place that tells the Admins.
    notify_admins(db, kind="refund_decision_pending", reference=ret.order.number, plant_code=ret.order.plant.code)


def hold_cancelled_order_payments(db: Session, order: Order, reason: str, actor: CurrentUser) -> None:
    """Cancel hook: if an unconfirmed sale Order had non-cancelled Order Payments, hold their sum in a Refund Decision."""
    if order.kind is not OrderKind.SALE or order.customer_id is None:
        return
    paid = amount_paid(db, order.id, None)  # a cancelled increase's payments are already held
    if paid <= 0:
        return
    record_refund_decision(
        db,
        PendingReturn(
            order=order,
            amount=paid,
            source=RefundSource.CANCELLATION.value,
            reason=reason,
            ref_type="order",
            ref_id=order.id,
            label=order.number,
        ),
        actor,
    )


def hold_cancelled_increase_payments(db: Session, order: Order, increase: OrderIncrease, actor: CurrentUser) -> None:
    """Increase cancel hook: money already paid toward the cancelled increase is held, never released (ADR 0004)."""
    if order.kind is not OrderKind.SALE or order.customer_id is None:
        return
    paid = amount_paid(db, order.id, increase.id)
    if paid <= 0:
        return
    record_refund_decision(
        db,
        PendingReturn(
            order=order,
            amount=paid,
            source=RefundSource.CANCELLATION.value,
            reason="Augmentation annulée",
            ref_type="order_increase",
            ref_id=increase.id,
            label=order.number,
        ),
        actor,
    )


def held_for_customer(db: Session, customer_id: uuid.UUID) -> Decimal:
    """Total money held in pending Refund Decisions for this Customer."""
    total = db.scalar(
        select(func.coalesce(func.sum(RefundDecision.amount), 0)).where(
            RefundDecision.customer_id == customer_id,
            RefundDecision.status == RefundDecisionStatus.PENDING,
        )
    )
    return Decimal(total).quantize(Decimal("0.01"))


def list_pending_decisions(db: Session) -> list[RefundDecision]:
    """Pending Refund Decisions, oldest first, for the Admin's À valider inbox."""
    stmt = (
        select(RefundDecision)
        .where(RefundDecision.status == RefundDecisionStatus.PENDING)
        .order_by(RefundDecision.created_at, RefundDecision.id)
    )
    return list(db.scalars(stmt))


def _lock_pending_decision(db: Session, decision_id: uuid.UUID) -> RefundDecision:
    stmt = (
        select(RefundDecision)
        .where(RefundDecision.id == decision_id)
        .with_for_update(of=RefundDecision)
        .execution_options(populate_existing=True)
    )
    d = db.scalar(stmt)
    if d is None:
        raise CashdeskError("refund_decision_not_found")
    if d.status is not RefundDecisionStatus.PENDING:
        raise CashdeskError("refund_decision_not_pending")
    return d


def _post_return_credit(db: Session, d: RefundDecision, actor: CurrentUser) -> None:
    """For confirmed orders/adjustments, post the credit entry once the Admin decides (or cash leaves)."""
    if d.source is RefundSource.CANCELLATION:
        return
    kind = EntryKind.ADJUSTMENT if d.source is RefundSource.ADJUSTMENT else EntryKind.ORDER_CREDIT
    post_entry(
        db,
        customer_id=d.customer_id,
        kind=kind,
        amount=d.amount,
        actor=actor,
        label=d.label or d.order_number,
        ref_type=d.ref_type or "order",
        ref_id=d.ref_id or d.order_id,
        note=d.reason,
    )


def _decide(db: Session, decision_id: uuid.UUID, status: RefundDecisionStatus, *, actor: CurrentUser) -> RefundDecision:
    d = _lock_pending_decision(db, decision_id)
    lock_account(db, d.customer_id)
    d.decide(status, by=actor.id, by_name=actor.full_name, at=now_utc())
    db.flush()
    return d


def decide_account_credit(db: Session, decision_id: uuid.UUID, *, actor: CurrentUser) -> RefundDecision:
    """Admin chooses Avoir sur compte: for confirmed orders/adjustments, posts the credit entry; for
    cancelled orders whose payment is already on the ledger, unlocks the held amount."""
    d = _decide(db, decision_id, RefundDecisionStatus.ACCOUNT_CREDIT, actor=actor)
    _post_return_credit(db, d, actor)
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="refund_decision.credited",
        entity_type="refund_decision",
        entity_id=d.id,
        data={
            "order": d.order_number,
            "customer_id": str(d.customer_id),
            "source": d.source.value,
            "amount": to_str(d.amount),
        },
    )
    return d


def cash_refund_allowed(db: Session, d: RefundDecision) -> bool:
    """Cash may only leave the desk if the Customer is not left in Debt once every queued Refund is paid.

    A reduction, early close or Adjustment credit pays out what it credits, so it nets to zero: refused
    while the balance is below zero (the money must go against the Debt). A cancelled Order's payment is
    already on the balance, so paying it out takes it off. Queued, unpaid cancellation Refunds count too."""
    queued = db.scalar(
        select(func.coalesce(func.sum(Refund.amount), 0))
        .join(RefundDecision, RefundDecision.id == Refund.decision_id)
        .where(
            Refund.customer_id == d.customer_id,
            Refund.paid_at.is_(None),
            RefundDecision.source == RefundSource.CANCELLATION,
        )
    )
    out = d.amount if d.source is RefundSource.CANCELLATION else Decimal("0.00")
    return balance(db, d.customer_id) - Decimal(queued) - out >= 0


def decide_cash_refund(db: Session, decision_id: uuid.UUID, *, actor: CurrentUser) -> RefundDecision:
    """Admin chooses Rembourser en espèces: queues a cash Refund for the Cashier without moving cash yet.
    Refused while it would leave the Customer in Debt (`cash_refund_allowed`)."""
    d = _lock_pending_decision(db, decision_id)
    lock_account(db, d.customer_id)
    if not cash_refund_allowed(db, d):
        raise CashdeskError("refund_while_in_debt")
    d.decide(RefundDecisionStatus.CASH_REFUND, by=actor.id, by_name=actor.full_name, at=now_utc())
    db.flush()
    refund = Refund(
        decision_id=d.id,
        order_id=d.order_id,
        order_number=d.order_number,
        customer_id=d.customer_id,
        amount=d.amount,
        created_at=d.decided_at,
    )
    db.add(refund)
    db.flush()
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="refund_decision.cash_ordered",
        entity_type="refund_decision",
        entity_id=d.id,
        data={
            "order": d.order_number,
            "customer_id": str(d.customer_id),
            "source": d.source.value,
            "amount": to_str(d.amount),
            "refund_id": str(refund.id),
        },
    )
    return d


def list_refunds(db: Session, actor: CurrentUser, *, pending: bool = False, day: date | None = None) -> list[Refund]:
    """Pending cash Refunds waiting at the desk, or paid Refunds of one Algiers day."""
    stmt = select(Refund)
    if pending:
        stmt = stmt.where(Refund.paid_at.is_(None)).order_by(Refund.created_at, Refund.id)
    else:
        start, end = day_bounds_utc(day or algiers_day(now_utc()))
        stmt = stmt.where(Refund.paid_at >= start, Refund.paid_at < end)
        if not sees_all(actor):
            stmt = stmt.where(Refund.cashier_id == actor.id)
        stmt = stmt.order_by(Refund.paid_at, Refund.number)
    return list(db.scalars(stmt))


def pay_refund(db: Session, refund_id: uuid.UUID, *, actor: CurrentUser) -> Refund:
    """Cashier pays out a queued cash Refund: records the ledger payout, assigns a shared RC Receipt
    number, and audits. Lock order: cashier -> refund row -> customer account -> number counter -> audit."""
    at = now_utc()
    lock_cashier(db, actor.id)
    r = db.scalar(
        select(Refund)
        .where(Refund.id == refund_id)
        .with_for_update(of=Refund)
        .execution_options(populate_existing=True)
    )
    if r is None:
        raise CashdeskError("refund_not_found")
    if r.paid_at is not None:
        raise CashdeskError("refund_already_paid")
    lock_account(db, r.customer_id)
    if is_closed(db, actor.id, algiers_day(at)):
        raise CashdeskError("cash_desk_closed")

    r.number = next_number(db, "RC", at=at)
    r.cashier_id = actor.id
    r.cashier_name = actor.full_name
    r.paid_at = at
    db.flush()

    d = r.decision
    _post_return_credit(db, d, actor)
    post_entry(
        db,
        customer_id=r.customer_id,
        kind=EntryKind.REFUND,
        amount=-r.amount,
        actor=actor,
        label=r.number,
        ref_type="refund",
        ref_id=r.id,
        note=d.reason,
    )
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="refund.paid",
        entity_type="refund",
        entity_id=r.id,
        data={
            "number": r.number,
            "order": r.order_number,
            "customer_id": str(r.customer_id),
            "amount": to_str(r.amount),
        },
    )
    return r


def get_refund(db: Session, refund_id: uuid.UUID, actor: CurrentUser) -> Refund:
    """A Cashier only sees their own paid Refunds' Receipts; another's is reported as not found."""
    r = db.get(Refund, refund_id)
    if r is None:
        raise CashdeskError("refund_not_found")
    if r.paid_at is None:
        raise CashdeskError("refund_not_paid")
    if not sees_all(actor) and r.cashier_id != actor.id:
        raise CashdeskError("refund_not_found")
    return r
