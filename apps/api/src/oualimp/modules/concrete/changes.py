import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from oualimp.clock import now_utc
from oualimp.modules import pricing
from oualimp.modules.accounts import EntryKind, post_entry
from oualimp.modules.audit import record_event
from oualimp.modules.concrete.errors import ConcreteError
from oualimp.modules.concrete.models import (
    IncreaseStatus,
    Order,
    OrderKind,
    OrderIncrease,
    OrderStatus,
    Withdrawal,
    WithdrawalStatus,
)
from oualimp.modules.concrete.orders import _run_close_hooks, lock_order, stored_prices
from oualimp.modules.concrete.withdrawals import refresh_status, withdrawn_m3
from oualimp.modules.identity import CurrentUser, Role, ensure_plant_access
from oualimp.money import MAX_AMOUNT, to_str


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


def get_increase(db: Session, increase_id: uuid.UUID, actor: CurrentUser) -> OrderIncrease:
    inc = db.get(OrderIncrease, increase_id)
    if inc is None:
        raise ConcreteError("increase_not_found")
    ensure_plant_access(actor, inc.order.plant_id)
    return inc


def lock_increase(db: Session, increase_id: uuid.UUID, actor: CurrentUser) -> OrderIncrease:
    stmt = (
        select(OrderIncrease)
        .where(OrderIncrease.id == increase_id)
        .with_for_update(of=OrderIncrease)
        .execution_options(populate_existing=True)
    )
    inc = db.scalar(stmt)
    if inc is None:
        raise ConcreteError("increase_not_found")
    ensure_plant_access(actor, inc.order.plant_id)
    return inc


def approve_increase(db: Session, increase_id: uuid.UUID, actor: CurrentUser) -> OrderIncrease:
    inc = get_increase(db, increase_id, actor)
    order = lock_order(db, inc.order_id, actor)
    if order.kind != OrderKind.INTERNAL:
        raise ConcreteError("not_internal")
    inc = lock_increase(db, increase_id, actor)
    if inc.status != IncreaseStatus.PENDING:
        raise ConcreteError("increase_not_pending")
    apply_increase(db, order, inc, actor)
    return inc


def list_increases(
    db: Session,
    actor: CurrentUser,
    *,
    status: str | None = None,
    kind: OrderKind | None = None,
    oldest_first: bool = True,
    limit: int = 50,
) -> list[OrderIncrease]:
    stmt = select(OrderIncrease).join(OrderIncrease.order)
    if actor.role is not Role.ADMIN:
        stmt = stmt.where(Order.plant_id.in_(actor.plant_ids))
    if actor.role == Role.CASHIER:
        stmt = stmt.where(Order.kind == OrderKind.SALE)
    elif kind is not None:
        stmt = stmt.where(Order.kind == kind)
    if status is not None:
        stmt = stmt.where(OrderIncrease.status == status)
    order_cols = (
        (OrderIncrease.requested_at.asc(), OrderIncrease.id.asc())
        if oldest_first
        else (OrderIncrease.requested_at.desc(), OrderIncrease.id.desc())
    )
    return list(db.scalars(stmt.order_by(*order_cols).limit(limit)))


def reduce_quantity(
    db: Session,
    order_id: uuid.UUID,
    *,
    new_quantity_m3: Decimal,
    reason: str,
    actor: CurrentUser,
) -> Order:
    order = lock_order(db, order_id, actor)
    if order.status not in (OrderStatus.OPEN, OrderStatus.IN_PROGRESS):
        raise ConcreteError("order_not_changeable")
    if pending_increase(db, order.id) is not None:
        raise ConcreteError("increase_pending")
    withdrawn = withdrawn_m3(db, order)
    if new_quantity_m3 < withdrawn:
        raise ConcreteError("quantity_below_withdrawn")
    if new_quantity_m3 >= order.quantity_m3:
        raise ConcreteError("quantity_not_reduced")

    previous_quantity = order.quantity_m3
    order.quantity_m3 = new_quantity_m3
    credit = Decimal("0.00")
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
        previous_total = order.total_ttc
        order.unit_price_ht = q.unit_price_ht
        order.pump_travel_ht = q.pump_travel_ht
        order.total_ht = q.total_ht
        order.vat_rate = q.vat_rate
        order.vat = q.vat
        order.total_ttc = q.total_ttc
        credit = previous_total - order.total_ttc
        if credit > 0 and order.customer_id is not None:
            post_entry(
                db,
                customer_id=order.customer_id,
                kind=EntryKind.ORDER_CREDIT,
                amount=credit,
                actor=actor,
                label=order.number,
                ref_type="order",
                ref_id=order.id,
            )

    refresh_status(db, order)
    db.flush()
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="order.quantity_reduced",
        entity_type="order",
        entity_id=order.id,
        data={
            "number": order.number,
            "from": to_str(previous_quantity),
            "to": to_str(new_quantity_m3),
            "credit": to_str(credit),
            "reason": reason,
        },
    )
    return order


def close_early(
    db: Session,
    order_id: uuid.UUID,
    *,
    reason: str,
    actor: CurrentUser,
) -> Order:
    order = lock_order(db, order_id, actor)
    if order.status not in (OrderStatus.OPEN, OrderStatus.IN_PROGRESS):
        raise ConcreteError("order_not_changeable")
    pending_withdrawals = db.scalar(
        select(func.count(Withdrawal.id)).where(
            Withdrawal.order_id == order.id,
            Withdrawal.status == WithdrawalStatus.CREATED,
        )
    )
    if pending_withdrawals:
        raise ConcreteError("withdrawals_pending")
    if pending_increase(db, order.id) is not None:
        raise ConcreteError("increase_pending")

    withdrawn = withdrawn_m3(db, order)
    credit = Decimal("0.00")
    if withdrawn == Decimal("0.00"):
        if order.kind == OrderKind.SALE:
            credit = order.total_ttc
    else:
        new_quantity_m3 = withdrawn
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
            previous_total = order.total_ttc
            order.unit_price_ht = q.unit_price_ht
            order.pump_travel_ht = q.pump_travel_ht
            order.total_ht = q.total_ht
            order.vat_rate = q.vat_rate
            order.vat = q.vat
            order.total_ttc = q.total_ttc
            credit = previous_total - order.total_ttc
        order.quantity_m3 = new_quantity_m3

    order.status = OrderStatus.CLOSED_EARLY
    order.closed_at = now_utc()
    if credit > 0 and order.customer_id is not None:
        post_entry(
            db,
            customer_id=order.customer_id,
            kind=EntryKind.ORDER_CREDIT,
            amount=credit,
            actor=actor,
            label=order.number,
            ref_type="order",
            ref_id=order.id,
        )

    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="order.closed_early",
        entity_type="order",
        entity_id=order.id,
        data={
            "number": order.number,
            "withdrawn_m3": to_str(withdrawn),
            "credit": to_str(credit),
            "reason": reason,
        },
    )
    _run_close_hooks(db, order, actor)
    db.flush()
    return order
