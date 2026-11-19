import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.concrete import adjustments as adjustment_service
from oualimp.modules.concrete import changes as changes_service
from oualimp.modules.concrete import orders as service
from oualimp.modules.concrete import withdrawals as withdrawal_service
from oualimp.modules.concrete.errors import ConcreteError
from oualimp.modules.concrete.models import (
    Adjustment,
    IncreaseStatus,
    Order,
    OrderIncrease,
    OrderKind,
    OrderStatus,
    Withdrawal,
    WithdrawalStatus,
)
from oualimp.modules.concrete.schemas import (
    AdjustmentIn,
    AdjustmentOut,
    CancelIn,
    CloseEarlyIn,
    DeliveryNoteAdmixtureOut,
    DeliveryNoteCustomerOut,
    DeliveryNoteOut,
    DeliveryNotePlantOut,
    DeliveryNoteProductOut,
    DiscountIn,
    IncreaseIn,
    OrderAdmixtureOut,
    OrderIn,
    OrderIncreaseOut,
    OrderOut,
    OrderPlantOut,
    OrderPricesOut,
    OrderProductOut,
    PendingIncreaseOut,
    QuoteOut,
    ReduceIn,
    PaperWithdrawalIn,
    WithdrawalIn,
    WithdrawalOut,
)
from oualimp.modules.customers import CustomerError
from oualimp.modules.identity import CurrentUser, Role, require_roles
from oualimp.modules.pricing import PricingError, pricing_http_error

orders_router = APIRouter(prefix="/orders", tags=["concrete"])
withdrawals_router = APIRouter(prefix="/withdrawals", tags=["concrete"])
order_increases_router = APIRouter(prefix="/order-increases", tags=["concrete"])
router = APIRouter(tags=["concrete"])
router.include_router(orders_router)
router.include_router(withdrawals_router)
router.include_router(order_increases_router)

STATUS = {
    "order_not_found": 404,
    "customer_not_found": 404,
    "discount_above_ceiling": 403,
    "order_not_cancellable": 409,
    "order_not_awaiting_confirmation": 409,
    "order_not_withdrawable": 409,
    "quantity_exceeds_remaining": 409,
    "withdrawal_not_found": 404,
    "already_exited": 409,
    "already_cancelled": 409,
    "withdrawal_cancelled": 409,
    "withdrawal_not_exited": 409,
    "withdrawals_pending": 409,
    "quantity_returned_too_large": 422,
    "quantity_below_withdrawn": 422,
    "quantity_not_reduced": 422,
    "adjustment_empty": 422,
    "credit_too_large": 422,
    "order_not_changeable": 409,
    "increase_pending": 409,
    "increase_not_found": 404,
    "increase_not_pending": 409,
    "not_internal": 422,
    "not_sale": 422,
    "total_too_large": 422,
    "paper_number_invalid": 422,
    "paper_number_taken": 409,
    "exited_at_in_future": 422,
    "exited_at_too_old": 422,
    "exited_at_before_order": 422,
    "quantity_too_large": 422,
    "reprice_increased_total": 409,
}

DESK = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.CASHIER, Role.MANAGER))
MANAGERS = Depends(require_roles(Role.MANAGER))
TAKERS = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.MANAGER))
NOTE_VIEWERS = Depends(
    require_roles(Role.COMMERCIAL_AGENT, Role.CASHIER, Role.MANAGER, Role.GATE_GUARD)
)
CASHIER_OR_MANAGER = Depends(require_roles(Role.CASHIER, Role.MANAGER))


def http_error(e: ConcreteError | CustomerError | PricingError) -> HTTPException:
    if isinstance(e, PricingError):
        return pricing_http_error(e)
    return HTTPException(STATUS.get(e.code, 422), e.code)


