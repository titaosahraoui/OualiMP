"""Payment Confirmation and Overrides. Services never commit; the caller owns the transaction.

Payment Confirmation posts one `order_charge` of the pending charge (an Order's total_ttc, or a
quantity increase's amount_ttc) to the Customer Account. It always passes once Order Payments cover the
charge (ADR 0004: the last payment confirms); with something left to pay it is allowed when
`balance - amount >= -credit_limit`, otherwise only with an unused Override of that Order.
concrete decides what is payable and locks it (`open_charge`, Order row first); the cash desk only
does its own part: Credit Limit, Override, and the ledger entry.
Lock order: order row (`open_charge`) -> Customer account (`lock_account`) -> audit (see deposits.py)."""

import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from oualimp.clock import now_utc
from oualimp.modules.accounts import EntryKind, balance, lock_account, post_entry
from oualimp.modules.audit import record_event
from oualimp.modules.cashdesk.available import available_balance
from oualimp.modules.cashdesk.errors import CashdeskError
from oualimp.modules.cashdesk.models import OrderPayment, Override
from oualimp.modules.concrete import (
    Charge,
    Order,
    OrderKind,
    PendingCharge,
    current_charge,
    open_charge,
    peek_charge,
)
from oualimp.modules.customers import get_customer
from oualimp.modules.identity import CurrentUser
from oualimp.money import to_str


@dataclass(frozen=True)
class PaymentPreview:
    order_id: uuid.UUID
    number: str
    customer_id: uuid.UUID
    customer_name: str
    total_ttc: Decimal
    paid: Decimal
    left_to_pay: Decimal
    balance: Decimal
    available_balance: Decimal  # what an Account Debit may take now
    credit_limit: Decimal
    balance_after: Decimal
    within_limit: bool
    override: Override | None


@dataclass(frozen=True)
class ConfirmationResult:
    order: Order
    balance_after: Decimal | None  # None for an Internal Order: no Customer Account
    override_used: bool
    amount_ttc: Decimal


def amount_paid(db: Session, order_id: uuid.UUID, increase_id: uuid.UUID | None) -> Decimal:
    """Sum of the non-cancelled Order Payments toward one charge (the Order itself when `increase_id` is None)."""
    target = OrderPayment.increase_id.is_(None) if increase_id is None else OrderPayment.increase_id == increase_id
    stmt = select(func.coalesce(func.sum(OrderPayment.amount), 0)).where(
        OrderPayment.order_id == order_id, target, OrderPayment.cancelled_at.is_(None)
    )
    return Decimal(db.scalar(stmt)).quantize(Decimal("0.01"))


def unused_override(db: Session, order_id: uuid.UUID, *, lock: bool = False) -> Override | None:
    stmt = select(Override).where(Override.order_id == order_id, Override.used_at.is_(None))
    if lock:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def _preview(db: Session, charge: Charge) -> PaymentPreview:
    order = charge.order
    customer = get_customer(db, order.customer_id)
    current = balance(db, customer.id)
    after = current - charge.amount
    paid = amount_paid(db, order.id, charge.increase_id)
    return PaymentPreview(
        order_id=order.id,
        number=order.number,
        customer_id=customer.id,
        customer_name=customer.display_name,
        total_ttc=charge.amount,
        paid=paid,
        left_to_pay=max(Decimal("0.00"), charge.amount - paid),
        balance=current,
        available_balance=available_balance(db, customer.id),
        credit_limit=customer.credit_limit,
        balance_after=after,
        within_limit=paid >= charge.amount or after >= -customer.credit_limit,
        override=unused_override(db, order.id),
    )


def payment_preview(db: Session, order_id: uuid.UUID, actor: CurrentUser) -> PaymentPreview:
    """What confirming the Order would do now. Read-only and lock-free: the confirmation re-checks."""
    return _preview(db, peek_charge(db, actor, order_id=order_id))


def increase_preview(db: Session, increase_id: uuid.UUID, actor: CurrentUser) -> PaymentPreview:
    """What confirming the quantity increase would do now. Read-only and lock-free."""
    return _preview(db, peek_charge(db, actor, increase_id=increase_id))


