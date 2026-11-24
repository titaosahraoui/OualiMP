"""The Customer Account's available balance: what an Account Debit may take (ADR 0004).

The balance counts every Order Payment credit, but money already paid toward a charge that is not yet
confirmed belongs to that charge: a cash or cheque payment sits on the balance until the charge is
posted, and an Account Debit posts nothing, so its amount is still on the balance too. Both are taken
off. Never below zero: an existing Debt leaves nothing to debit.
Money held in a Refund Decision is to be taken off too once Refund Decisions exist (slice 5).
Read these under the Customer's account lock (`lock_account`) when acting on them."""

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from oualimp.modules.accounts import balance
from oualimp.modules.cashdesk.models import OrderPayment, OrderPaymentMethod
from oualimp.modules.concrete import payable_charges_of

ZERO = Decimal("0.00")


def _pending_payments(db: Session, customer_id: uuid.UUID) -> list[tuple[OrderPaymentMethod, Decimal]]:
    """(method, amount) of the Customer's non-cancelled Order Payments toward charges still awaiting payment."""
    open_charges = payable_charges_of(db, customer_id)
    if not open_charges:
        return []
    rows = db.execute(
        select(OrderPayment.order_id, OrderPayment.increase_id, OrderPayment.method, OrderPayment.amount).where(
            OrderPayment.customer_id == customer_id,
            OrderPayment.order_id.in_({o for o, _ in open_charges}),
            OrderPayment.cancelled_at.is_(None),
        )
    )
    return [(m, a) for o, i, m, a in rows if (o, i) in open_charges]


def available_balance(db: Session, customer_id: uuid.UUID) -> Decimal:
    committed = sum((a for _, a in _pending_payments(db, customer_id)), ZERO)
    return max(ZERO, balance(db, customer_id) - committed)


def would_unback_pending_debits(db: Session, customer_id: uuid.UUID, amount: Decimal) -> bool:
    """Whether taking `amount` off the balance would leave Account Debits of unconfirmed charges without
    the money behind them."""
    pending = _pending_payments(db, customer_id)
    if not any(m is OrderPaymentMethod.ACCOUNT_DEBIT for m, _ in pending):
        return False
    return balance(db, customer_id) - amount < sum((a for _, a in pending), ZERO)
