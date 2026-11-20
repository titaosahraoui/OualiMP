"""Quantity increases of an Order: request, cancel, approve (Internal Orders), list."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.concrete import changes as changes_service
from oualimp.modules.concrete.api_common import CASHIER_OR_MANAGER, MANAGERS, TAKERS, http_error
from oualimp.modules.concrete.errors import ConcreteError
from oualimp.modules.concrete.models import IncreaseStatus, OrderIncrease, OrderKind
from oualimp.modules.concrete.schemas import IncreaseIn, OrderIncreaseOut
from oualimp.modules.identity import CurrentUser

orders_router = APIRouter(prefix="/orders", tags=["concrete"])
router = APIRouter(prefix="/order-increases", tags=["concrete"])


def increase_out(inc: OrderIncrease) -> OrderIncreaseOut:
    o = inc.order
    customer_name = o.customer.display_name if o.customer is not None else None
    return OrderIncreaseOut(
        id=inc.id,
        order_id=inc.order_id,
        order_number=o.number,
        plant_code=o.plant.code,
        customer_name=customer_name,
        internal_recipient=o.internal_recipient,
        quantity_m3=inc.quantity_m3,
        new_quantity_m3=inc.new_quantity_m3,
        amount_ttc=inc.amount_ttc,
        status=inc.status,
        requested_by_name=inc.requested_by_name,
        requested_at=inc.requested_at,
    )


@orders_router.post("/{order_id}/increases", status_code=201, responses={403: {}, 404: {}, 409: {}, 422: {}})
def request_increase(
    order_id: uuid.UUID,
    body: IncreaseIn,
    db: Session = Depends(get_db),
    me: CurrentUser = TAKERS,
) -> OrderIncreaseOut:
    try:
        inc = changes_service.request_increase(db, order_id, quantity_m3=body.quantity_m3, actor=me)
    except ConcreteError as e:
        raise http_error(e) from None
    db.commit()
    return increase_out(inc)


@router.post("/{id}/cancel", responses={403: {}, 404: {}, 409: {}, 422: {}})
def cancel_increase(
    id: uuid.UUID,
    db: Session = Depends(get_db),
    me: CurrentUser = TAKERS,
) -> OrderIncreaseOut:
    try:
        inc = changes_service.cancel_increase(db, id, actor=me)
    except ConcreteError as e:
        raise http_error(e) from None
    db.commit()
    return increase_out(inc)


@router.post("/{id}/approve", responses={403: {}, 404: {}, 409: {}, 422: {}})
def approve_increase(
    id: uuid.UUID,
    db: Session = Depends(get_db),
    me: CurrentUser = MANAGERS,
) -> OrderIncreaseOut:
    try:
        inc = changes_service.approve_increase(db, id, actor=me)
    except ConcreteError as e:
        raise http_error(e) from None
    db.commit()
    return increase_out(inc)


@router.get("", responses={403: {}, 422: {}})
def list_increases(
    status: IncreaseStatus | None = Query(IncreaseStatus.PENDING),
    kind: OrderKind | None = None,
    order: Literal["asc", "desc"] = "asc",
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    me: CurrentUser = CASHIER_OR_MANAGER,
) -> list[OrderIncreaseOut]:
    items = changes_service.list_increases(
        db, me, status=status, kind=kind, oldest_first=(order == "asc"), limit=limit
    )
    return [increase_out(inc) for inc in items]
