import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.fleet import service
from oualimp.modules.fleet.models import Driver, Lessor, Vehicle, VehicleKind
from oualimp.modules.fleet.schemas import (
    DriverIn,
    DriverOut,
    DriverPatch,
    LessorIn,
    LessorOut,
    LessorPatch,
    OutOfServiceIn,
    VehicleIn,
    VehicleOut,
    VehiclePatch,
)
from oualimp.modules.identity import CurrentUser, Role, require_roles

router = APIRouter(prefix="/fleet", tags=["fleet"])


READER = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.MANAGER, Role.ADMIN))
MANAGER = Depends(require_roles(Role.MANAGER, Role.ADMIN))
ADMIN = Depends(require_roles(Role.ADMIN))


def _deletable(db: Session, row: Lessor | Vehicle | Driver) -> bool:
    return not service.in_use_ids(db, [row])


def lessor_out(x: Lessor, deletable: bool) -> LessorOut:
    return LessorOut(id=x.id, name=x.name, phone=x.phone, active=x.active, deletable=deletable)


def vehicle_out(v: Vehicle, deletable: bool) -> VehicleOut:
    return VehicleOut(
        id=v.id,
        kind=v.kind,
        ownership=v.ownership,
        lessor_id=v.lessor_id,
        lessor_name=v.lessor.name if v.lessor else None,
        plate=v.plate,
        label=v.label,
        capacity_m3=v.capacity_m3,
        home_plant_id=v.home_plant_id,
        home_plant_code=v.home_plant.code,
        active=v.active,
        out_of_service=v.out_of_service_since is not None,
        out_of_service_since=v.out_of_service_since,
        out_of_service_reason=v.out_of_service_reason,
        deletable=deletable,
    )


def driver_out(d: Driver, deletable: bool) -> DriverOut:
    return DriverOut(
        id=d.id,
        full_name=d.full_name,
        phone=d.phone,
        home_plant_id=d.home_plant_id,
        home_plant_code=d.home_plant.code,
        lessor_id=d.lessor_id,
        lessor_name=d.lessor.name if d.lessor else None,
        active=d.active,
        deletable=deletable,
    )


# --- Lessors -----------------------------------------------------------------------------------


@router.get("/lessors")
def list_lessors(db: Session = Depends(get_db), _: CurrentUser = READER) -> list[LessorOut]:
    lessors = service.list_lessors(db)
    in_use = service.in_use_ids(db, lessors)
    return [lessor_out(x, deletable=x.id not in in_use) for x in lessors]


@router.post("/lessors", status_code=201, responses={409: {}, 422: {}})
def create_lessor(body: LessorIn, db: Session = Depends(get_db), _: CurrentUser = MANAGER) -> LessorOut:
    lessor = service.create_lessor(db, body)
    db.commit()
    return lessor_out(lessor, deletable=True)


@router.patch("/lessors/{lessor_id}", responses={404: {}, 409: {}, 422: {}})
def update_lessor(
    lessor_id: uuid.UUID, body: LessorPatch, db: Session = Depends(get_db), me: CurrentUser = MANAGER
) -> LessorOut:
    lessor = service.update_lessor(db, lessor_id, body, me)
    db.commit()
    return lessor_out(lessor, deletable=_deletable(db, lessor))


@router.delete("/lessors/{lessor_id}", status_code=204, responses={403: {}, 404: {}, 409: {}})
def delete_lessor(lessor_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = ADMIN) -> None:
    service.delete_lessor(db, lessor_id, me)
    db.commit()


# --- Vehicles ----------------------------------------------------------------------------------


@router.get("/vehicles")
def list_vehicles(
    kind: VehicleKind | None = None,
    plant_id: uuid.UUID | None = None,
    pickable: bool = False,
    db: Session = Depends(get_db),
    _: CurrentUser = READER,
) -> list[VehicleOut]:
    vehicles = service.list_vehicles(db, kind=kind, plant_id=plant_id, pickable=pickable)
    in_use = service.in_use_ids(db, vehicles)
    return [vehicle_out(v, deletable=v.id not in in_use) for v in vehicles]


