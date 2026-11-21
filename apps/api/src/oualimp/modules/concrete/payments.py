"""What a Payment Confirmation charges, as concrete sees it. Services never commit.

A sale is paid twice at most in its life cycle: the Order itself while awaiting confirmation, then
each quantity increase while pending. `open_charge` locks the target and returns a `PendingCharge`:
the amount to charge and an `apply` action performing the transition once the charge is posted
(awaiting confirmation -> open, or the increase applied and the status refreshed). The caller
(cashdesk) never locks Orders or calls status setters itself.

Lock order: Order row, then the increase row. A caller that also locks a Customer Account must
open the charge first: never lock an Order after an account."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from oualimp.modules.concrete.changes import apply_increase, get_increase, lock_increase, pending_increase
from oualimp.modules.concrete.errors import ConcreteError
from oualimp.modules.concrete.models import IncreaseStatus, Order, OrderIncrease, OrderKind, OrderStatus
from oualimp.modules.concrete.orders import get_order, lock_order, mark_confirmed
from oualimp.modules.identity import CurrentUser


@dataclass(frozen=True)
class Charge:
    """`amount` (TTC) to charge the Customer of the sale `order`."""

    order: Order
    amount: Decimal


@dataclass(frozen=True)
class PendingCharge(Charge):
    """A `Charge` whose target is locked; call `apply()` once the charge is posted."""

    apply: Callable[[], None]


def _check_order_payable(order: Order) -> None:
    """Only a sale still awaiting confirmation (internal or confirmed -> 409)."""
    if order.kind is not OrderKind.SALE or order.status is not OrderStatus.AWAITING_CONFIRMATION:
        raise ConcreteError("order_not_awaiting_confirmation")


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
        _check_order_payable(order)
        return Charge(order=order, amount=order.total_ttc)
    inc = get_increase(db, increase_id, actor)  # 404 increase_not_found / 403 plant_forbidden
    order = get_order(db, inc.order_id, actor)
    _check_sale(order)
    _check_increase_pending(inc)
    return Charge(order=order, amount=_increase_amount(inc))


def open_charge(
    db: Session, actor: CurrentUser, *, order_id: uuid.UUID | None = None, increase_id: uuid.UUID | None = None
) -> PendingCharge:
    """Lock the Order (and the increase) and return the charge of its Payment Confirmation."""
    _one_target(order_id, increase_id)
    if order_id is not None:
        order = lock_order(db, order_id, actor)
        _check_order_payable(order)
        return PendingCharge(order=order, amount=order.total_ttc, apply=lambda: mark_confirmed(db, order, actor))
    inc = get_increase(db, increase_id, actor)
    order = lock_order(db, inc.order_id, actor)  # the Order first, then the increase
    _check_sale(order)
    inc = lock_increase(db, increase_id, actor)
    _check_increase_pending(inc)
    return PendingCharge(
        order=order, amount=_increase_amount(inc), apply=lambda: apply_increase(db, order, inc, actor)
    )


def current_charge(db: Session, order_id: uuid.UUID, actor: CurrentUser) -> Charge:
    """Lock the sale Order and return what is payable on it now: the Order itself while awaiting
    confirmation, else its pending increase. `not_sale` for an Internal Order,
    `order_not_awaiting_confirmation` when nothing is payable."""
    order = lock_order(db, order_id, actor)
    _check_sale(order)
    inc = pending_increase(db, order.id)
    if inc is not None:
        return Charge(order=order, amount=_increase_amount(inc))
    if order.status is OrderStatus.AWAITING_CONFIRMATION:
        return Charge(order=order, amount=order.total_ttc)
    raise ConcreteError("order_not_awaiting_confirmation")
