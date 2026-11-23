"""Orders and Internal Orders. Services never commit; the caller owns the transaction.

Lock order (extends the cash desk's): cashier -> order row (`lock_order`) -> Customer account
(`lock_account`) -> number counter (`next_number`) -> audit. Never lock an Order after an account."""

import uuid
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, now_utc

# `pricing.quote` / `pricing.Quote` by attribute: imported by name they read as the `quote` submodule.
from oualimp.modules import pricing
from oualimp.modules.audit import record_event
from oualimp.modules.concrete.errors import ConcreteError
from oualimp.modules.concrete.models import Order, OrderKind, OrderStatus
from oualimp.modules.concrete.schemas import OrderIn
from oualimp.modules.customers import Customer, find_or_create_walk_in, get_customer
from oualimp.modules.fleet import pick_pump
from oualimp.modules.geo import get_commune
from oualimp.modules.identity import (
    CurrentUser,
    Plant,
    Role,
    ensure_plant_access,
    get_plant,
    get_role_ceiling,
)
from oualimp.modules.numbering import next_number
from oualimp.modules.pricing import (
    Prices,
    PricingError,
    current_prices,
    get_admixture,
    get_product,
)
from oualimp.money import MAX_AMOUNT, to_str


def _check_plant(db: Session, plant_id: uuid.UUID, actor: CurrentUser) -> Plant:
    plant = get_plant(db, plant_id)  # 404 plant_not_found
    ensure_plant_access(actor, plant.id)  # 403 plant_forbidden
    if not plant.active:
        raise ConcreteError("plant_inactive")
    return plant


def _km(data: OrderIn) -> int:
    """km is needed when the Order is delivered or uses the Pump; otherwise it is stored as 0."""
    if data.collected and not data.with_pump:
        return 0
    if data.km == 0:
        raise ConcreteError("km_required")
    return data.km


SITE_DETAIL_MAX = 120


def _destination(data: OrderIn) -> str:
    """The destination stored and printed: "detail, Commune, Daïra, Wilaya", or the free text of an Order
    taken without a commune (imports, older clients)."""
    if data.commune_code is None:
        if data.destination is None:
            raise ConcreteError("destination_required")
        return data.destination
    commune = get_commune(data.commune_code)  # raises GeoError("commune_unknown")
    if data.destination is not None and len(data.destination) > SITE_DETAIL_MAX:
        raise ConcreteError("destination_too_long")
    return ", ".join(p for p in (data.destination, commune.name, commune.daira, commune.wilaya_name) if p)


def _check_ceiling(db: Session, discount_pct: Decimal, actor: CurrentUser) -> Decimal | None:
    """The actor's discount ceiling (None = unlimited); 403 discount_above_ceiling beyond it."""
    ceiling = get_role_ceiling(db, actor.role).discount_max_pct
    if ceiling is not None and discount_pct > ceiling:
        raise ConcreteError("discount_above_ceiling")
    return ceiling


def _check_discount(db: Session, data: OrderIn, actor: CurrentUser) -> Decimal | None:
    return _check_ceiling(db, data.discount_pct, actor)


def _check_quote(q: pricing.Quote) -> None:
    if q.total_ttc <= 0:
        raise ConcreteError("total_not_positive")  # a zero order_charge can't exist in the ledger
    if max(q.unit_price_ht, q.pump_travel_ht, q.total_ttc) > MAX_AMOUNT:
        raise ConcreteError("total_too_large")


def _price(db: Session, data: OrderIn, plant: Plant, km: int, at: datetime) -> tuple[Prices, pricing.Quote]:
    prices = current_prices(db, plant.id, data.product_id, data.admixture_id, on=algiers_day(at))
    q = pricing.quote(
        prices,
        km=km,
        collected=data.collected,
        with_pump=data.with_pump,
        quantity_m3=data.quantity_m3,
        discount_pct=data.discount_pct,
    )
    _check_quote(q)
    return prices, q


