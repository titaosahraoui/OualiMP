"""What a Payment Confirmation charges, as concrete sees it. Services never commit.

A sale is paid twice at most in its life cycle: the Order itself while awaiting confirmation, then
each quantity increase while pending. An Internal Order is payable once, for 0 (no price): the cash desk
confirms it with an Internal Order Payment; its quantity increases stay with the Manager. `open_charge` locks the target and returns a `PendingCharge`:
the amount to charge and an `apply` action performing the transition once the charge is posted
(awaiting confirmation -> open, or the increase applied and the status refreshed). The caller
(cashdesk) never locks Orders or calls status setters itself.

Lock order: Order row, then the increase row. A caller that also locks a Customer Account must
open the charge first: never lock an Order after an account."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from oualimp.modules.concrete.changes import (
    apply_increase,
    get_increase,
    list_increases,
    lock_increase,
    pending_increase,
)
from oualimp.modules.concrete.errors import ConcreteError
from oualimp.modules.audit import record_event
from oualimp.modules.concrete.models import (
    IncreaseStatus,
    Order,
    OrderIncrease,
    OrderKind,
    OrderStatus,
    Withdrawal,
    WithdrawalStatus,
)
from oualimp.modules.concrete.orders import get_order, list_orders, lock_order, mark_confirmed
from oualimp.modules.identity import CurrentUser


@dataclass(frozen=True)
class Charge:
    """`amount` (TTC) to charge the Customer of the sale `order`: the Order itself, or its quantity
    increase `increase_id`. 0 for an Internal Order, which has no price and no Customer."""

    order: Order
    amount: Decimal
    increase_id: uuid.UUID | None


@dataclass(frozen=True)
class PendingCharge(Charge):
    """A `Charge` whose target is locked; call `apply()` once the charge is posted."""

    apply: Callable[[], None]


def _check_order_payable(order: Order) -> None:
    """Only an Order still awaiting payment (confirmed -> 409)."""
    if order.status is not OrderStatus.AWAITING_PAYMENT:
        raise ConcreteError("order_not_awaiting_payment")


def _order_amount(order: Order) -> Decimal:
    return order.total_ttc if order.total_ttc is not None else Decimal("0.00")  # an Internal Order has no price


def _check_sale(order: Order) -> None:
    if order.kind is not OrderKind.SALE:
        raise ConcreteError("not_sale")


def _check_increase_pending(inc: OrderIncrease) -> None:
    if inc.status != IncreaseStatus.PENDING:
        raise ConcreteError("increase_not_pending")


def _increase_amount(inc: OrderIncrease) -> Decimal:
    return inc.amount_ttc or Decimal("0.00")


def _one_target(order_id: uuid.UUID | None, increase_id: uuid.UUID | None) -> None:
    if (order_id is None) == (increase_id is None):
        raise TypeError("give exactly one of order_id, increase_id")


def peek_charge(
    db: Session, actor: CurrentUser, *, order_id: uuid.UUID | None = None, increase_id: uuid.UUID | None = None
) -> Charge:
    """What `open_charge` would return now, for previews. Read-only and lock-free."""
    _one_target(order_id, increase_id)
    if order_id is not None:
        order = get_order(db, order_id, actor)  # 404 order_not_found / 403 plant_forbidden
        _check_sale(order)  # previews are about the Customer Account: sales only
        _check_order_payable(order)
        return Charge(order=order, amount=order.total_ttc, increase_id=None)
    inc = get_increase(db, increase_id, actor)  # 404 increase_not_found / 403 plant_forbidden
    order = get_order(db, inc.order_id, actor)
    _check_sale(order)
    _check_increase_pending(inc)
    return Charge(order=order, amount=_increase_amount(inc), increase_id=inc.id)


def open_charge(
    db: Session, actor: CurrentUser, *, order_id: uuid.UUID | None = None, increase_id: uuid.UUID | None = None
) -> PendingCharge:
    """Lock the Order (and the increase) and return the charge of its Payment Confirmation."""
    _one_target(order_id, increase_id)
    if order_id is not None:
        order = lock_order(db, order_id, actor)
        _check_order_payable(order)
        return PendingCharge(
            order=order, amount=_order_amount(order), increase_id=None, apply=lambda: mark_confirmed(db, order, actor)
        )
    inc = get_increase(db, increase_id, actor)
    order = lock_order(db, inc.order_id, actor)  # the Order first, then the increase
    _check_sale(order)
    inc = lock_increase(db, increase_id, actor)
    _check_increase_pending(inc)
    return PendingCharge(
        order=order,
        amount=_increase_amount(inc),
        increase_id=inc.id,
        apply=lambda: apply_increase(db, order, inc, actor),
    )


def current_charge(db: Session, order_id: uuid.UUID, actor: CurrentUser) -> Charge:
    """Lock the sale Order and return what is payable on it now: the Order itself while awaiting
    confirmation, else its pending increase. `not_sale` for an Internal Order,
    `order_not_awaiting_payment` when nothing is payable."""
    order = lock_order(db, order_id, actor)
    _check_sale(order)
    inc = pending_increase(db, order.id)
    if inc is not None:
        return Charge(order=order, amount=_increase_amount(inc), increase_id=inc.id)
    if order.status is OrderStatus.AWAITING_PAYMENT:
        return Charge(order=order, amount=order.total_ttc, increase_id=None)
    raise ConcreteError("order_not_awaiting_payment")


@dataclass(frozen=True)
class PayableCharge(Charge):
    """A `Charge` waiting at the cash desk since `since` (Order taken, or increase requested)."""

    since: datetime


def list_payable(db: Session, actor: CurrentUser, *, limit: int = 200) -> list[PayableCharge]:
    """The cash desk queue, oldest first: Orders awaiting payment (sales and Internal Orders) and pending
    quantity increases of sales, in the actor's Plants. Read-only and lock-free."""
    orders = list_orders(db, actor, status=OrderStatus.AWAITING_PAYMENT, oldest_first=True, limit=limit)
    incs = list_increases(db, actor, status=IncreaseStatus.PENDING, kind=OrderKind.SALE, limit=limit)
    items = [PayableCharge(order=o, amount=_order_amount(o), increase_id=None, since=o.created_at) for o in orders]
    items += [
        PayableCharge(order=i.order, amount=_increase_amount(i), increase_id=i.id, since=i.requested_at)
        for i in incs
        if i.order.kind is OrderKind.SALE
    ]
    items.sort(key=lambda c: c.since)
    return items[:limit]


