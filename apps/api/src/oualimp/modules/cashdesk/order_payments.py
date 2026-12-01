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
from oualimp.modules.accounts import AccountEntry, EntryKind, lock_account, post_entry
from oualimp.modules.audit import record_event
from oualimp.modules.cashdesk.available import available_balance
from oualimp.modules.cashdesk.closings import is_closed, lock_cashier
from oualimp.modules.cashdesk.confirmations import ConfirmationResult, _confirm, amount_paid
from oualimp.modules.cashdesk.deposits import sees_all
from oualimp.modules.cashdesk.errors import CashdeskError
from oualimp.modules.cashdesk.models import OrderPayment, OrderPaymentMethod, RefundDecision
from oualimp.modules.concrete import (
    ConcreteError,
    Order,
    OrderKind,
    PayableCharge,
    PendingCharge,
    applied_increase_ids,
    list_payable,
    get_order,
    lock_paid_charge,
    open_charge,
)
from oualimp.modules.customers import get_customer
from oualimp.modules.identity import CurrentUser, Role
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
    """Non-cancelled Order Payments of these Orders, summed per charge (order_id, increase_id), counted
    the way `amount_paid` counts them: an applied increase's payments go to its Order."""
    if not order_ids:
        return {}
    applied = applied_increase_ids(db, order_ids)
    stmt = (
        select(OrderPayment.order_id, OrderPayment.increase_id, func.sum(OrderPayment.amount))
        .where(OrderPayment.order_id.in_(order_ids), OrderPayment.cancelled_at.is_(None))
        .group_by(OrderPayment.order_id, OrderPayment.increase_id)
    )
    paid: dict[tuple[uuid.UUID, uuid.UUID | None], Decimal] = {}
    for o, i, s in db.execute(stmt):
        key = (o, None if i in applied else i)
        paid[key] = paid.get(key, Decimal("0.00")) + Decimal(s)
    return paid


def queue(db: Session, actor: CurrentUser, *, limit: int = 200) -> list[QueueItem]:
    """What waits at the cash desk, oldest first, with what is already paid on each charge."""
    charges = list_payable(db, actor, limit=limit)
    paid = paid_by_charge(db, list({c.order.id for c in charges}))
    return [QueueItem(charge=c, paid=paid.get((c.order.id, c.increase_id), Decimal("0.00"))) for c in charges]


def get_order_payment(db: Session, payment_id: uuid.UUID, actor: CurrentUser) -> OrderPayment:
    """A Cashier only sees their own Order Payments' Receipts; another's is reported as not found.
    Everyone but an Admin must also be assigned the Order's Plant (403 plant_forbidden)."""
    payment = db.get(OrderPayment, payment_id)
    if payment is None or (not sees_all(actor) and payment.cashier_id != actor.id):
        raise CashdeskError("order_payment_not_found")
    get_order(db, payment.order_id, actor)
    return payment


def list_order_payments(
    db: Session, actor: CurrentUser, *, day: date | None = None, order_id: uuid.UUID | None = None
) -> list[OrderPayment]:
    """By day (a Cashier sees only their own), or every payment of one Order (anyone at the desk assigned
    its Plant: 404 order_not_found / 403 plant_forbidden)."""
    stmt = select(OrderPayment)
    if order_id is not None:
        get_order(db, order_id, actor)
        stmt = stmt.where(OrderPayment.order_id == order_id)
    else:
        start, end = day_bounds_utc(day or algiers_day(now_utc()))
        stmt = stmt.where(OrderPayment.at >= start, OrderPayment.at < end)
        if not sees_all(actor):
            stmt = stmt.where(OrderPayment.cashier_id == actor.id)
    return list(db.scalars(stmt.order_by(OrderPayment.at, OrderPayment.number)))


