import re
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from oualimp.clock import now_utc
from oualimp.modules.audit import record_event
from oualimp.modules.concrete.errors import ConcreteError
from oualimp.modules.concrete.models import Adjustment, Order, OrderStatus, Withdrawal, WithdrawalStatus
from oualimp.modules.concrete.orders import get_order, lock_order
from oualimp.modules.identity import CurrentUser, Role, ensure_plant_access
from oualimp.modules.numbering import next_number
from oualimp.money import to_str


def withdrawn_m3_many(db: Session, order_ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    """Withdrawn quantity per Order = Σ non-cancelled Withdrawals − Σ returned Adjustments (never below 0)."""
    if not order_ids:
        return {}
    taken = dict(
        db.execute(
            select(Withdrawal.order_id, func.sum(Withdrawal.quantity_m3))
            .where(Withdrawal.order_id.in_(order_ids), Withdrawal.status != WithdrawalStatus.CANCELLED)
            .group_by(Withdrawal.order_id)
        ).all()
    )
    returned = dict(
        db.execute(
            select(Adjustment.order_id, func.sum(Adjustment.quantity_returned_m3))
            .where(Adjustment.order_id.in_(order_ids))
            .group_by(Adjustment.order_id)
        ).all()
    )
    zero = Decimal("0.00")
    return {i: max(zero, (taken.get(i) or zero) - (returned.get(i) or zero)) for i in order_ids}


def withdrawn_m3(db: Session, order: Order) -> Decimal:
    """Withdrawn quantity of an Order = Σ non-cancelled Withdrawals − Σ returned Adjustments."""
    return withdrawn_m3_many(db, [order.id])[order.id]


def refresh_status(db: Session, order: Order) -> None:
    """Order status after any Withdrawal/Adjustment/quantity change (never touches awaiting_confirmation or closed_early)."""
    if order.status in (OrderStatus.AWAITING_CONFIRMATION, OrderStatus.CLOSED_EARLY):
        return
    w = withdrawn_m3(db, order)
    if w >= order.quantity_m3:
        order.status = OrderStatus.COMPLETED
    elif w > 0:
        order.status = OrderStatus.IN_PROGRESS
    else:
        order.status = OrderStatus.OPEN
    db.flush()


def create_withdrawal(
    db: Session,
    order_id: uuid.UUID,
    *,
    quantity_m3: Decimal,
    truck: str,
    driver: str,
    actor: CurrentUser,
) -> Withdrawal:
    order = lock_order(db, order_id, actor)
    if order.status not in (OrderStatus.OPEN, OrderStatus.IN_PROGRESS):
        raise ConcreteError("order_not_withdrawable")
    current_withdrawn = withdrawn_m3(db, order)
    remaining = order.quantity_m3 - current_withdrawn
    if quantity_m3 > remaining:
        raise ConcreteError("quantity_exceeds_remaining")
    number = next_number(db, "BL", at=now_utc(), plant_code=order.plant.code)
    w = Withdrawal(
        id=uuid.uuid4(),
        number=number,
        order_id=order.id,
        plant_id=order.plant_id,
        quantity_m3=quantity_m3,
        truck=truck.strip().upper(),
        driver=driver.strip(),
        status=WithdrawalStatus.CREATED,
        created_by=actor.id,
        created_by_name=actor.full_name,
        created_at=now_utc(),
    )
    db.add(w)
    db.flush()
    refresh_status(db, order)
    return w


PAPER_MAX_AGE = timedelta(days=30)


def create_paper_withdrawal(
    db: Session,
    order_id: uuid.UUID,
    *,
    paper_number: str,
    quantity_m3: Decimal,
    truck: str,
    driver: str,
    exited_at: datetime,
    actor: CurrentUser,
) -> Withdrawal:
    """A pre-printed paper Delivery Note (`BLP-<PLANT>-NNNNNN`) written during an outage, entered
    afterwards: created already exited, at the time written on the paper. Same quantity rules as
    `create_withdrawal`; the number comes from the booklet, not from `next_number`."""
    number = paper_number.strip().upper()
    order = lock_order(db, order_id, actor)
    if order.status not in (OrderStatus.OPEN, OrderStatus.IN_PROGRESS):
        raise ConcreteError("order_not_withdrawable")
    if not re.fullmatch(rf"BLP-{re.escape(order.plant.code)}-\d{{6}}", number):
        raise ConcreteError("paper_number_invalid")
    if find_by_number(db, number) is not None:
        raise ConcreteError("paper_number_taken")
    now = now_utc()
    if exited_at > now:
        raise ConcreteError("exited_at_in_future")
    if exited_at < now - PAPER_MAX_AGE:
        raise ConcreteError("exited_at_too_old")
    # Only loads of an already confirmed Order leave on paper (a mistyped date is caught here too).
    if exited_at < (order.confirmed_at or order.created_at):
        raise ConcreteError("exited_at_before_order")
    if quantity_m3 > order.quantity_m3 - withdrawn_m3(db, order):
        raise ConcreteError("quantity_exceeds_remaining")
    w = Withdrawal(
        id=uuid.uuid4(),
        number=number,
        order_id=order.id,
        plant_id=order.plant_id,
        quantity_m3=quantity_m3,
        truck=truck.strip().upper(),
        driver=driver.strip(),
        status=WithdrawalStatus.EXITED,
        created_by=actor.id,
        created_by_name=actor.full_name,
        created_at=now,
        exited_at=exited_at,
        exited_by=actor.id,
        exited_by_name=actor.full_name,
        paper=True,
    )
    try:
        with db.begin_nested():
            db.add(w)
            db.flush()
    except IntegrityError:
        # The unique number. Reachable: the order lock covers only this Order, so two Orders at the
        # same Plant can race on one paper number between `find_by_number` and this insert.
        raise ConcreteError("paper_number_taken") from None
    refresh_status(db, order)
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="withdrawal.paper_entered",
        entity_type="withdrawal",
        entity_id=w.id,
        data={
            "number": number,
            "order_number": order.number,
            "quantity_m3": to_str(quantity_m3),
            "exited_at": exited_at.astimezone(UTC).isoformat(),
        },
    )
    return w


