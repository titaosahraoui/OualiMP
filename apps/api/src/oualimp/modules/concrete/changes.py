import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from oualimp.clock import now_utc
from oualimp.modules import pricing
from oualimp.modules.concrete.errors import ConcreteError
from oualimp.modules.concrete.models import IncreaseStatus, Order, OrderKind, OrderIncrease, OrderStatus
from oualimp.modules.concrete.orders import lock_order, stored_prices
from oualimp.modules.concrete.withdrawals import refresh_status
from oualimp.modules.identity import CurrentUser, Role, ensure_plant_access
from oualimp.money import MAX_AMOUNT


def pending_increase(db: Session, order_id: uuid.UUID) -> OrderIncrease | None:
    return db.scalar(
        select(OrderIncrease).where(OrderIncrease.order_id == order_id, OrderIncrease.status == IncreaseStatus.PENDING)
    )


def request_increase(
    db: Session,
    order_id: uuid.UUID,
    *,
    quantity_m3: Decimal,
    actor: CurrentUser,
) -> OrderIncrease:
    order = lock_order(db, order_id, actor)
    if order.status not in (OrderStatus.OPEN, OrderStatus.IN_PROGRESS, OrderStatus.COMPLETED):
        raise ConcreteError("order_not_changeable")
    if pending_increase(db, order.id) is not None:
        raise ConcreteError("increase_pending")
    new_quantity_m3 = order.quantity_m3 + quantity_m3
    amount_ttc = None
    if order.kind == OrderKind.SALE:
        prices = stored_prices(order)
        q = pricing.quote(
            prices,
            km=order.km,
            collected=order.collected,
            with_pump=order.with_pump,
            quantity_m3=new_quantity_m3,
            discount_pct=order.discount_pct,
        )
        if q.total_ttc > MAX_AMOUNT:
            raise ConcreteError("total_too_large")
        amount_ttc = q.total_ttc - order.total_ttc
    inc = OrderIncrease(
        id=uuid.uuid4(),
        order_id=order.id,
        quantity_m3=quantity_m3,
        new_quantity_m3=new_quantity_m3,
        amount_ttc=amount_ttc,
        status=IncreaseStatus.PENDING,
        requested_by=actor.id,
        requested_by_name=actor.full_name,
        requested_at=now_utc(),
    )
    db.add(inc)
    db.flush()
    return inc


def cancel_increase(db: Session, increase_id: uuid.UUID, actor: CurrentUser) -> OrderIncrease:
    inc = db.get(OrderIncrease, increase_id)
    if inc is None:
        raise ConcreteError("increase_not_found")
    ensure_plant_access(actor, inc.order.plant_id)
    order = lock_order(db, inc.order_id, actor)
    inc = db.execute(
        select(OrderIncrease)
        .where(OrderIncrease.id == increase_id)
        .with_for_update(of=OrderIncrease)
        .execution_options(populate_existing=True)
    ).scalar_one()
    if inc.status != IncreaseStatus.PENDING:
        raise ConcreteError("increase_not_pending")
    inc.status = IncreaseStatus.CANCELLED
    inc.decided_by = actor.id
    inc.decided_by_name = actor.full_name
    inc.decided_at = now_utc()
    db.flush()
    return inc


def apply_increase(db: Session, order: Order, increase: OrderIncrease, actor: CurrentUser) -> None:
    order.quantity_m3 = increase.new_quantity_m3
    if order.kind == OrderKind.SALE:
        prices = stored_prices(order)
        q = pricing.quote(
            prices,
            km=order.km,
            collected=order.collected,
            with_pump=order.with_pump,
            quantity_m3=increase.new_quantity_m3,
            discount_pct=order.discount_pct,
        )
        order.unit_price_ht = q.unit_price_ht
        order.pump_travel_ht = q.pump_travel_ht
        order.total_ht = q.total_ht
        order.vat_rate = q.vat_rate
        order.vat = q.vat
        order.total_ttc = q.total_ttc
    increase.status = IncreaseStatus.CONFIRMED
    increase.decided_by = actor.id
    increase.decided_by_name = actor.full_name
    increase.decided_at = now_utc()
    refresh_status(db, order)
    db.flush()


def approve_increase(db: Session, increase_id: uuid.UUID, actor: CurrentUser) -> OrderIncrease:
    inc = db.get(OrderIncrease, increase_id)
    if inc is None:
        raise ConcreteError("increase_not_found")
    ensure_plant_access(actor, inc.order.plant_id)
    order = lock_order(db, inc.order_id, actor)
    if order.kind != OrderKind.INTERNAL:
        raise ConcreteError("not_internal")
    inc = db.execute(
        select(OrderIncrease)
        .where(OrderIncrease.id == increase_id)
        .with_for_update(of=OrderIncrease)
        .execution_options(populate_existing=True)
    ).scalar_one()
    if inc.status != IncreaseStatus.PENDING:
        raise ConcreteError("increase_not_pending")
    apply_increase(db, order, inc, actor)
    return inc


def list_increases(
    db: Session,
    actor: CurrentUser,
    *,
    status: str | None = None,
    oldest_first: bool = True,
    limit: int = 50,
) -> list[OrderIncrease]:
    stmt = select(OrderIncrease).join(OrderIncrease.order)
    if actor.role is not Role.ADMIN:
        stmt = stmt.where(Order.plant_id.in_(actor.plant_ids))
    if status is not None:
        stmt = stmt.where(OrderIncrease.status == status)
    order_cols = (
        (OrderIncrease.requested_at.asc(), OrderIncrease.id.asc())
        if oldest_first
        else (OrderIncrease.requested_at.desc(), OrderIncrease.id.desc())
    )
    return list(db.scalars(stmt.order_by(*order_cols).limit(limit)))