def _check_catalogue(db: Session, data: OrderIn) -> None:
    """An Internal Order needs no price, but its Product and Admixture must exist and be active."""
    if not get_product(db, data.product_id).active:
        raise PricingError("product_inactive")
    if data.admixture_id is not None and not get_admixture(db, data.admixture_id).active:
        raise PricingError("admixture_inactive")


def quote_order(db: Session, data: OrderIn, actor: CurrentUser) -> pricing.Quote | None:
    """What the Order would cost if taken now; None for an Internal Order. The Customer is not needed."""
    plant = _check_plant(db, data.plant_id, actor)
    if data.kind is OrderKind.INTERNAL:
        return None
    km = _km(data)
    _check_discount(db, data, actor)
    return _price(db, data, plant, km, now_utc())[1]


def create_order(db: Session, data: OrderIn, actor: CurrentUser) -> Order:
    # Validate everything before taking a number, so a refusal never leaves a gap.
    at = now_utc()
    plant = _check_plant(db, data.plant_id, actor)
    customer: Customer | None = None
    if data.walk_in is not None and data.kind is not OrderKind.SALE:
        raise ConcreteError("walk_in_not_allowed")
    if data.kind is OrderKind.SALE:
        if data.walk_in is not None:
            if data.customer_id is not None:
                raise ConcreteError("walk_in_conflict")
        elif data.customer_id is None:
            raise ConcreteError("customer_required")
        else:
            customer = get_customer(db, data.customer_id)  # raises CustomerError("customer_not_found")
            if not customer.active:
                raise ConcreteError("customer_inactive")
    elif data.internal_recipient is None:
        raise ConcreteError("internal_recipient_required")
    destination = _destination(data)
    km = _km(data)
    if data.pump_vehicle_id is not None:
        if not data.with_pump:
            raise ConcreteError("pump_not_allowed")
        pick_pump(db, data.pump_vehicle_id)  # fleet rows are read without locks

    order = Order(
        plant_id=plant.id,
        kind=data.kind,
        destination=destination,
        commune_code=data.commune_code,
        km=km,
        product_id=data.product_id,
        admixture_id=data.admixture_id,
        with_pump=data.with_pump,
        pump_vehicle_id=data.pump_vehicle_id,
        collected=data.collected,
        quantity_m3=data.quantity_m3,
        discount_pct=Decimal(0),
        status=OrderStatus.AWAITING_CONFIRMATION,
        created_by=actor.id,
        created_by_name=actor.full_name,
        created_at=at,
    )
    ceiling: Decimal | None = None
    if data.kind is OrderKind.SALE:
        ceiling = _check_discount(db, data, actor)
        prices, q = _price(db, data, plant, km, at)
        if customer is None:  # last, once the Order is known to be acceptable; rolled back with it otherwise
            customer = find_or_create_walk_in(db, data.walk_in, actor)
        order.customer_id = customer.id
        order.discount_pct = data.discount_pct
        order.price_list_id = prices.price_list_id
        order.product_m3 = prices.product_m3
        order.admixture_m3 = prices.admixture_m3
        order.transport_km = prices.transport_km
        order.pump_m3 = prices.pump_m3
        order.pump_km = prices.pump_km
        order.unit_price_ht = q.unit_price_ht
        order.pump_travel_ht = q.pump_travel_ht
        order.total_ht = q.total_ht
        order.vat_rate = q.vat_rate
        order.vat = q.vat
        order.total_ttc = q.total_ttc
    else:
        _check_catalogue(db, data)  # no price and no discount on an Internal Order
        order.internal_recipient = data.internal_recipient

    order.number = next_number(db, "CMD", at=at, plant_code=plant.code)
    db.add(order)
    db.flush()
    if order.discount_pct > 0:
        record_event(
            db,
            actor_id=actor.id,
            actor_name=actor.username,
            action="order.discount_granted",
            entity_type="order",
            entity_id=order.id,
            data={
                "number": order.number,
                "discount_pct": to_str(order.discount_pct),
                "ceiling": None if ceiling is None else to_str(ceiling),
            },
        )
    return order