def cancel_order_payment(db: Session, payment_id: uuid.UUID, *, reason: str, actor: CurrentUser) -> OrderPayment:
    """Cancel by reversal (ADR 0004): the payment stays, its Receipt shows it cancelled, its number is never
    reused, and the credit it posted gets a negative entry. A Cashier may cancel only their own payment
    of today, before their Cash Closing, while its charge is still unpaid. An Admin may also cancel a
    payment of a confirmed Order without Withdrawals: the Order goes back to awaiting payment and every
    charge posted on it (its own and its applied increases') is reversed by an entry. A payment of an
    applied increase reopens only that increase: its quantity comes off the Order and its charge is
    reversed. An Override used to confirm it stays used: confirming again with something left unpaid
    needs a new one. Refused once money has gone back from the Order (a Refund Decision, e.g. a
    reduction): a cash Refund may already have left the desk, so reopening would count it twice.

    Lock order: paying cashier -> order row (`lock_paid_charge`) -> payment row -> account -> audit. The
    paying Cashier's lock (also for an Admin) serialises with their Cash Closing."""
    cashier = actor.role is Role.CASHIER
    found = db.get(OrderPayment, payment_id)
    if found is None or (cashier and found.cashier_id != actor.id):
        raise CashdeskError("order_payment_not_found")  # another Cashier's payment is not revealed
    lock_cashier(db, found.cashier_id)
    if found.cancelled_at is not None:
        raise CashdeskError("already_cancelled")
    if cashier:
        today = algiers_day(now_utc())
        if algiers_day(found.at) != today or is_closed(db, actor.id, today):
            raise CashdeskError("cancel_not_allowed")
    try:
        charge = lock_paid_charge(db, actor, order_id=found.order_id, increase_id=found.increase_id)
    except ConcreteError as e:
        if cashier and e.code in (
            "order_has_withdrawals",
            "charge_not_reopenable",
            "increase_pending",
            "increase_not_last",
        ):
            raise CashdeskError("cancel_not_allowed") from None  # a Cashier never reopens an Order
        raise
    payment = db.scalar(
        select(OrderPayment)
        .where(OrderPayment.id == payment_id)
        .with_for_update(of=OrderPayment)
        .execution_options(populate_existing=True)
    )
    if payment.cancelled_at is not None:
        raise CashdeskError("already_cancelled")
    if cashier and not charge.awaiting:
        raise CashdeskError("cancel_not_allowed")
    order = charge.order
    if not charge.awaiting and db.scalar(select(RefundDecision.id).where(RefundDecision.order_id == order.id).limit(1)):
        raise CashdeskError("charge_not_reopenable")  # money went back since it was confirmed
    if payment.customer_id is not None:
        lock_account(db, payment.customer_id)

    payment.cancelled_at = now_utc()
    payment.cancelled_by = actor.id
    payment.cancel_reason = reason
    db.flush()
    # Account Debit and Internal payments posted no credit: nothing to reverse for the payment itself.
    if payment.customer_id is not None and payment.method in (OrderPaymentMethod.CASH, OrderPaymentMethod.CHEQUE):
        post_entry(
            db,
            customer_id=payment.customer_id,
            kind=EntryKind.REVERSAL,
            amount=-payment.amount,
            actor=actor,
            label=payment.number,
            ref_type="order_payment",
            ref_id=payment.id,
            note=reason,
        )
    if not charge.awaiting:
        # An increase: what it was charged. The Order: everything charged on it, read from the ledger.
        charged = charge.amount if charge.increase_id is not None else _charged_on_order(db, order)
        if order.customer_id is not None and charged > 0:
            post_entry(
                db,
                customer_id=order.customer_id,
                kind=EntryKind.REVERSAL,
                amount=charged,
                actor=actor,
                label=order.number,
                ref_type="order",
                ref_id=order.id,
                note=reason,
            )
        charge.reopen()
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="order_payment.cancelled",
        entity_type="order_payment",
        entity_id=payment.id,
        data={
            "number": payment.number,
            "order": payment.order_number,
            "method": payment.method.value,
            "amount": to_str(payment.amount),
            "reason": reason,
            "order_reopened": not charge.awaiting and charge.increase_id is None,
            "increase_reopened": not charge.awaiting and charge.increase_id is not None,
        },
    )
    return payment


def _charged_on_order(db: Session, order: Order) -> Decimal:
    """Net of the charges posted on a confirmed Order (its own and its increases'), less those reversed."""
    if order.customer_id is None:
        return Decimal("0.00")
    total = db.scalar(
        select(func.coalesce(func.sum(AccountEntry.amount), 0)).where(
            AccountEntry.customer_id == order.customer_id,
            AccountEntry.ref_type == "order",
            AccountEntry.ref_id == order.id,
            AccountEntry.kind.in_([EntryKind.ORDER_CHARGE, EntryKind.REVERSAL]),
        )
    )
    return -Decimal(total).quantize(Decimal("0.01"))
