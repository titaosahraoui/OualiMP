"""What the order form suggests for delivering a quantity: the Plant's free mixer trucks with the number of
rotations, and its free Pumps. A hint only, never a reservation; nothing is locked.

The system does not know when a truck is back on site, so "free" means: registered at the Plant, active,
in service, and not on a printed Delivery Note still waiting at the gate. A Pump is free when no unfinished
Order (awaiting confirmation, open or in progress) has it."""

import math
import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from oualimp.modules.concrete.models import Order, OrderStatus, Withdrawal, WithdrawalStatus
from oualimp.modules.fleet import Vehicle, VehicleKind, list_vehicles
from oualimp.modules.identity import CurrentUser, ensure_plant_access, get_plant

UNFINISHED = (OrderStatus.AWAITING_CONFIRMATION, OrderStatus.OPEN, OrderStatus.IN_PROGRESS)


@dataclass(frozen=True)
class DeliverySuggestion:
    trucks: list[Vehicle]
    busy_trucks: int
    load_m3: Decimal | None  # the largest free truck's capacity
    rotations: int | None  # quantity / load, rounded up; None when no truck is free
    pumps: list[Vehicle]
    busy_pumps: int


def _plant_fleet(db: Session, plant_id: uuid.UUID, kind: VehicleKind) -> list[Vehicle]:
    return [v for v in list_vehicles(db, kind=kind, plant_id=plant_id, pickable=True) if v.home_plant_id == plant_id]


def suggest_delivery(db: Session, plant_id: uuid.UUID, quantity_m3: Decimal, actor: CurrentUser) -> DeliverySuggestion:
    plant = get_plant(db, plant_id)  # 404 plant_not_found
    ensure_plant_access(actor, plant.id)  # 403 plant_forbidden

    trucks = _plant_fleet(db, plant.id, VehicleKind.MIXER_TRUCK)
    loading = set(
        db.scalars(
            select(Withdrawal.vehicle_id).where(
                Withdrawal.status == WithdrawalStatus.CREATED, Withdrawal.vehicle_id.in_([t.id for t in trucks])
            )
        )
    )
    free_trucks = [t for t in trucks if t.id not in loading]
    capacities = [t.capacity_m3 for t in free_trucks if t.capacity_m3]
    load = max(capacities) if capacities else None

    pumps = _plant_fleet(db, plant.id, VehicleKind.PUMP)
    taken = set(
        db.scalars(
            select(Order.pump_vehicle_id).where(
                Order.status.in_(UNFINISHED), Order.pump_vehicle_id.in_([p.id for p in pumps])
            )
        )
    )
    return DeliverySuggestion(
        trucks=free_trucks,
        busy_trucks=len(trucks) - len(free_trucks),
        load_m3=load,
        rotations=None if load is None else math.ceil(quantity_m3 / load),
        pumps=[p for p in pumps if p.id not in taken],
        busy_pumps=len(taken),
    )