def get_order(db: Session, order_id: uuid.UUID, actor: CurrentUser) -> Order:
    order = db.get(Order, order_id)
    if order is None:
        raise ConcreteError("order_not_found")
    ensure_plant_access(actor, order.plant_id)
    return order


def lock_order(db: Session, order_id: uuid.UUID, actor: CurrentUser) -> Order:
    """`get_order` with a row lock held until the transaction ends (see the lock order above)."""
    stmt = select(Order).where(Order.id == order_id).with_for_update(of=Order).execution_options(populate_existing=True)
    order = db.scalar(stmt)
    if order is None:
        raise ConcreteError("order_not_found")
    ensure_plant_access(actor, order.plant_id)
    return order


def list_orders(
    db: Session,
    actor: CurrentUser,
    *,
    status: OrderStatus | None = None,
    plant_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    q: str | None = None,
    kind: OrderKind | None = None,
    oldest_first: bool = False,
    limit: int = 50,
) -> list[Order]:
    """Orders of the actor's Plants (every Plant for an Admin), newest first unless `oldest_first`."""
    stmt = select(Order)
    if actor.role is not Role.ADMIN:
        stmt = stmt.where(Order.plant_id.in_(actor.plant_ids))
    if plant_id is not None:
        ensure_plant_access(actor, plant_id)
        stmt = stmt.where(Order.plant_id == plant_id)
    if status is not None:
        stmt = stmt.where(Order.status == status)
    if kind is not None:
        stmt = stmt.where(Order.kind == kind)
    if customer_id is not None:
        stmt = stmt.where(Order.customer_id == customer_id)
    if q is not None and q.strip():
        stmt = stmt.where(Order.number.startswith(q.strip().upper(), autoescape=True))
    order = (
        (Order.created_at.asc(), Order.number.asc()) if oldest_first else (Order.created_at.desc(), Order.number.desc())
    )
    return list(db.scalars(stmt.order_by(*order).limit(limit)))


CloseHook = Callable[[Session, Order, CurrentUser], None]
_CLOSE_HOOKS: list[CloseHook] = []


def register_close_hook(fn: CloseHook) -> None:
    if fn not in _CLOSE_HOOKS:
        _CLOSE_HOOKS.append(fn)


def _run_close_hooks(db: Session, order: Order, actor: CurrentUser) -> None:
    for hook in _CLOSE_HOOKS:
        hook(db, order, actor)


def cancel_order(db: Session, order_id: uuid.UUID, *, reason: str, actor: CurrentUser) -> Order:
    """Only an Order still awaiting confirmation; nothing touches the ledger."""
    order = lock_order(db, order_id, actor)
    if order.status is not OrderStatus.AWAITING_CONFIRMATION:
        raise ConcreteError("order_not_cancellable")
    order.status = OrderStatus.CLOSED_EARLY
    order.cancelled_by = actor.id
    order.cancel_reason = reason
    order.closed_at = now_utc()
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="order.cancelled",
        entity_type="order",
        entity_id=order.id,
        data={"number": order.number, "reason": reason},
    )
    _run_close_hooks(db, order, actor)
    db.flush()
    return order


def mark_confirmed(db: Session, order: Order, actor: CurrentUser) -> None:
    """awaiting_confirmation -> open. The caller holds the order lock and has checked the status."""
    order.status = OrderStatus.OPEN
    order.confirmed_by = actor.id
    order.confirmed_by_name = actor.full_name
    order.confirmed_at = now_utc()
    db.flush()


def stored_prices(order: Order) -> Prices:
    """The unit prices copied onto the Order when it was taken."""
    return Prices(
        price_list_id=order.price_list_id,
        product_m3=order.product_m3,
        admixture_m3=order.admixture_m3,
        transport_km=order.transport_km,
        pump_m3=order.pump_m3,
        pump_km=order.pump_km,
    )


