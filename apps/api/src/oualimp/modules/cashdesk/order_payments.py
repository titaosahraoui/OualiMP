"""Order Payments at the cash desk (ADR 0004). Services never commit; the caller owns the transaction.

An Order Payment is money received for one charge: a sale awaiting payment, or one of its pending
quantity increases. Cash and cheque credit the Customer Account (`order_payment` entry); an Account Debit
posts nothing and may not exceed the available balance (available.py). When nothing is left to pay,
the same transaction confirms the charge (`order_charge` entry, Order opened or increase applied).

The exception is an Internal Order, paid only with the Internal method (and the only Order that may use
it): amount 0, no Customer Account and no ledger entry, but a Receipt and an audit event like any payment.
It confirms the Order at once, and is taken even after the Cash Closing since no money moves.

Lock order as in deposits.py: cashier -> order row (`open_charge`) -> account (sales only) -> number
counter -> audit."""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, day_bounds_utc, now_utc
from oualimp.modules.accounts import EntryKind, lock_account, post_entry
from oualimp.modules.audit import record_event
from oualimp.modules.cashdesk.available import available_balance
from oualimp.modules.cashdesk.closings import is_closed, lock_cashier
from oualimp.modules.cashdesk.confirmations import ConfirmationResult, _confirm, amount_paid
from oualimp.modules.cashdesk.deposits import sees_all
from oualimp.modules.cashdesk.errors import CashdeskError
from oualimp.modules.cashdesk.models import OrderPayment, OrderPaymentMethod
from oualimp.modules.concrete import OrderKind, PayableCharge, PendingCharge, list_payable, open_charge
from oualimp.modules.customers import get_customer
from oualimp.modules.identity import CurrentUser
from oualimp.modules.numbering import next_number
from oualimp.money import to_str


@dataclass(frozen=True)
class PaymentResult:
    payment: OrderPayment
    confirmation: ConfirmationResult | None  # set when this payment left nothing to pay


@dataclass(frozen=True)
class QueueItem:
    charge: PayableCharge
    paid: Decimal

    @property
    def left_to_pay(self) -> Decimal:
        return max(Decimal("0.00"), self.charge.amount - self.paid)

    @property
    def payer_name(self) -> str:
        """The Customer, or the Internal Order's recipient (as `OrderPayment.payer_name`)."""
        order = self.charge.order
        return order.customer.display_name if order.customer is not None else order.internal_recipient or ""


def record_order_payment(
    db: Session,
    *,
    order_id: uuid.UUID | None = None,
    increase_id: uuid.UUID | None = None,
    method: OrderPaymentMethod,
    amount: Decimal,
    reference: str | None,
    bank: str | None,
    actor: CurrentUser,
) -> PaymentResult:
    # Validate what needs no lock before taking a number, so a refusal never leaves a gap.
    amount = Decimal(amount)  # the API hands Money over as its string form
    if method is OrderPaymentMethod.CHEQUE:
        if reference is None:
            raise CashdeskError("reference_required")
        if bank is None:
            raise CashdeskError("bank_required")

    at = now_utc()
    lock_cashier(db, actor.id)  # serialise with close_cash_desk
    charge = open_charge(db, actor, order_id=order_id, increase_id=increase_id)  # locks the Order (409/403/404)
    order = charge.order
    internal = order.kind is OrderKind.INTERNAL
    if internal != (method is OrderPaymentMethod.INTERNAL):
        raise CashdeskError("method_not_allowed")  # Internal is for Internal Orders, and they take nothing else
    if not internal and amount <= 0:
        raise CashdeskError("amount_required")
    customer = None
    if not internal:
        customer = get_customer(db, order.customer_id)
        if not customer.active:
            raise CashdeskError("customer_inactive")
        lock_account(db, customer.id)
    if not internal and is_closed(db, actor.id, algiers_day(at)):
        raise CashdeskError("cash_desk_closed")
    left = charge.amount - amount_paid(db, order.id, charge.increase_id)
    if amount > left:
        raise CashdeskError("amount_exceeds_left_to_pay")
    debit = method is OrderPaymentMethod.ACCOUNT_DEBIT
    if debit:
        reference = bank = None
        if amount > available_balance(db, customer.id):  # read under the account lock taken above
            raise CashdeskError("insufficient_balance")

    payment = OrderPayment(
        number=next_number(db, "RC", at=at),
        order_id=order.id,
        increase_id=charge.increase_id,
        order_number=order.number,
        customer_id=None if customer is None else customer.id,
        internal_recipient=order.internal_recipient if internal else None,
        method=method,
        amount=amount,
        charge_ttc=charge.amount,
        left_after=left - amount,
        reference=reference,
        bank=bank,
        cashier_id=actor.id,
        cashier_name=actor.full_name,
        at=at,
    )
    db.add(payment)
    db.flush()
    # Internal: no Customer Account. Account Debit: the money is already on the account, nothing to credit.
    if customer is not None and not debit:
        post_entry(
            db,
            customer_id=customer.id,
            kind=EntryKind.ORDER_PAYMENT,
            amount=amount,
            actor=actor,
            label=payment.number,
            ref_type="order_payment",
            ref_id=payment.id,
            note=order.number,
        )
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="order_payment.recorded",
        entity_type="order_payment",
        entity_id=payment.id,
        data={
            "number": payment.number,
            "order": order.number,
            "increase_id": None if charge.increase_id is None else str(charge.increase_id),
            "method": method.value,
            "amount": to_str(amount),
            "left_after": to_str(payment.left_after),
        },
    )
    confirmation = None
    if internal:
        confirmation = _confirm_internal(charge)
    elif payment.left_after == 0:
        confirmation = _confirm(db, charge, actor)
    return PaymentResult(payment=payment, confirmation=confirmation)


