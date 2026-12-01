"""The fleet registry: Lessors, Vehicles, Drivers. Raises FleetError with stable codes; the API layer
maps them to HTTP. Services never commit."""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from oualimp.clock import now_utc
from oualimp.errors import DomainError
from oualimp.modules.audit import record_event
from oualimp.modules.fleet.models import Driver, Lessor, Ownership, Vehicle, VehicleKind, plate_key
from oualimp.modules.fleet.schemas import (
    DriverIn,
    DriverPatch,
    LessorIn,
    LessorPatch,
    VehicleIn,
    VehiclePatch,
)
from oualimp.modules.identity import CurrentUser, Plant, ensure_plant_access
from oualimp.references import is_referenced, referenced_ids


class FleetError(DomainError):
    STATUS = {
        "vehicle_not_found": 404,
        "driver_not_found": 404,
        "lessor_not_found": 404,
        "plant_not_found": 404,
        "plate_taken": 409,
        "already_out_of_service": 409,
        "not_out_of_service": 409,
        "lessor_name_taken": 409,
        "in_use": 409,
        "forbidden_role": 403,
        # Pick codes, surfaced by the modules that assign a Vehicle or Driver (concrete).
        "vehicle_not_pickable": 409,
        "driver_inactive": 409,
        "load_over_capacity": 409,
    }


def _audit(
    db: Session, actor: CurrentUser, action: str, entity_type: str, entity_id: uuid.UUID, data: dict[str, Any]
) -> None:
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        data=data,
    )


def _names(vehicle: Vehicle) -> dict[str, Any]:
    """What the Journal shows for a vehicle, recorded with each of its events."""
    return {"plate": vehicle.plate, "label": vehicle.label}


def _flush_unique(db: Session, row: Lessor | Vehicle | Driver, code: str) -> None:
    """A concurrent insert of the same key lands here; the savepoint keeps the session usable."""
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
    except IntegrityError:
        raise FleetError(code) from None
    db.refresh(row)


def _check_plant(db: Session, actor: CurrentUser, plant_id: uuid.UUID) -> None:
    if db.get(Plant, plant_id) is None:
        raise FleetError("plant_not_found")
    ensure_plant_access(actor, plant_id)


def _check_lessor(db: Session, lessor_id: uuid.UUID | None) -> None:
    if lessor_id is not None and db.get(Lessor, lessor_id) is None:
        raise FleetError("lessor_not_found")


def in_use_ids(db: Session, rows: list[Lessor] | list[Vehicle] | list[Driver]) -> set[uuid.UUID]:
    """Which of `rows` something refers to (they cannot be deleted): one query for the whole list."""
    if not rows:
        return set()
    return referenced_ids(db, type(rows[0]).__tablename__, [r.id for r in rows])


def _delete(db: Session, row: Lessor | Vehicle | Driver) -> None:
    """Hard-delete a row nothing refers to. A reference added meanwhile by another transaction makes
    the foreign key refuse the delete: same answer, `in_use`."""
    if is_referenced(db, row.__tablename__, row.id):
        raise FleetError("in_use")
    try:
        with db.begin_nested():
            db.delete(row)
            db.flush()
    except IntegrityError:
        raise FleetError("in_use") from None


# --- Lessors -----------------------------------------------------------------------------------


def get_lessor(db: Session, lessor_id: uuid.UUID) -> Lessor:
    lessor = db.get(Lessor, lessor_id)
    if lessor is None:
        raise FleetError("lessor_not_found")
    return lessor


def list_lessors(db: Session) -> list[Lessor]:
    return list(db.scalars(select(Lessor).order_by(func.lower(Lessor.name), Lessor.id)))


def _lessor_name_free(db: Session, name: str, own_id: uuid.UUID | None) -> None:
    stmt = select(Lessor.id).where(func.lower(Lessor.name) == name.lower())
    if own_id is not None:
        stmt = stmt.where(Lessor.id != own_id)
    if db.scalar(stmt) is not None:
        raise FleetError("lessor_name_taken")


def create_lessor(db: Session, data: LessorIn) -> Lessor:
    _lessor_name_free(db, data.name, None)
    lessor = Lessor(name=data.name, phone=data.phone, active=True)
    _flush_unique(db, lessor, "lessor_name_taken")
    return lessor


def update_lessor(db: Session, lessor_id: uuid.UUID, data: LessorPatch, actor: CurrentUser) -> Lessor:
    lessor = get_lessor(db, lessor_id)
    was_active = lessor.active
    if data.name is not None:
        if data.name.lower() != lessor.name.lower():
            _lessor_name_free(db, data.name, lessor.id)
        lessor.name = data.name
    if "phone" in data.model_fields_set:
        lessor.phone = data.phone
    if data.active is not None:
        lessor.active = data.active
    _flush_unique(db, lessor, "lessor_name_taken")
    if was_active and not lessor.active:
        _audit(db, actor, "lessor.deactivated", "lessor", lessor.id, {"name": lessor.name})
    return lessor


