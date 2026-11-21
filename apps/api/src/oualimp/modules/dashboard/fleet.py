"""Fleet figures: read-only aggregates of exited Withdrawals per Vehicle, Driver, pump and Lessor."""

import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from oualimp.modules.concrete import Order, Withdrawal, WithdrawalStatus
from oualimp.modules.dashboard.schemas import (
    DriverFigure,
    FleetFiguresOut,
    FleetTotals,
    LessorFigure,
    PumpFigure,
    VehicleFigure,
)
from oualimp.modules.dashboard.queries import ZERO, period_bounds, sql_algiers_day, sum_or_zero
from oualimp.modules.fleet import Driver, Lessor, Ownership, Vehicle


def _km(round_trips: int | None) -> Decimal:
    return Decimal(round_trips or 0).quantize(ZERO)


def fleet_figures(db: Session, from_day: date, to_day: date, plant_ids: frozenset[uuid.UUID] | None) -> FleetFiguresOut:
    """Exited Withdrawals in the Algiers days from_day..to_day (inclusive) that name a Vehicle (pump figures: of Orders that name the Pump);
    `plant_ids` restricts them to those Plants (None = all)."""
    lo, hi = period_bounds(from_day, to_day)
    # Pump figures count every exited load of an Order that names the Pump, collected or delivered.
    pump_scope = [
        Withdrawal.status == WithdrawalStatus.EXITED,
        Withdrawal.exited_at >= lo,
        Withdrawal.exited_at < hi,
    ]
    if plant_ids is not None:
        pump_scope.append(Withdrawal.plant_id.in_(plant_ids))
    # Truck, Driver and km figures need the Vehicle the load left with (Collected loads have none).
    scope = [*pump_scope, Withdrawal.vehicle_id.is_not(None)]

    loads = func.count(Withdrawal.id)
    m3 = sum_or_zero(Withdrawal.quantity_m3)
    round_trips = func.sum(2 * Order.km)

    truck_rows = db.execute(
        select(
            Vehicle.id,
            Vehicle.label,
            Vehicle.plate,
            Vehicle.ownership,
            Vehicle.lessor_id,
            Lessor.name,
            loads,
            m3,
            round_trips,
            func.count(func.distinct(sql_algiers_day(Withdrawal.exited_at))),
        )
        .select_from(Withdrawal)
        .join(Order, Order.id == Withdrawal.order_id)
        .join(Vehicle, Vehicle.id == Withdrawal.vehicle_id)
        .outerjoin(Lessor, Lessor.id == Vehicle.lessor_id)
        .where(*scope)
        .group_by(Vehicle.id, Vehicle.label, Vehicle.plate, Vehicle.ownership, Vehicle.lessor_id, Lessor.name)
        .order_by(m3.desc(), Vehicle.label, Vehicle.id)
    ).all()
    trucks = [
        VehicleFigure(
            vehicle_id=vid,
            label=label,
            plate=plate,
            ownership=ownership,
            lessor_name=lessor_name,
            loads=n,
            m3=qty,
            est_km=_km(km),
            days_used=days,
        )
        for vid, label, plate, ownership, _lid, lessor_name, n, qty, km, days in truck_rows
    ]

    drivers = [
        DriverFigure(driver_id=did, full_name=name, lessor_name=lessor_name, loads=n, m3=qty, est_km=_km(km))
        for did, name, lessor_name, n, qty, km in db.execute(
            select(Driver.id, Driver.full_name, Lessor.name, loads, m3, round_trips)
            .select_from(Withdrawal)
            .join(Order, Order.id == Withdrawal.order_id)
            .join(Driver, Driver.id == Withdrawal.driver_id)
            .outerjoin(Lessor, Lessor.id == Driver.lessor_id)
            .where(*scope)
            .group_by(Driver.id, Driver.full_name, Lessor.name)
            .order_by(m3.desc(), Driver.full_name, Driver.id)
        )
    ]

    pump = aliased(Vehicle)
    pump_rows = db.execute(
        select(
            pump.id,
            pump.label,
            pump.plate,
            pump.ownership,
            pump.lessor_id,
            Lessor.name,
            func.count(func.distinct(Order.id)),
            m3,
        )
        .select_from(Withdrawal)
        .join(Order, Order.id == Withdrawal.order_id)
        .join(pump, pump.id == Order.pump_vehicle_id)
        .outerjoin(Lessor, Lessor.id == pump.lessor_id)
        .where(*pump_scope)
        .group_by(pump.id, pump.label, pump.plate, pump.ownership, pump.lessor_id, Lessor.name)
        .order_by(m3.desc(), pump.label, pump.id)
    ).all()
    pumps = [
        PumpFigure(vehicle_id=vid, label=label, plate=plate, ownership=own, lessor_name=lname, orders=n, m3=qty)
        for vid, label, plate, own, _lid, lname, n, qty in pump_rows
    ]

    # Per Lessor: add up the Vehicle rows (loads, m3 and km add up; an Order has one pump).
    names: dict[uuid.UUID, str] = {}
    acc: dict[uuid.UUID, dict] = defaultdict(lambda: {"tl": 0, "tm": ZERO, "tk": ZERO, "po": 0, "pm": ZERO})
    for t, row in zip(trucks, truck_rows, strict=True):
        lid = row[4]
        if lid is not None:
            a = acc[lid]
            a["tl"] += t.loads
            a["tm"] += t.m3
            a["tk"] += t.est_km
            names[lid] = t.lessor_name or ""
    for _vid, _label, _plate, _own, lid, lname, n, qty in pump_rows:
        if lid is not None:
            a = acc[lid]
            a["po"] += n
            a["pm"] += qty
            names[lid] = lname or ""
    lessors = sorted(
        (
            LessorFigure(
                lessor_id=lid,
                name=names[lid],
                truck_loads=a["tl"],
                truck_m3=a["tm"],
                truck_est_km=a["tk"],
                pump_orders=a["po"],
                pump_m3=a["pm"],
            )
            for lid, a in acc.items()
        ),
        key=lambda x: (-(x.truck_m3 + x.pump_m3), x.name, x.lessor_id),
    )

    def total(own: Ownership) -> tuple[int, Decimal]:
        mine = [t for t in trucks if t.ownership is own]
        return sum(t.loads for t in mine), sum((t.m3 for t in mine), ZERO)

    owned_loads, owned_m3 = total(Ownership.OWNED)
    rented_loads, rented_m3 = total(Ownership.RENTED)
    return FleetFiguresOut(
        trucks=trucks,
        drivers=drivers,
        pumps=pumps,
        lessors=lessors,
        totals=FleetTotals(owned_loads=owned_loads, rented_loads=rented_loads, owned_m3=owned_m3, rented_m3=rented_m3),
    )