def _confirm_internal(charge: PendingCharge) -> ConfirmationResult:
    """An Internal Order has no price and no Customer Account: nothing to charge, only open it."""
    charge.apply()
    return ConfirmationResult(order=charge.order, balance_after=None, override_used=False, amount_ttc=charge.amount)


def paid_by_charge(db: Session, order_ids: list[uuid.UUID]) -> dict[tuple[uuid.UUID, uuid.UUID | None], Decimal]:
    """Non-cancelled Order Payments of these Orders, summed per charge (order_id, increase_id)."""
    if not order_ids:
        return {}
    stmt = (
        select(OrderPayment.order_id, OrderPayment.increase_id, func.sum(OrderPayment.amount))
        .where(OrderPayment.order_id.in_(order_ids), OrderPayment.cancelled_at.is_(None))
        .group_by(OrderPayment.order_id, OrderPayment.increase_id)
    )
    return {(o, i): Decimal(s) for o, i, s in db.execute(stmt)}


def queue(db: Session, actor: CurrentUser, *, limit: int = 200) -> list[QueueItem]:
    """What waits at the cash desk, oldest first, with what is already paid on each charge."""
    charges = list_payable(db, actor, limit=limit)
    paid = paid_by_charge(db, list({c.order.id for c in charges}))
    return [QueueItem(charge=c, paid=paid.get((c.order.id, c.increase_id), Decimal("0.00"))) for c in charges]


def get_order_payment(db: Session, payment_id: uuid.UUID, actor: CurrentUser) -> OrderPayment:
    """A Cashier only sees their own Order Payments' Receipts; another's is reported as not found."""
    payment = db.get(OrderPayment, payment_id)
    if payment is None or (not sees_all(actor) and payment.cashier_id != actor.id):
        raise CashdeskError("order_payment_not_found")
    return payment


def list_order_payments(
    db: Session, actor: CurrentUser, *, day: date | None = None, order_id: uuid.UUID | None = None
) -> list[OrderPayment]:
    """By day (a Cashier sees only their own), or every payment of one Order (anyone at the desk)."""
    stmt = select(OrderPayment)
    if order_id is not None:
        stmt = stmt.where(OrderPayment.order_id == order_id)
    else:
        start, end = day_bounds_utc(day or algiers_day(now_utc()))
        stmt = stmt.where(OrderPayment.at >= start, OrderPayment.at < end)
        if not sees_all(actor):
            stmt = stmt.where(OrderPayment.cashier_id == actor.id)
    return list(db.scalars(stmt.order_by(OrderPayment.at, OrderPayment.number)))