def requote(order: Order, quantity_m3: Decimal, *, discount_pct: Decimal | None = None) -> pricing.Quote:
    """A sale's price for `quantity_m3` from the prices stored on the Order (never the current Price List)."""
    return pricing.quote(
        stored_prices(order),
        km=order.km,
        collected=order.collected,
        with_pump=order.with_pump,
        quantity_m3=quantity_m3,
        discount_pct=order.discount_pct if discount_pct is None else discount_pct,
    )


def value_of(order: Order, quantity_m3: Decimal) -> Decimal:
    """What `quantity_m3` of this sale costs (0 for no quantity)."""
    if quantity_m3 <= 0:
        return Decimal("0.00")
    return requote(order, quantity_m3).total_ttc


def apply_quote(order: Order, q: pricing.Quote) -> Decimal:
    """Copy a quote's figures onto the Order; returns the previous total_ttc."""
    previous = order.total_ttc
    order.unit_price_ht = q.unit_price_ht
    order.pump_travel_ht = q.pump_travel_ht
    order.total_ht = q.total_ht
    order.vat_rate = q.vat_rate
    order.vat = q.vat
    order.total_ttc = q.total_ttc
    return previous


def change_discount(db: Session, order_id: uuid.UUID, *, discount_pct: Decimal, actor: CurrentUser) -> Order:
    """Manager action on a sale awaiting confirmation. Totals are recomputed from the prices
    stored on the Order, never from the current Price List."""
    order = lock_order(db, order_id, actor)
    if order.kind is not OrderKind.SALE:
        raise ConcreteError("not_sale")
    if order.status is not OrderStatus.AWAITING_CONFIRMATION:
        raise ConcreteError("order_not_awaiting_confirmation")
    ceiling = _check_ceiling(db, discount_pct, actor)
    if discount_pct == order.discount_pct:
        return order
    q = requote(order, order.quantity_m3, discount_pct=discount_pct)
    _check_quote(q)
    previous = order.discount_pct
    order.discount_pct = discount_pct
    apply_quote(order, q)
    db.flush()
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="order.discount_changed",
        entity_type="order",
        entity_id=order.id,
        data={
            "number": order.number,
            "from": to_str(previous),
            "to": to_str(discount_pct),
            "ceiling": None if ceiling is None else to_str(ceiling),
            "total_ttc": to_str(order.total_ttc),
        },
    )
    return order


def set_order_pump(db: Session, order_id: uuid.UUID, pump_vehicle_id: uuid.UUID | None, actor: CurrentUser) -> Order:
    """Record (or clear, with None) the Pump sent on a live Order that uses one. Never touches a price."""
    order = lock_order(db, order_id, actor)
    if not order.with_pump or order.status not in (
        OrderStatus.AWAITING_CONFIRMATION,
        OrderStatus.OPEN,
        OrderStatus.IN_PROGRESS,
    ):
        raise ConcreteError("pump_not_allowed")
    if pump_vehicle_id is not None:
        pick_pump(db, pump_vehicle_id)
    order.pump_vehicle_id = pump_vehicle_id
    db.flush()
    db.refresh(order)  # reload the joined Pump
    return order


def approve_internal(db: Session, order_id: uuid.UUID, actor: CurrentUser) -> Order:
    order = lock_order(db, order_id, actor)
    if order.kind is not OrderKind.INTERNAL:
        raise ConcreteError("not_internal")
    if order.status is not OrderStatus.AWAITING_CONFIRMATION:
        raise ConcreteError("order_not_awaiting_confirmation")
    mark_confirmed(db, order, actor)
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="order.internal_approved",
        entity_type="order",
        entity_id=order.id,
        data={
            "number": order.number,
            "internal_recipient": order.internal_recipient,
            "quantity_m3": to_str(order.quantity_m3),
        },
    )
    return order