def order_out(
    db: Session,
    o: Order,
    withdrawn: Decimal | None = None,
    pending_inc: PendingIncreaseOut | None = None,
) -> OrderOut:
    if withdrawn is None:
        withdrawn = withdrawal_service.withdrawn_m3(db, o)
    remaining = max(Decimal("0.00"), o.quantity_m3 - withdrawn)
    if pending_inc is None:
        inc = changes_service.pending_increase(db, o.id)
        if inc is not None:
            pending_inc = PendingIncreaseOut(
                id=inc.id,
                quantity_m3=inc.quantity_m3,
                new_quantity_m3=inc.new_quantity_m3,
                amount_ttc=inc.amount_ttc,
                requested_by_name=inc.requested_by_name,
                requested_at=inc.requested_at,
            )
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
        withdrawn_m3=withdrawn,
        remaining_m3=remaining,
        prices=prices,
        unit_price_ht=o.unit_price_ht,
        pump_travel_ht=o.pump_travel_ht,
        discount_pct=o.discount_pct,
        total_ht=o.total_ht,
        vat_rate=o.vat_rate,
        vat=o.vat,
        total_ttc=o.total_ttc,
        status=o.status,
        pending_increase=pending_inc,
        created_by_name=o.created_by_name,
        created_at=o.created_at,
        confirmed_by_name=o.confirmed_by_name,
        confirmed_at=o.confirmed_at,
        cancel_reason=o.cancel_reason,
    )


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


def withdrawal_out(w: Withdrawal) -> WithdrawalOut:
    return WithdrawalOut(
        id=w.id,
        number=w.number,
        order_id=w.order_id,
        order_number=w.order.number,
        quantity_m3=w.quantity_m3,
        truck=w.truck,
        driver=w.driver,
        status=w.status,
        created_by_name=w.created_by_name,
        created_at=w.created_at,
        exited_at=w.exited_at,
        exited_by_name=w.exited_by_name,
        cancelled_at=w.cancelled_at,
        cancel_reason=w.cancel_reason,
        paper=w.paper,
    )


def delivery_note_out(w: Withdrawal, company_name: str) -> DeliveryNoteOut:
    o = w.order
    customer = None
    if o.customer is not None:
        customer = DeliveryNoteCustomerOut(
            display_name=o.customer.display_name,
            phone=o.customer.phone,
        )
    admixture = None
    if o.admixture is not None:
        admixture = DeliveryNoteAdmixtureOut(
            name=o.admixture.name,
            dosage=o.admixture.dosage,
        )
    return DeliveryNoteOut(
        company_name=company_name,
        number=w.number,
        status=w.status,
        created_at=w.created_at,
        exited_at=w.exited_at,
        plant=DeliveryNotePlantOut(code=o.plant.code, name=o.plant.name),
        order_number=o.number,
        customer=customer,
        internal_recipient=o.internal_recipient,
        destination=o.destination,
        product=DeliveryNoteProductOut(code=o.product.code, name=o.product.name),
        admixture=admixture,
        quantity_m3=w.quantity_m3,
        truck=w.truck,
        driver=w.driver,
        collected=o.collected,
        with_pump=o.with_pump,
        created_by_name=w.created_by_name,
    )


def adjustment_out(a: Adjustment) -> AdjustmentOut:
    return AdjustmentOut(
        id=a.id,
        order_id=a.order_id,
        withdrawal_id=a.withdrawal_id,
        quantity_returned_m3=a.quantity_returned_m3,
        credit_amount=a.credit_amount,
        reason=a.reason,
        manager_id=a.manager_id,
        manager_name=a.manager_name,
        created_at=a.created_at,
    )


@orders_router.post("/quote", responses={403: {}, 404: {}, 422: {}})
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


@orders_router.post("", status_code=201, responses={403: {}, 404: {}, 422: {}})
def create_order(body: OrderIn, db: Session = Depends(get_db), me: CurrentUser = TAKERS) -> OrderOut:
    try:
        order = service.create_order(db, body, me)
    except (ConcreteError, CustomerError, PricingError) as e:
        raise http_error(e) from None
    db.refresh(order)  # load the Plant, Customer, Product and Admixture for the response
    out = order_out(db, order)
    db.commit()
    return out