def cancel_withdrawal(
    db: Session,
    withdrawal_id: uuid.UUID,
    *,
    reason: str,
    actor: CurrentUser,
) -> Withdrawal:
    withdrawal = db.get(Withdrawal, withdrawal_id)
    if withdrawal is None:
        raise ConcreteError("withdrawal_not_found")
    ensure_plant_access(actor, withdrawal.plant_id)
    order = lock_order(db, withdrawal.order_id, actor)
    w = (
        db.execute(
            select(Withdrawal)
            .where(Withdrawal.id == withdrawal_id)
            .with_for_update(of=Withdrawal)
            .execution_options(populate_existing=True)
        )
        .scalar_one()
    )
    if w.status == WithdrawalStatus.EXITED:
        raise ConcreteError("already_exited")
    if w.status == WithdrawalStatus.CANCELLED:
        raise ConcreteError("already_cancelled")
    w.status = WithdrawalStatus.CANCELLED
    w.cancelled_at = now_utc()
    w.cancelled_by = actor.id
    w.cancel_reason = reason
    db.flush()
    refresh_status(db, order)
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="withdrawal.cancelled",
        entity_type="withdrawal",
        entity_id=w.id,
        data={
            "number": w.number,
            "order_number": order.number,
            "quantity_m3": to_str(w.quantity_m3),
            "reason": reason,
        },
    )
    return w


def get_withdrawal(db: Session, withdrawal_id: uuid.UUID, actor: CurrentUser) -> Withdrawal:
    w = db.get(Withdrawal, withdrawal_id)
    if w is None:
        raise ConcreteError("withdrawal_not_found")
    ensure_plant_access(actor, w.plant_id)
    return w


def list_withdrawals(db: Session, order_id: uuid.UUID, actor: CurrentUser) -> list[Withdrawal]:
    get_order(db, order_id, actor)
    return list(
        db.scalars(
            select(Withdrawal)
            .where(Withdrawal.order_id == order_id)
            .order_by(Withdrawal.created_at.asc(), Withdrawal.number.asc())
        )
    )


def find_by_number(db: Session, number: str) -> Withdrawal | None:
    return db.scalar(select(Withdrawal).where(Withdrawal.number == number))


def lock_withdrawal_by_number(db: Session, number: str) -> Withdrawal | None:
    return db.scalar(
        select(Withdrawal)
        .where(Withdrawal.number == number)
        .with_for_update(of=Withdrawal)
        .execution_options(populate_existing=True)
    )


def mark_exited(db: Session, w: Withdrawal, actor: CurrentUser) -> None:
    w.status = WithdrawalStatus.EXITED
    w.exited_at = now_utc()
    w.exited_by = actor.id
    w.exited_by_name = actor.full_name
    db.flush()


def list_exited_between(
    db: Session,
    actor: CurrentUser,
    *,
    start: datetime,
    end: datetime,
) -> list[Withdrawal]:
    stmt = select(Withdrawal).where(
        Withdrawal.status == WithdrawalStatus.EXITED,
        Withdrawal.exited_at >= start,
        Withdrawal.exited_at < end,
    )
    if actor.role is not Role.ADMIN:
        stmt = stmt.where(Withdrawal.plant_id.in_(actor.plant_ids))
    stmt = stmt.order_by(Withdrawal.exited_at.desc())
    return list(db.scalars(stmt))