def payable_charges_of(db: Session, customer_id: uuid.UUID) -> set[tuple[uuid.UUID, uuid.UUID | None]]:
    """Every charge of the Customer still payable, across all Plants, as (order_id, increase_id): sales
    awaiting payment (increase_id None) and pending quantity increases. Read-only and lock-free."""
    of_customer = (Order.customer_id == customer_id, Order.kind == OrderKind.SALE)
    orders = select(Order.id).where(*of_customer, Order.status == OrderStatus.AWAITING_PAYMENT)
    incs = (
        select(OrderIncrease.order_id, OrderIncrease.id)
        .join(Order, Order.id == OrderIncrease.order_id)
        .where(*of_customer, OrderIncrease.status == IncreaseStatus.PENDING)
    )
    return {(o, None) for o in db.scalars(orders)} | {(o, i) for o, i in db.execute(incs)}


@dataclass(frozen=True)
class PaidCharge:
    """The charge an Order Payment was for, locked, as seen when cancelling that payment.

    `awaiting`: still payable, nothing was charged yet. Otherwise the Order was confirmed and `reopen`
    puts it back to awaiting payment; the caller reverses the `amount` charged (0 for an Internal Order)."""

    order: Order
    amount: Decimal
    awaiting: bool
    reopen: Callable[[], None] | None


def lock_paid_charge(
    db: Session, actor: CurrentUser, *, order_id: uuid.UUID, increase_id: uuid.UUID | None
) -> PaidCharge:
    """Lock the Order (and the increase) an Order Payment was for. A confirmed Order can only be reopened
    while it is open with nothing withdrawn (`order_has_withdrawals`) and no quantity increase
    (`charge_not_reopenable`, as for a confirmed increase or a closed Order). Money already returned from
    the Order (a reduction) is the cash desk's to check: concrete keeps no trace of it."""
    order = lock_order(db, order_id, actor)
    if increase_id is not None:
        inc = lock_increase(db, increase_id, actor)
        if inc.status != IncreaseStatus.PENDING:
            raise ConcreteError("charge_not_reopenable")
        return PaidCharge(order=order, amount=_increase_amount(inc), awaiting=True, reopen=None)
    if order.status is OrderStatus.AWAITING_PAYMENT:
        return PaidCharge(order=order, amount=_order_amount(order), awaiting=True, reopen=None)
    if order.status is OrderStatus.CLOSED_EARLY:
        raise ConcreteError("charge_not_reopenable")
    withdrawals = db.scalar(
        select(func.count(Withdrawal.id)).where(
            Withdrawal.order_id == order.id, Withdrawal.status != WithdrawalStatus.CANCELLED
        )
    )
    if withdrawals:
        raise ConcreteError("order_has_withdrawals")
    increases = db.scalar(
        select(func.count(OrderIncrease.id)).where(
            OrderIncrease.order_id == order.id, OrderIncrease.status != IncreaseStatus.CANCELLED
        )
    )
    if increases or order.status is not OrderStatus.OPEN:
        raise ConcreteError("charge_not_reopenable")
    return PaidCharge(
        order=order, amount=_order_amount(order), awaiting=False, reopen=lambda: _reopen(db, order, actor)
    )


def _reopen(db: Session, order: Order, actor: CurrentUser) -> None:
    """open -> awaiting_payment, once a payment of the confirmed Order is cancelled. Audited."""
    order.status = OrderStatus.AWAITING_PAYMENT
    order.confirmed_by = None
    order.confirmed_by_name = None
    order.confirmed_at = None
    db.flush()
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="order.reopened",
        entity_type="order",
        entity_id=order.id,
        data={"number": order.number},
    )
