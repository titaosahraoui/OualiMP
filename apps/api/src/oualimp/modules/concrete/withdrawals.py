import re
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from oualimp.clock import now_utc
from oualimp.modules.audit import record_event
from oualimp.modules.concrete.errors import ConcreteError
from oualimp.modules.concrete.models import Adjustment, Order, OrderStatus, Withdrawal, WithdrawalStatus
from oualimp.modules.concrete.orders import get_order, lock_order
from oualimp.modules.fleet import pick_driver, pick_truck
from oualimp.modules.identity import CurrentUser, Role, ensure_plant_access
from oualimp.modules.numbering import next_number
from oualimp.money import to_str
from oualimp.pagination import paginate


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


def exited_m3_many(db: Session, order_ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    """Delivered quantity per Order = Σ exited Withdrawals − Σ returned Adjustments (never below 0).
    A created Withdrawal reserves quantity (it is in `withdrawn_m3`) but has not left the Plant yet."""
    if not order_ids:
        return {}
    exited = dict(
        db.execute(
            select(Withdrawal.order_id, func.sum(Withdrawal.quantity_m3))
            .where(Withdrawal.order_id.in_(order_ids), Withdrawal.status == WithdrawalStatus.EXITED)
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
    return {i: max(zero, (exited.get(i) or zero) - (returned.get(i) or zero)) for i in order_ids}


def exited_m3(db: Session, order: Order) -> Decimal:
    """Delivered quantity of an Order = Σ exited Withdrawals − Σ returned Adjustments."""
    return exited_m3_many(db, [order.id])[order.id]


def refresh_status(db: Session, order: Order) -> None:
    """Order status after any Withdrawal/Gate Exit/Adjustment/quantity change (never touches
    awaiting_payment or closed_early). Completed only once the whole quantity has exited the
    gate; a printed Delivery Note still at the Plant keeps the Order in progress."""
    if order.status in (OrderStatus.AWAITING_PAYMENT, OrderStatus.CLOSED_EARLY):
        return
    if exited_m3(db, order) >= order.quantity_m3:
        order.status = OrderStatus.COMPLETED
    elif withdrawn_m3(db, order) > 0:
        order.status = OrderStatus.IN_PROGRESS
    else:
        order.status = OrderStatus.OPEN
    db.flush()


def resolve_fleet(
    db: Session,
    order: Order,
    quantity_m3: Decimal,
    vehicle_id: uuid.UUID | None,
    driver_id: uuid.UUID | None,
    truck: str | None,
    driver: str | None,
    *,
    paper: bool,
) -> tuple[uuid.UUID | None, uuid.UUID | None, str, str]:
    """(vehicle_id, driver_id, truck text, driver text) to store. Delivered: a registered Vehicle and Driver,
    text snapshotted from them. Collected (the customer's own truck): free text, no ids. Fleet rows are
    read without locks; the `fleet_*` shape errors are raised before any fleet read."""
    if order.collected:
        if vehicle_id is not None or driver_id is not None:
            raise ConcreteError("fleet_not_allowed_collected")
        truck_text = (truck or "").strip()
        driver_text = (driver or "").strip()
        if len(truck_text) < 2 or len(driver_text) < 2:
            raise ConcreteError("fleet_text_required")
        return None, None, truck_text.upper(), driver_text
    if truck is not None or driver is not None:
        raise ConcreteError("fleet_text_not_allowed")
    if vehicle_id is None:
        raise ConcreteError("vehicle_required")
    if driver_id is None:
        raise ConcreteError("driver_required")
    vehicle = pick_truck(db, vehicle_id, quantity_m3, paper=paper)
    chosen = pick_driver(db, driver_id, paper=paper)
    return vehicle.id, chosen.id, vehicle.plate.upper(), chosen.full_name


def create_withdrawal(
    db: Session,
    order_id: uuid.UUID,
    *,
    quantity_m3: Decimal,
    vehicle_id: uuid.UUID | None = None,
    driver_id: uuid.UUID | None = None,
    truck: str | None = None,
    driver: str | None = None,
    actor: CurrentUser,
) -> Withdrawal:
    order = lock_order(db, order_id, actor)
    if order.status not in (OrderStatus.OPEN, OrderStatus.IN_PROGRESS):
        raise ConcreteError("order_not_withdrawable")
    current_withdrawn = withdrawn_m3(db, order)
    remaining = order.quantity_m3 - current_withdrawn
    if quantity_m3 > remaining:
        raise ConcreteError("quantity_exceeds_remaining")
    vid, did, truck_text, driver_text = resolve_fleet(
        db, order, quantity_m3, vehicle_id, driver_id, truck, driver, paper=False
    )
    number = next_number(db, "BL", at=now_utc(), plant_code=order.plant.code)
    w = Withdrawal(
        id=uuid.uuid4(),
        number=number,
        order_id=order.id,
        plant_id=order.plant_id,
        quantity_m3=quantity_m3,
        truck=truck_text,
        driver=driver_text,
        vehicle_id=vid,
        driver_id=did,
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
    vehicle_id: uuid.UUID | None = None,
    driver_id: uuid.UUID | None = None,
    truck: str | None = None,
    driver: str | None = None,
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
    vid, did, truck_text, driver_text = resolve_fleet(
        db, order, quantity_m3, vehicle_id, driver_id, truck, driver, paper=True
    )
    w = Withdrawal(
        id=uuid.uuid4(),
        number=number,
        order_id=order.id,
        plant_id=order.plant_id,
        quantity_m3=quantity_m3,
        truck=truck_text,
        driver=driver_text,
        vehicle_id=vid,
        driver_id=did,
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
    w = db.execute(
        select(Withdrawal)
        .where(Withdrawal.id == withdrawal_id)
        .with_for_update(of=Withdrawal)
        .execution_options(populate_existing=True)
    ).scalar_one()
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


def _normalise_note_number(number: str) -> str:
    """A scanned or typed Delivery Note number: trimmed, upper case (`bl-…` matches `BL-…`)."""
    return number.strip().upper()


def lookup_delivery_note(db: Session, number: str, actor: CurrentUser) -> Withdrawal:
    """The Withdrawal of a Delivery Note number, for the gate. No lock."""
    w = find_by_number(db, _normalise_note_number(number))
    if w is None:
        raise ConcreteError("withdrawal_not_found")
    ensure_plant_access(actor, w.plant_id)
    return w


def record_gate_exit(db: Session, number: str, actor: CurrentUser) -> Withdrawal:
    """The Gate Exit of a Withdrawal, by its Delivery Note number: created -> exited, once, then the
    Order's status is refreshed (the last load out completes it). Locks the Order, then the
    Withdrawal row, in the same order as `cancel_withdrawal`, so an exit and a cancel serialise."""
    found = find_by_number(db, _normalise_note_number(number))
    if found is None:
        raise ConcreteError("withdrawal_not_found")
    ensure_plant_access(actor, found.plant_id)
    order = lock_order(db, found.order_id, actor)
    w = db.execute(
        select(Withdrawal)
        .where(Withdrawal.id == found.id)
        .with_for_update(of=Withdrawal)
        .execution_options(populate_existing=True)
    ).scalar_one()
    if w.status == WithdrawalStatus.EXITED:
        raise ConcreteError("already_exited")
    if w.status == WithdrawalStatus.CANCELLED:
        raise ConcreteError("withdrawal_cancelled")
    w.status = WithdrawalStatus.EXITED
    w.exited_at = now_utc()
    w.exited_by = actor.id
    w.exited_by_name = actor.full_name
    db.flush()
    refresh_status(db, order)
    return w


def _exited_between(actor: CurrentUser, start: datetime, end: datetime) -> list[ColumnElement[bool]]:
    """The conditions picking the Withdrawals that left in [start, end) from the actor's Plants (every
    Plant for an Admin)."""
    conditions = [
        Withdrawal.status == WithdrawalStatus.EXITED,
        Withdrawal.exited_at >= start,
        Withdrawal.exited_at < end,
    ]
    if actor.role is not Role.ADMIN:
        conditions.append(Withdrawal.plant_id.in_(actor.plant_ids))
    return conditions


# Unique per Withdrawal (Delivery Note numbers are), so paging never skips or repeats a note that left in
# the same instant as another.
EXIT_KEYS = (Withdrawal.exited_at, Withdrawal.number)


def list_exited_between(
    db: Session,
    actor: CurrentUser,
    *,
    start: datetime,
    end: datetime,
    limit: int,
    cursor: str | None = None,
) -> tuple[list[Withdrawal], str | None]:
    """A page of the Withdrawals that left in [start, end), latest first, and the cursor for the next page."""
    stmt = select(Withdrawal).where(*_exited_between(actor, start, end))
    return paginate(db.scalars, stmt, EXIT_KEYS, cursor=cursor, limit=limit, descending=True)


def exited_totals_between(db: Session, actor: CurrentUser, *, start: datetime, end: datetime) -> tuple[int, Decimal]:
    """How many Withdrawals left in [start, end), and their volume in m³."""
    count, volume = db.execute(
        select(func.count(), func.coalesce(func.sum(Withdrawal.quantity_m3), 0)).where(
            *_exited_between(actor, start, end)
        )
    ).one()
    return count, Decimal(volume)
