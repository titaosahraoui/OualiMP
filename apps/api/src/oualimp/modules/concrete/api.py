import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.concrete import orders as service
from oualimp.modules.concrete.errors import ConcreteError
from oualimp.modules.concrete.models import Order, OrderKind, OrderStatus
from oualimp.modules.concrete.schemas import (
    CancelIn,
    DiscountIn,
    OrderAdmixtureOut,
    OrderIn,
    OrderOut,
    OrderPlantOut,
    OrderPricesOut,
    OrderProductOut,
    QuoteOut,
)
from oualimp.modules.customers import CustomerError
from oualimp.modules.identity import CurrentUser, Role, require_roles
from oualimp.modules.pricing import PricingError, pricing_http_error

router = APIRouter(prefix="/orders", tags=["concrete"])

STATUS = {
    "order_not_found": 404,
    "customer_not_found": 404,
    "discount_above_ceiling": 403,
    "order_not_cancellable": 409,
    "order_not_awaiting_confirmation": 409,
}

DESK = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.CASHIER, Role.MANAGER))
MANAGERS = Depends(require_roles(Role.MANAGER))
TAKERS = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.MANAGER))


def http_error(e: ConcreteError | CustomerError | PricingError) -> HTTPException:
    if isinstance(e, PricingError):
        return pricing_http_error(e)
    return HTTPException(STATUS.get(e.code, 422), e.code)


def order_out(o: Order) -> OrderOut:
    prices = None
    if o.product_m3 is not None:
        prices = OrderPricesOut(
            product_m3=o.product_m3,
            admixture_m3=o.admixture_m3,
            transport_km=o.transport_km,
            pump_m3=o.pump_m3,
            pump_km=o.pump_km,
        )
    a = o.admixture
    return OrderOut(
        id=o.id,
        number=o.number,
        plant=OrderPlantOut(id=o.plant.id, code=o.plant.code, name=o.plant.name),
        kind=o.kind,
        customer_id=o.customer_id,
        customer_name=None if o.customer is None else o.customer.display_name,
        internal_recipient=o.internal_recipient,
        destination=o.destination,
        km=o.km,
        product=OrderProductOut(id=o.product.id, code=o.product.code, name=o.product.name),
        admixture=None if a is None else OrderAdmixtureOut(id=a.id, name=a.name, dosage=a.dosage),
        with_pump=o.with_pump,
        collected=o.collected,
        quantity_m3=o.quantity_m3,
        prices=prices,
        unit_price_ht=o.unit_price_ht,
        pump_travel_ht=o.pump_travel_ht,
        discount_pct=o.discount_pct,
        total_ht=o.total_ht,
        vat_rate=o.vat_rate,
        vat=o.vat,
        total_ttc=o.total_ttc,
        status=o.status,
        created_by_name=o.created_by_name,
        created_at=o.created_at,
        confirmed_by_name=o.confirmed_by_name,
        confirmed_at=o.confirmed_at,
        cancel_reason=o.cancel_reason,
    )


@router.post("/quote", responses={403: {}, 404: {}, 422: {}})
def quote_order(body: OrderIn, db: Session = Depends(get_db), me: CurrentUser = DESK) -> QuoteOut:
    try:
        q = service.quote_order(db, body, me)
    except (ConcreteError, PricingError) as e:
        raise http_error(e) from None
    if q is None:
        return QuoteOut(unit_price_ht=None, pump_travel_ht=None, total_ht=None, vat_rate=None, vat=None, total_ttc=None)
    return QuoteOut(
        unit_price_ht=q.unit_price_ht,
        pump_travel_ht=q.pump_travel_ht,
        total_ht=q.total_ht,
        vat_rate=q.vat_rate,
        vat=q.vat,
        total_ttc=q.total_ttc,
    )


@router.post("", status_code=201, responses={403: {}, 404: {}, 422: {}})
def create_order(body: OrderIn, db: Session = Depends(get_db), me: CurrentUser = TAKERS) -> OrderOut:
    try:
        order = service.create_order(db, body, me)
    except (ConcreteError, CustomerError, PricingError) as e:
        raise http_error(e) from None
    db.refresh(order)  # load the Plant, Customer, Product and Admixture for the response
    out = order_out(order)
    db.commit()
    return out


@router.get("", responses={403: {}, 422: {}})
def list_orders(
    status: OrderStatus | None = None,
    plant_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    q: str | None = Query(None, max_length=24),
    kind: OrderKind | None = None,
    order: Literal["asc", "desc"] = "desc",
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    me: CurrentUser = DESK,
) -> list[OrderOut]:
    rows = service.list_orders(db, me, status=status, plant_id=plant_id, customer_id=customer_id, q=q,
        kind=kind, oldest_first=order == "asc", limit=limit,
    )
    return [order_out(o) for o in rows]


@router.get("/{order_id}", responses={403: {}, 404: {}})
def get_order(order_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = DESK) -> OrderOut:
    try:
        order = service.get_order(db, order_id, me)
    except ConcreteError as e:
        raise http_error(e) from None
    return order_out(order)


@router.post("/{order_id}/cancel", responses={403: {}, 404: {}, 409: {}, 422: {}})
def cancel_order(
    order_id: uuid.UUID, body: CancelIn, db: Session = Depends(get_db), me: CurrentUser = TAKERS
) -> OrderOut:
    try:
        order = service.cancel_order(db, order_id, reason=body.reason, actor=me)
    except ConcreteError as e:
        raise http_error(e) from None
    out = order_out(order)
    db.commit()
    return out


@router.put("/{order_id}/discount", responses={403: {}, 404: {}, 409: {}, 422: {}})
def change_discount(
    order_id: uuid.UUID, body: DiscountIn, db: Session = Depends(get_db), me: CurrentUser = MANAGERS
) -> OrderOut:
    try:
        order = service.change_discount(db, order_id, discount_pct=body.discount_pct, actor=me)
    except ConcreteError as e:
        raise http_error(e) from None
    out = order_out(order)
    db.commit()
    return out


@router.post("/{order_id}/approve", responses={403: {}, 404: {}, 409: {}, 422: {}})
def approve_internal(order_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = MANAGERS) -> OrderOut:
    try:
        order = service.approve_internal(db, order_id, me)
    except ConcreteError as e:
        raise http_error(e) from None
    out = order_out(order)
    db.commit()
    return out
