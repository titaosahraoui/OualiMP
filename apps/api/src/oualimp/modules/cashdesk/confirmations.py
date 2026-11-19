"""Payment Confirmation and Overrides. Services never commit; the caller owns the transaction.

Payment Confirmation posts one `order_charge` of -total_ttc to the Customer Account, allowed when
`balance - total_ttc >= -credit_limit`, otherwise only with an unused Override of that Order.
Lock order: order row (`lock_order`) -> Customer account (`lock_account`) -> audit (see deposits.py)."""

import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from oualimp.clock import now_utc
from oualimp.modules.accounts import EntryKind, balance, lock_account, post_entry
from oualimp.modules.audit import record_event
from oualimp.modules.cashdesk.errors import CashdeskError
from oualimp.modules.cashdesk.models import Override
from oualimp.modules.concrete import Order, OrderKind, OrderStatus, get_order, lock_order, mark_confirmed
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
    balance: Decimal
    credit_limit: Decimal
    balance_after: Decimal
    within_limit: bool
    override: Override | None


@dataclass(frozen=True)
class ConfirmationResult:
    order: Order
    balance_after: Decimal
    override_used: bool


def _check_payable(order: Order) -> None:
    """Only a sale still awaiting confirmation can be paid (internal or confirmed -> 409)."""
    if order.kind is not OrderKind.SALE or order.status is not OrderStatus.AWAITING_CONFIRMATION:
        raise CashdeskError("order_not_awaiting_confirmation")


def unused_override(db: Session, order_id: uuid.UUID, *, lock: bool = False) -> Override | None:
    stmt = select(Override).where(Override.order_id == order_id, Override.used_at.is_(None))
    if lock:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def payment_preview(db: Session, order_id: uuid.UUID, actor: CurrentUser) -> PaymentPreview:
    """What confirming would do now. Read-only and lock-free: the confirmation itself re-checks."""
    order = get_order(db, order_id, actor)  # 404 order_not_found / 403 plant_forbidden
    _check_payable(order)
    customer = get_customer(db, order.customer_id)
    current = balance(db, customer.id)
    after = current - order.total_ttc
    return PaymentPreview(
        order_id=order.id,
        number=order.number,
        customer_id=customer.id,
        customer_name=customer.display_name,
        total_ttc=order.total_ttc,
        balance=current,
        credit_limit=customer.credit_limit,
        balance_after=after,
        within_limit=after >= -customer.credit_limit,
        override=unused_override(db, order.id),
    )


def grant_override(db: Session, order_id: uuid.UUID, *, reason: str, actor: CurrentUser) -> Override:
    """A Manager's (or Admin's) approval for one sale awaiting confirmation; at most one unused per Order."""
    order = lock_order(db, order_id, actor)  # serialises with confirm_payment and other grants
    if order.kind is not OrderKind.SALE:
        raise CashdeskError("not_sale")
    if order.status is not OrderStatus.AWAITING_CONFIRMATION:
        raise CashdeskError("order_not_awaiting_confirmation")
    if unused_override(db, order.id) is not None:
        raise CashdeskError("override_exists")
    customer = get_customer(db, order.customer_id)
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
            "total_ttc": to_str(order.total_ttc),
            "balance": to_str(current),
            "credit_limit": to_str(customer.credit_limit),
            "reason": reason,
        },
    )
    return override


def confirm_payment(db: Session, order_id: uuid.UUID, actor: CurrentUser) -> ConfirmationResult:
    """Charge the Order to the Customer Account and open it. An unused Override of the Order is
    consumed by this confirmation whether or not it was needed."""
    order = lock_order(db, order_id, actor)  # first: never lock an Order after an account
    _check_payable(order)
    customer = get_customer(db, order.customer_id)
    if not customer.active:
        raise CashdeskError("customer_inactive")
    lock_account(db, customer.id)  # before balance(): concurrent confirmations for one Customer serialise here
    after = balance(db, customer.id) - order.total_ttc
    needed = after < -customer.credit_limit
    override = unused_override(db, order.id, lock=True)
    if needed and override is None:
        raise CashdeskError("credit_limit_exceeded")

    post_entry(
        db,
        customer_id=customer.id,
        kind=EntryKind.ORDER_CHARGE,
        amount=-order.total_ttc,
        actor=actor,
        label=order.number,
        ref_type="order",
        ref_id=order.id,
    )
    mark_confirmed(db, order, actor)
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
    return ConfirmationResult(order=order, balance_after=after, override_used=override is not None)