def delete_lessor(db: Session, lessor_id: uuid.UUID, actor: CurrentUser) -> None:
    lessor = get_lessor(db, lessor_id)
    snapshot = {"name": lessor.name, "phone": lessor.phone, "active": lessor.active}
    _delete(db, lessor)
    _audit(db, actor, "lessor.deleted", "lessor", lessor_id, snapshot)


# --- Vehicles ----------------------------------------------------------------------------------


def get_vehicle(db: Session, vehicle_id: uuid.UUID) -> Vehicle:
    vehicle = db.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise FleetError("vehicle_not_found")
    return vehicle


def list_vehicles(
    db: Session,
    *,
    kind: VehicleKind | None = None,
    plant_id: uuid.UUID | None = None,
    pickable: bool = False,
) -> list[Vehicle]:
    """By label; with `plant_id`, that Plant's Vehicles first (trucks move between Plants: nothing is excluded)."""
    stmt = select(Vehicle)
    if kind is not None:
        stmt = stmt.where(Vehicle.kind == kind)
    if pickable:
        stmt = stmt.where(Vehicle.active.is_(True), Vehicle.out_of_service_since.is_(None))
    order: list[Any] = [func.lower(Vehicle.label), Vehicle.id]
    if plant_id is not None:
        order.insert(0, (Vehicle.home_plant_id == plant_id).desc())
    return list(db.scalars(stmt.order_by(*order)))


def _check_vehicle_rules(
    kind: VehicleKind, ownership: Ownership, lessor_id: uuid.UUID | None, capacity: Decimal | None, plate: str
) -> None:
    if not plate_key(plate):
        raise FleetError("plate_invalid")
    if ownership is Ownership.RENTED and lessor_id is None:
        raise FleetError("lessor_required")
    if ownership is Ownership.OWNED and lessor_id is not None:
        raise FleetError("lessor_not_allowed")
    if kind is VehicleKind.MIXER_TRUCK and capacity is None:
        raise FleetError("capacity_required")
    if kind is VehicleKind.PUMP and capacity is not None:
        raise FleetError("capacity_not_allowed")


def _plate_free(db: Session, key: str, own_id: uuid.UUID | None) -> None:
    stmt = select(Vehicle.id).where(Vehicle.plate_key == key)
    if own_id is not None:
        stmt = stmt.where(Vehicle.id != own_id)
    if db.scalar(stmt) is not None:
        raise FleetError("plate_taken")


def create_vehicle(db: Session, data: VehicleIn, actor: CurrentUser) -> Vehicle:
    _check_vehicle_rules(data.kind, data.ownership, data.lessor_id, data.capacity_m3, data.plate)
    _check_plant(db, actor, data.home_plant_id)
    _check_lessor(db, data.lessor_id)
    key = plate_key(data.plate)
    _plate_free(db, key, None)
    vehicle = Vehicle(
        kind=data.kind,
        ownership=data.ownership,
        lessor_id=data.lessor_id,
        plate=data.plate,
        plate_key=key,
        label=data.label,
        capacity_m3=data.capacity_m3,
        home_plant_id=data.home_plant_id,
        active=True,
    )
    _flush_unique(db, vehicle, "plate_taken")
    return vehicle


def update_vehicle(db: Session, vehicle_id: uuid.UUID, data: VehiclePatch, actor: CurrentUser) -> Vehicle:
    vehicle = get_vehicle(db, vehicle_id)
    given = data.model_fields_set
    ensure_plant_access(actor, vehicle.home_plant_id)
    if data.kind is not None and data.kind != vehicle.kind:
        raise FleetError("kind_not_changeable")
    kind = vehicle.kind
    ownership = data.ownership if data.ownership is not None else vehicle.ownership
    lessor_id = data.lessor_id if "lessor_id" in given else vehicle.lessor_id
    capacity = data.capacity_m3 if "capacity_m3" in given else vehicle.capacity_m3
    plate = data.plate if data.plate is not None else vehicle.plate
    _check_vehicle_rules(kind, ownership, lessor_id, capacity, plate)
    if data.home_plant_id is not None and data.home_plant_id != vehicle.home_plant_id:
        _check_plant(db, actor, data.home_plant_id)
    if lessor_id != vehicle.lessor_id:
        _check_lessor(db, lessor_id)
    key = plate_key(plate)
    if key != vehicle.plate_key:
        _plate_free(db, key, vehicle.id)

    was_active = vehicle.active
    vehicle.kind, vehicle.ownership, vehicle.lessor_id, vehicle.capacity_m3 = kind, ownership, lessor_id, capacity
    vehicle.plate, vehicle.plate_key = plate, key
    if data.label is not None:
        vehicle.label = data.label
    if data.home_plant_id is not None:
        vehicle.home_plant_id = data.home_plant_id
    if data.active is not None:
        vehicle.active = data.active
    _flush_unique(db, vehicle, "plate_taken")
    if was_active and not vehicle.active:
        _audit(db, actor, "vehicle.deactivated", "vehicle", vehicle.id, _names(vehicle))
    return vehicle