@orders_router.get("", responses={403: {}, 422: {}})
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
    rows = service.list_orders(
        db,
        me,
        status=status,
        plant_id=plant_id,
        customer_id=customer_id,
        q=q,
        kind=kind,
        oldest_first=order == "asc",
        limit=limit,
    )
    if not rows:
        return []
    withdrawn_map = withdrawal_service.withdrawn_m3_many(db, [o.id for o in rows])
    stmt_inc = select(OrderIncrease).where(
        OrderIncrease.order_id.in_([o.id for o in rows]),
        OrderIncrease.status == IncreaseStatus.PENDING,
    )
    inc_map = {
        inc.order_id: PendingIncreaseOut(
            id=inc.id,
            quantity_m3=inc.quantity_m3,
            new_quantity_m3=inc.new_quantity_m3,
            amount_ttc=inc.amount_ttc,
            requested_by_name=inc.requested_by_name,
            requested_at=inc.requested_at,
        )
        for inc in db.scalars(stmt_inc)
    }
    return [
        order_out(
            db,
            o,
            withdrawn=withdrawn_map.get(o.id, Decimal("0.00")),
            pending_inc=inc_map.get(o.id),
        )
        for o in rows
    ]


@orders_router.get("/{order_id}", responses={403: {}, 404: {}})
def get_order(order_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = DESK) -> OrderOut:
    try:
        order = service.get_order(db, order_id, me)
    except ConcreteError as e:
        raise http_error(e) from None
    return order_out(db, order)


@orders_router.post("/{order_id}/cancel", responses={403: {}, 404: {}, 409: {}, 422: {}})
def cancel_order(
    order_id: uuid.UUID, body: CancelIn, db: Session = Depends(get_db), me: CurrentUser = TAKERS
) -> OrderOut:
    try:
        order = service.cancel_order(db, order_id, reason=body.reason, actor=me)
    except ConcreteError as e:
        raise http_error(e) from None
    out = order_out(db, order)
    db.commit()
    return out


@orders_router.put("/{order_id}/discount", responses={403: {}, 404: {}, 409: {}, 422: {}})
def change_discount(
    order_id: uuid.UUID, body: DiscountIn, db: Session = Depends(get_db), me: CurrentUser = MANAGERS
) -> OrderOut:
    try:
        order = service.change_discount(db, order_id, discount_pct=body.discount_pct, actor=me)
    except ConcreteError as e:
        raise http_error(e) from None
    out = order_out(db, order)
    db.commit()
    return out


@orders_router.post("/{order_id}/approve", responses={403: {}, 404: {}, 409: {}, 422: {}})
def approve_internal(order_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = MANAGERS) -> OrderOut:
    try:
        order = service.approve_internal(db, order_id, me)
    except ConcreteError as e:
        raise http_error(e) from None
    out = order_out(db, order)
    db.commit()
    return out


@orders_router.post("/{order_id}/withdrawals", status_code=201, responses={403: {}, 404: {}, 409: {}, 422: {}})
def create_withdrawal(
    order_id: uuid.UUID,
    body: WithdrawalIn,
    db: Session = Depends(get_db),
    me: CurrentUser = TAKERS,
) -> WithdrawalOut:
    try:
        w = withdrawal_service.create_withdrawal(
            db,
            order_id,
            quantity_m3=body.quantity_m3,
            truck=body.truck,
            driver=body.driver,
            actor=me,
        )
    except ConcreteError as e:
        raise http_error(e) from None
    db.commit()
    return withdrawal_out(w)


@orders_router.post("/{order_id}/paper-withdrawals", status_code=201, responses={403: {}, 404: {}, 409: {}, 422: {}})
def create_paper_withdrawal(
    order_id: uuid.UUID,
    body: PaperWithdrawalIn,
    db: Session = Depends(get_db),
    me: CurrentUser = TAKERS,
) -> WithdrawalOut:
    try:
        w = withdrawal_service.create_paper_withdrawal(
            db,
            order_id,
            paper_number=body.paper_number,
            quantity_m3=body.quantity_m3,
            truck=body.truck,
            driver=body.driver,
            exited_at=body.exited_at,
            actor=me,
        )
    except ConcreteError as e:
        raise http_error(e) from None
    db.commit()
    return withdrawal_out(w)


