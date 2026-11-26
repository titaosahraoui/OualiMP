"""Payment Confirmation. Services never commit; the caller owns the transaction.

Payment Confirmation posts one `order_charge` of the pending charge (an Order's total_ttc, or a
quantity increase's amount_ttc) to the Customer Account. It always passes once Order Payments cover the
charge (ADR 0004: the last payment confirms); with something left to pay it passes only with an
unused Admin Override of that Order (overrides.py) covering what is left to pay: Debt only ever comes
from an Override. Money already on the account is used through an Account Debit payment, never here.
concrete decides what is payable and locks it (`open_charge`, Order row first); the cash desk only
does its own part: Override, and the ledger entry.
Lock order: order row (`open_charge`) -> Customer account (`lock_account`) -> audit (see deposits.py)."""

import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from oualimp.clock import now_utc
from oualimp.modules.accounts import EntryKind, balance, lock_account, post_entry
from oualimp.modules.audit import record_event
from oualimp.modules.cashdesk.available import available_balance
from oualimp.modules.cashdesk.errors import CashdeskError
from oualimp.modules.cashdesk.models import OrderPayment, Override, OverrideRequest, OverrideRequestStatus
from oualimp.modules.concrete import (
    Charge,
    Order,
    OrderKind,
    PendingCharge,
    applied_increase_ids,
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
    balance_after: Decimal
    covered: bool  # confirmable without an Override: fully paid by Order Payments
    override: Override | None
    override_request: OverrideRequest | None


@dataclass(frozen=True)
class ConfirmationResult:
    order: Order
    balance_after: Decimal | None  # None for an Internal Order: no Customer Account
    override_used: bool
    amount_ttc: Decimal


def amount_paid(db: Session, order_id: uuid.UUID, increase_id: uuid.UUID | None) -> Decimal:
    """Sum of the non-cancelled Order Payments toward one charge: the increase `increase_id`, or the Order
    itself when None. An applied increase is part of its Order, so its payments count toward the Order
    (they matter once an Admin reopens it); a cancelled increase's payments are held, never counted."""
    if increase_id is None:
        applied = applied_increase_ids(db, [order_id])
        target = OrderPayment.increase_id.is_(None)
        if applied:
            target = or_(target, OrderPayment.increase_id.in_(applied))
    else:
        target = OrderPayment.increase_id == increase_id
    stmt = select(func.coalesce(func.sum(OrderPayment.amount), 0)).where(
        OrderPayment.order_id == order_id, target, OrderPayment.cancelled_at.is_(None)
    )
    return Decimal(db.scalar(stmt)).quantize(Decimal("0.01"))


def unused_override(db: Session, order_id: uuid.UUID, *, lock: bool = False) -> Override | None:
    stmt = select(Override).where(Override.order_id == order_id, Override.used_at.is_(None))
    if lock:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def pending_request(db: Session, order_id: uuid.UUID) -> OverrideRequest | None:
    stmt = select(OverrideRequest).where(
        OverrideRequest.order_id == order_id, OverrideRequest.status == OverrideRequestStatus.PENDING
    )
    return db.scalar(stmt)


def void_pending_request(db: Session, order_id: uuid.UUID, actor: CurrentUser) -> None:
    """Close the Order's pending Override request once nothing is left to decide (confirmed, closed)."""
    req = pending_request(db, order_id)
    if req is None:
        return
    req.decide(OverrideRequestStatus.VOIDED, by=actor.id, by_name=actor.full_name, at=now_utc())
    db.flush()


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
        balance_after=after,
        covered=paid >= charge.amount,
        override=unused_override(db, order.id),
        override_request=pending_request(db, order.id),
    )


def payment_preview(db: Session, order_id: uuid.UUID, actor: CurrentUser) -> PaymentPreview:
    """What confirming the Order would do now. Read-only and lock-free: the confirmation re-checks."""
    return _preview(db, peek_charge(db, actor, order_id=order_id))


def increase_preview(db: Session, increase_id: uuid.UUID, actor: CurrentUser) -> PaymentPreview:
    """What confirming the quantity increase would do now. Read-only and lock-free."""
    return _preview(db, peek_charge(db, actor, increase_id=increase_id))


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
    left = charge.amount - amount_paid(db, order.id, charge.increase_id)
    needed = left > 0  # Debt only via an Override: the balance never confirms on its own (ADR 0004)
    override = unused_override(db, order.id, lock=True)
    if needed and override is None:
        raise CashdeskError("override_required")
    if needed and override.remainder is not None and left > override.remainder:
        raise CashdeskError("override_too_small")  # e.g. a payment cancelled since the grant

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
    void_pending_request(db, order.id, actor)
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
            data={"number": order.number, "debt_after": to_str(override.debt_after)},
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
    """Close hook (Order cancelled or closed, increase cancelled): drop what was granted or asked for it."""
    void_pending_request(db, order.id, actor)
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