def delete_vehicle(db: Session, vehicle_id: uuid.UUID, actor: CurrentUser) -> None:
    vehicle = get_vehicle(db, vehicle_id)
    snapshot = {
        **_names(vehicle),
        "kind": vehicle.kind.value,
        "ownership": vehicle.ownership.value,
        "lessor": vehicle.lessor.name if vehicle.lessor else None,
        "capacity_m3": str(vehicle.capacity_m3) if vehicle.capacity_m3 is not None else None,
        "home_plant": vehicle.home_plant.code,
        "active": vehicle.active,
    }
    _delete(db, vehicle)
    _audit(db, actor, "vehicle.deleted", "vehicle", vehicle_id, snapshot)


def _managed_vehicle(db: Session, vehicle_id: uuid.UUID, actor: CurrentUser) -> Vehicle:
    vehicle = get_vehicle(db, vehicle_id)
    ensure_plant_access(actor, vehicle.home_plant_id)
    return vehicle


def set_out_of_service(db: Session, vehicle_id: uuid.UUID, reason: str, actor: CurrentUser) -> Vehicle:
    vehicle = _managed_vehicle(db, vehicle_id, actor)
    if vehicle.out_of_service_since is not None:
        raise FleetError("already_out_of_service")
    vehicle.out_of_service_since = now_utc()
    vehicle.out_of_service_reason = reason
    db.flush()
    _audit(db, actor, "vehicle.out_of_service", "vehicle", vehicle.id, {**_names(vehicle), "reason": reason})
    return vehicle


def set_back_in_service(db: Session, vehicle_id: uuid.UUID, actor: CurrentUser) -> Vehicle:
    vehicle = _managed_vehicle(db, vehicle_id, actor)
    if vehicle.out_of_service_since is None:
        raise FleetError("not_out_of_service")
    vehicle.out_of_service_since = None
    vehicle.out_of_service_reason = None
    db.flush()
    _audit(db, actor, "vehicle.back_in_service", "vehicle", vehicle.id, _names(vehicle))
    return vehicle


# --- Drivers -----------------------------------------------------------------------------------


def get_driver(db: Session, driver_id: uuid.UUID) -> Driver:
    driver = db.get(Driver, driver_id)
    if driver is None:
        raise FleetError("driver_not_found")
    return driver


def list_drivers(db: Session, *, plant_id: uuid.UUID | None = None, active: bool | None = None) -> list[Driver]:
    """By name; with `plant_id`, that Plant's Drivers first (nothing is excluded)."""
    stmt = select(Driver)
    if active is not None:
        stmt = stmt.where(Driver.active.is_(active))
    order: list[Any] = [func.lower(Driver.full_name), Driver.id]
    if plant_id is not None:
        order.insert(0, (Driver.home_plant_id == plant_id).desc())
    return list(db.scalars(stmt.order_by(*order)))


def create_driver(db: Session, data: DriverIn, actor: CurrentUser) -> Driver:
    _check_plant(db, actor, data.home_plant_id)
    _check_lessor(db, data.lessor_id)
    driver = Driver(
        full_name=data.full_name,
        phone=data.phone,
        home_plant_id=data.home_plant_id,
        lessor_id=data.lessor_id,
        active=True,
    )
    db.add(driver)
    db.flush()
    db.refresh(driver)
    return driver


def update_driver(db: Session, driver_id: uuid.UUID, data: DriverPatch, actor: CurrentUser) -> Driver:
    driver = get_driver(db, driver_id)
    given = data.model_fields_set
    ensure_plant_access(actor, driver.home_plant_id)
    if data.home_plant_id is not None and data.home_plant_id != driver.home_plant_id:
        _check_plant(db, actor, data.home_plant_id)
    if "lessor_id" in given and data.lessor_id != driver.lessor_id:
        _check_lessor(db, data.lessor_id)
    was_active = driver.active
    if data.full_name is not None:
        driver.full_name = data.full_name
    if "phone" in given:
        driver.phone = data.phone
    if data.home_plant_id is not None:
        driver.home_plant_id = data.home_plant_id
    if "lessor_id" in given:
        driver.lessor_id = data.lessor_id
    if data.active is not None:
        driver.active = data.active
    db.flush()
    db.refresh(driver)
    if was_active and not driver.active:
        _audit(db, actor, "driver.deactivated", "driver", driver.id, {"full_name": driver.full_name})
    return driver


def delete_driver(db: Session, driver_id: uuid.UUID, actor: CurrentUser) -> None:
    driver = get_driver(db, driver_id)
    snapshot = {
        "full_name": driver.full_name,
        "phone": driver.phone,
        "home_plant": driver.home_plant.code,
        "lessor": driver.lessor.name if driver.lessor else None,
        "active": driver.active,
    }
    _delete(db, driver)
    _audit(db, actor, "driver.deleted", "driver", driver_id, snapshot)