def grant_override(db: Session, order_id: uuid.UUID, *, reason: str, actor: CurrentUser) -> Override:
    """A Manager's (or Admin's) approval for one sale awaiting confirmation or with a pending increase."""
    charge = current_charge(db, order_id, actor)  # locks the Order: serialises with confirmations and grants
    order = charge.order
    if unused_override(db, order.id) is not None:
        raise CashdeskError("override_exists")
    customer = get_customer(db, order.customer_id)
    if customer.occasional:
        raise CashdeskError("occasional_override_forbidden")  # a Walk-in pays in full: no debt, no Override
    current = balance(db, customer.id)  # a snapshot for the record; the confirmation re-reads it under lock
    override = Override(
        order_id=order.id,
        customer_id=customer.id,
        approved_by=actor.id,
        approved_by_name=actor.full_name,
        reason=reason,
        balance_at_grant=current,
        created_at=now_utc(),
    )
    try:
        with db.begin_nested():
            db.add(override)
            db.flush()
    except IntegrityError:  # the partial unique index; unreachable while the order lock is held
        raise CashdeskError("override_exists") from None
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="override.granted",
        entity_type="override",
        entity_id=override.id,
        data={
            "number": order.number,
            "customer_id": str(customer.id),
            "total_ttc": to_str(charge.amount),
            "balance": to_str(current),
            "credit_limit": to_str(customer.credit_limit),
            "reason": reason,
        },
    )
    return override


def _confirm(db: Session, charge: PendingCharge, actor: CurrentUser) -> ConfirmationResult:
    """Post the charge to the Customer Account, then apply it. An unused Override of the Order is
    consumed by this confirmation whether or not it was needed."""
    order = charge.order
    if order.kind is OrderKind.INTERNAL:
        raise CashdeskError("method_not_allowed")  # an Internal Order is confirmed by an Internal payment only
    customer = get_customer(db, order.customer_id)
    if not customer.active:
        raise CashdeskError("customer_inactive")
    lock_account(db, customer.id)  # before balance(): concurrent confirmations for one Customer serialise here
    after = balance(db, customer.id) - charge.amount
    fully_paid = amount_paid(db, order.id, charge.increase_id) >= charge.amount
    needed = not fully_paid and after < -customer.credit_limit
    override = unused_override(db, order.id, lock=True)
    if needed and override is None:
        raise CashdeskError("credit_limit_exceeded")

    post_entry(
        db,
        customer_id=customer.id,
        kind=EntryKind.ORDER_CHARGE,
        amount=-charge.amount,
        actor=actor,
        label=order.number,
        ref_type="order",
        ref_id=order.id,
    )
    charge.apply()
    if override is not None:
        override.used_at = now_utc()
        override.debt_after = max(Decimal(0), -after)
        db.flush()
        record_event(
            db,
            actor_id=actor.id,
            actor_name=actor.username,
            action="override.used",
            entity_type="override",
            entity_id=override.id,
            data={"number": order.number, "debt_after": to_str(override.debt_after), "needed": needed},
        )
    return ConfirmationResult(
        order=order, balance_after=after, override_used=override is not None, amount_ttc=charge.amount
    )


def confirm_payment(db: Session, order_id: uuid.UUID, actor: CurrentUser) -> ConfirmationResult:
    """Charge the Order awaiting confirmation and open it."""
    return _confirm(db, open_charge(db, actor, order_id=order_id), actor)


def confirm_increase(db: Session, increase_id: uuid.UUID, actor: CurrentUser) -> ConfirmationResult:
    """Charge the pending quantity increase and apply it to its Order."""
    return _confirm(db, open_charge(db, actor, increase_id=increase_id), actor)


def void_unused_override(db: Session, order: Order, actor: CurrentUser) -> None:
    override = unused_override(db, order.id, lock=True)
    if override is None:
        return
    override.used_at = now_utc()
    override.debt_after = None
    db.flush()
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="override.voided",
        entity_type="override",
        entity_id=override.id,
        data={"number": order.number},
    )
