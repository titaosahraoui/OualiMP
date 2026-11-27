"""The Customer Account's available balance: what an Account Debit may take (ADR 0004).

The balance counts every Order Payment credit, but money already paid toward a charge that is not yet
confirmed belongs to that charge: a cash or cheque payment sits on the balance until the charge is
posted, and an Account Debit posts nothing, so its amount is still on the balance too. Both are taken
off. Never below zero: an existing Debt leaves nothing to debit.
Money held in a pending Refund Decision is taken off too (`held_on_balance`).
Read these under the Customer's account lock (`lock_account`) when acting on them."""

import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from oualimp.modules.accounts import balance
from oualimp.modules.cashdesk.models import (
    OrderPayment,
    OrderPaymentMethod,
    Refund,
    RefundDecision,
    RefundDecisionStatus,
    RefundSource,
)
from oualimp.modules.concrete import applied_increase_ids, payable_charges_of

ZERO = Decimal("0.00")


def held_on_balance(db: Session, customer_id: uuid.UUID) -> Decimal:
    """Held money that already sits on `balance` (from cancelled Orders' Order Payments) and must be excluded
    from `available_balance` until either credited to the account or paid out as cash."""
    pending = db.scalar(
        select(func.coalesce(func.sum(RefundDecision.amount), 0)).where(
            RefundDecision.customer_id == customer_id,
            RefundDecision.source == RefundSource.CANCELLATION,
            RefundDecision.status == RefundDecisionStatus.PENDING,
        )
    )
    unpaid_cash = db.scalar(
        select(func.coalesce(func.sum(Refund.amount), 0))
        .join(RefundDecision, RefundDecision.id == Refund.decision_id)
        .where(
            Refund.customer_id == customer_id,
            Refund.paid_at.is_(None),
            RefundDecision.source == RefundSource.CANCELLATION,
        )
    )
    return (Decimal(pending) + Decimal(unpaid_cash)).quantize(Decimal("0.01"))


def _pending_payments(db: Session, customer_id: uuid.UUID) -> list[tuple[OrderPaymentMethod, Decimal]]:
    """(method, amount) of the Customer's non-cancelled Order Payments toward charges still awaiting payment,
    counted as `amount_paid` counts them: an applied increase is part of its Order, so its payments count
    toward the Order once the Order is reopened, and are no more available than the Order's own."""
    open_charges = payable_charges_of(db, customer_id)
    if not open_charges:
        return []
    order_ids = {o for o, _ in open_charges}
    applied = applied_increase_ids(db, list(order_ids))
    rows = db.execute(
        select(OrderPayment.order_id, OrderPayment.increase_id, OrderPayment.method, OrderPayment.amount).where(
            OrderPayment.customer_id == customer_id,
            OrderPayment.order_id.in_(order_ids),
            OrderPayment.cancelled_at.is_(None),
        )
    )
    return [(m, a) for o, i, m, a in rows if (o, None if i in applied else i) in open_charges]


def available_balance(db: Session, customer_id: uuid.UUID) -> Decimal:
    committed = sum((a for _, a in _pending_payments(db, customer_id)), ZERO)
    return max(ZERO, balance(db, customer_id) - committed - held_on_balance(db, customer_id))


def pending_account_debits(db: Session, customer_id: uuid.UUID) -> Decimal:
    """Account Debits toward charges not yet confirmed: they posted nothing, so only the balance backs them."""
    pending = _pending_payments(db, customer_id)
    return sum((a for m, a in pending if m is OrderPaymentMethod.ACCOUNT_DEBIT), ZERO)


def is_free(db: Session, customer_id: uuid.UUID, amount: Decimal) -> bool:
    """Whether `amount` can come off the balance without being already spent: once taken off, the balance
    still covers the payments toward unconfirmed charges and the held money, and is not in Debt. Money
    that paid a confirmed charge, or went against a Debt, is no longer free."""
    committed = sum((a for _, a in _pending_payments(db, customer_id)), ZERO)
    return balance(db, customer_id) - amount >= committed + held_on_balance(db, customer_id)