@orders_router.get("/{order_id}/withdrawals", responses={403: {}, 404: {}, 422: {}})
def list_withdrawals(
    order_id: uuid.UUID,
    db: Session = Depends(get_db),
    me: CurrentUser = NOTE_VIEWERS,
) -> list[WithdrawalOut]:
    try:
        items = withdrawal_service.list_withdrawals(db, order_id, me)
    except ConcreteError as e:
        raise http_error(e) from None
    return [withdrawal_out(w) for w in items]


@withdrawals_router.post("/{id}/cancel", responses={403: {}, 404: {}, 409: {}, 422: {}})
def cancel_withdrawal(
    id: uuid.UUID,
    body: CancelIn,
    db: Session = Depends(get_db),
    me: CurrentUser = TAKERS,
) -> WithdrawalOut:
    try:
        w = withdrawal_service.cancel_withdrawal(db, id, reason=body.reason, actor=me)
    except ConcreteError as e:
        raise http_error(e) from None
    db.commit()
    return withdrawal_out(w)


@withdrawals_router.get("/{id}/note", responses={403: {}, 404: {}, 422: {}})
def get_delivery_note(
    id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    me: CurrentUser = NOTE_VIEWERS,
) -> DeliveryNoteOut:
    try:
        w = withdrawal_service.get_withdrawal(db, id, me)
    except ConcreteError as e:
        raise http_error(e) from None
    return delivery_note_out(w, request.app.state.settings.company_name)


@withdrawals_router.post("/{id}/adjustments", status_code=201, responses={403: {}, 404: {}, 409: {}, 422: {}})
def create_adjustment(
    id: uuid.UUID,
    body: AdjustmentIn,
    db: Session = Depends(get_db),
    me: CurrentUser = MANAGERS,
) -> AdjustmentOut:
    try:
        adj = adjustment_service.create_adjustment(
            db,
            id,
            quantity_returned_m3=body.quantity_returned_m3,
            credit_amount=body.credit_amount,
            reason=body.reason,
            actor=me,
        )
    except ConcreteError as e:
        raise http_error(e) from None
    db.commit()
    return adjustment_out(adj)


@orders_router.post("/{order_id}/reduce", responses={403: {}, 404: {}, 409: {}, 422: {}})
def reduce_quantity(
    order_id: uuid.UUID,
    body: ReduceIn,
    db: Session = Depends(get_db),
    me: CurrentUser = MANAGERS,
) -> OrderOut:
    try:
        order = changes_service.reduce_quantity(db, order_id, new_quantity_m3=body.new_quantity_m3, reason=body.reason, actor=me)
    except ConcreteError as e:
        raise http_error(e) from None
    db.commit()
    return order_out(db, order)


@orders_router.post("/{order_id}/close", responses={403: {}, 404: {}, 409: {}, 422: {}})
def close_early(
    order_id: uuid.UUID,
    body: CloseEarlyIn,
    db: Session = Depends(get_db),
    me: CurrentUser = MANAGERS,
) -> OrderOut:
    try:
        order = changes_service.close_early(db, order_id, reason=body.reason, actor=me)
    except ConcreteError as e:
        raise http_error(e) from None
    db.commit()
    return order_out(db, order)


@orders_router.get("/{order_id}/adjustments", responses={403: {}, 404: {}, 422: {}})
def list_adjustments(
    order_id: uuid.UUID,
    db: Session = Depends(get_db),
    me: CurrentUser = DESK,
) -> list[AdjustmentOut]:
    try:
        items = adjustment_service.list_adjustments(db, order_id, me)
    except ConcreteError as e:
        raise http_error(e) from None
    return [adjustment_out(a) for a in items]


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


@order_increases_router.post("/{id}/cancel", responses={403: {}, 404: {}, 409: {}, 422: {}})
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


@order_increases_router.post("/{id}/approve", responses={403: {}, 404: {}, 409: {}, 422: {}})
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


@order_increases_router.get("", responses={403: {}, 422: {}})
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


