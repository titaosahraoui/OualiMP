"""Pick checks other modules run when they assign a Vehicle or Driver to a delivery. Read-only, no locks.
`paper=True` (a paper ticket records what already happened) skips the pickable and active checks only."""

import uuid
from decimal import Decimal

from sqlalchemy.orm import Session

from oualimp.modules.fleet.models import Driver, Vehicle, VehicleKind
from oualimp.modules.fleet.service import FleetError


def _pick_vehicle(db: Session, vehicle_id: uuid.UUID, kind: VehicleKind, paper: bool) -> Vehicle:
    vehicle = db.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise FleetError("vehicle_not_found")
    if vehicle.kind is not kind:
        raise FleetError("vehicle_wrong_kind")
    if not paper and (not vehicle.active or vehicle.out_of_service_since is not None):
        raise FleetError("vehicle_not_pickable")
    return vehicle


def pick_truck(db: Session, vehicle_id: uuid.UUID, quantity_m3: Decimal, *, paper: bool = False) -> Vehicle:
    truck = _pick_vehicle(db, vehicle_id, VehicleKind.MIXER_TRUCK, paper)
    if truck.capacity_m3 is not None and quantity_m3 > truck.capacity_m3:
        raise FleetError("load_over_capacity")
    return truck


def pick_pump(db: Session, vehicle_id: uuid.UUID) -> Vehicle:
    return _pick_vehicle(db, vehicle_id, VehicleKind.PUMP, False)


def pick_driver(db: Session, driver_id: uuid.UUID, *, paper: bool = False) -> Driver:
    driver = db.get(Driver, driver_id)
    if driver is None:
        raise FleetError("driver_not_found")
    if not paper and not driver.active:
        raise FleetError("driver_inactive")
    return driver