@router.post("/vehicles", status_code=201, responses={403: {}, 404: {}, 409: {}, 422: {}})
def create_vehicle(body: VehicleIn, db: Session = Depends(get_db), me: CurrentUser = MANAGER) -> VehicleOut:
    vehicle = service.create_vehicle(db, body, me)
    db.commit()
    return vehicle_out(vehicle, deletable=True)


@router.get("/vehicles/{vehicle_id}", responses={404: {}})
def get_vehicle(vehicle_id: uuid.UUID, db: Session = Depends(get_db), _: CurrentUser = READER) -> VehicleOut:
    vehicle = service.get_vehicle(db, vehicle_id)
    return vehicle_out(vehicle, deletable=_deletable(db, vehicle))


@router.patch("/vehicles/{vehicle_id}", responses={403: {}, 404: {}, 409: {}, 422: {}})
def update_vehicle(
    vehicle_id: uuid.UUID, body: VehiclePatch, db: Session = Depends(get_db), me: CurrentUser = MANAGER
) -> VehicleOut:
    vehicle = service.update_vehicle(db, vehicle_id, body, me)
    db.commit()
    return vehicle_out(vehicle, deletable=_deletable(db, vehicle))


@router.post("/vehicles/{vehicle_id}/out-of-service", responses={403: {}, 404: {}, 409: {}, 422: {}})
def out_of_service(
    vehicle_id: uuid.UUID, body: OutOfServiceIn, db: Session = Depends(get_db), me: CurrentUser = MANAGER
) -> VehicleOut:
    vehicle = service.set_out_of_service(db, vehicle_id, body.reason, me)
    db.commit()
    return vehicle_out(vehicle, deletable=_deletable(db, vehicle))


@router.post("/vehicles/{vehicle_id}/back-in-service", responses={403: {}, 404: {}, 409: {}})
def back_in_service(vehicle_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = MANAGER) -> VehicleOut:
    vehicle = service.set_back_in_service(db, vehicle_id, me)
    db.commit()
    return vehicle_out(vehicle, deletable=_deletable(db, vehicle))


@router.delete("/vehicles/{vehicle_id}", status_code=204, responses={403: {}, 404: {}, 409: {}})
def delete_vehicle(vehicle_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = ADMIN) -> None:
    service.delete_vehicle(db, vehicle_id, me)
    db.commit()


# --- Drivers -----------------------------------------------------------------------------------


@router.get("/drivers")
def list_drivers(
    plant_id: uuid.UUID | None = None,
    active: bool | None = Query(None),
    db: Session = Depends(get_db),
    _: CurrentUser = READER,
) -> list[DriverOut]:
    drivers = service.list_drivers(db, plant_id=plant_id, active=active)
    in_use = service.in_use_ids(db, drivers)
    return [driver_out(d, deletable=d.id not in in_use) for d in drivers]


@router.post("/drivers", status_code=201, responses={403: {}, 404: {}, 422: {}})
def create_driver(body: DriverIn, db: Session = Depends(get_db), me: CurrentUser = MANAGER) -> DriverOut:
    driver = service.create_driver(db, body, me)
    db.commit()
    return driver_out(driver, deletable=True)


@router.get("/drivers/{driver_id}", responses={404: {}})
def get_driver(driver_id: uuid.UUID, db: Session = Depends(get_db), _: CurrentUser = READER) -> DriverOut:
    driver = service.get_driver(db, driver_id)
    return driver_out(driver, deletable=_deletable(db, driver))


@router.patch("/drivers/{driver_id}", responses={403: {}, 404: {}, 422: {}})
def update_driver(
    driver_id: uuid.UUID, body: DriverPatch, db: Session = Depends(get_db), me: CurrentUser = MANAGER
) -> DriverOut:
    driver = service.update_driver(db, driver_id, body, me)
    db.commit()
    return driver_out(driver, deletable=_deletable(db, driver))


@router.delete("/drivers/{driver_id}", status_code=204, responses={403: {}, 404: {}, 409: {}})
def delete_driver(driver_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = ADMIN) -> None:
    service.delete_driver(db, driver_id, me)
    db.commit()
