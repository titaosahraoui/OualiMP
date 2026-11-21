import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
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
from oualimp.modules.fleet.service import FleetError
from oualimp.modules.identity import CurrentUser, Role, require_roles

router = APIRouter(prefix="/fleet", tags=["fleet"])

STATUS = {
    "vehicle_not_found": 404,
    "driver_not_found": 404,
    "lessor_not_found": 404,
    "plant_not_found": 404,
    "plate_taken": 409,
    "already_out_of_service": 409,
    "not_out_of_service": 409,
    "lessor_name_taken": 409,
    "forbidden_role": 403,
}

READER = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.MANAGER, Role.ADMIN))
MANAGER = Depends(require_roles(Role.MANAGER, Role.ADMIN))


def http_error(e: FleetError) -> HTTPException:
    return HTTPException(STATUS.get(e.code, 422), e.code)


def lessor_out(x: Lessor) -> LessorOut:
    return LessorOut(id=x.id, name=x.name, phone=x.phone, active=x.active)


def vehicle_out(v: Vehicle) -> VehicleOut:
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
    )


def driver_out(d: Driver) -> DriverOut:
    return DriverOut(
        id=d.id,
        full_name=d.full_name,
        phone=d.phone,
        home_plant_id=d.home_plant_id,
        home_plant_code=d.home_plant.code,
        lessor_id=d.lessor_id,
        lessor_name=d.lessor.name if d.lessor else None,
        active=d.active,
    )


# --- Lessors -----------------------------------------------------------------------------------


@router.get("/lessors")
def list_lessors(db: Session = Depends(get_db), _: CurrentUser = READER) -> list[LessorOut]:
    return [lessor_out(x) for x in service.list_lessors(db)]


@router.post("/lessors", status_code=201, responses={409: {}, 422: {}})
def create_lessor(body: LessorIn, db: Session = Depends(get_db), _: CurrentUser = MANAGER) -> LessorOut:
    try:
        lessor = service.create_lessor(db, body)
    except FleetError as e:
        raise http_error(e) from None
    db.commit()
    return lessor_out(lessor)


@router.patch("/lessors/{lessor_id}", responses={404: {}, 409: {}, 422: {}})
def update_lessor(
    lessor_id: uuid.UUID, body: LessorPatch, db: Session = Depends(get_db), me: CurrentUser = MANAGER
) -> LessorOut:
    try:
        lessor = service.update_lessor(db, lessor_id, body, me)
    except FleetError as e:
        raise http_error(e) from None
    db.commit()
    return lessor_out(lessor)


# --- Vehicles ----------------------------------------------------------------------------------


@router.get("/vehicles")
def list_vehicles(
    kind: VehicleKind | None = None,
    plant_id: uuid.UUID | None = None,
    pickable: bool = False,
    db: Session = Depends(get_db),
    _: CurrentUser = READER,
) -> list[VehicleOut]:
    return [vehicle_out(v) for v in service.list_vehicles(db, kind=kind, plant_id=plant_id, pickable=pickable)]


@router.post("/vehicles", status_code=201, responses={403: {}, 404: {}, 409: {}, 422: {}})
def create_vehicle(body: VehicleIn, db: Session = Depends(get_db), me: CurrentUser = MANAGER) -> VehicleOut:
    try:
        vehicle = service.create_vehicle(db, body, me)
    except FleetError as e:
        raise http_error(e) from None
    db.commit()
    return vehicle_out(vehicle)


@router.get("/vehicles/{vehicle_id}", responses={404: {}})
def get_vehicle(vehicle_id: uuid.UUID, db: Session = Depends(get_db), _: CurrentUser = READER) -> VehicleOut:
    try:
        return vehicle_out(service.get_vehicle(db, vehicle_id))
    except FleetError as e:
        raise http_error(e) from None


@router.patch("/vehicles/{vehicle_id}", responses={403: {}, 404: {}, 409: {}, 422: {}})
def update_vehicle(
    vehicle_id: uuid.UUID, body: VehiclePatch, db: Session = Depends(get_db), me: CurrentUser = MANAGER
) -> VehicleOut:
    try:
        vehicle = service.update_vehicle(db, vehicle_id, body, me)
    except FleetError as e:
        raise http_error(e) from None
    db.commit()
    return vehicle_out(vehicle)


@router.post("/vehicles/{vehicle_id}/out-of-service", responses={403: {}, 404: {}, 409: {}, 422: {}})
def out_of_service(
    vehicle_id: uuid.UUID, body: OutOfServiceIn, db: Session = Depends(get_db), me: CurrentUser = MANAGER
) -> VehicleOut:
    try:
        vehicle = service.set_out_of_service(db, vehicle_id, body.reason, me)
    except FleetError as e:
        raise http_error(e) from None
    db.commit()
    return vehicle_out(vehicle)


@router.post("/vehicles/{vehicle_id}/back-in-service", responses={403: {}, 404: {}, 409: {}})
def back_in_service(vehicle_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = MANAGER) -> VehicleOut:
    try:
        vehicle = service.set_back_in_service(db, vehicle_id, me)
    except FleetError as e:
        raise http_error(e) from None
    db.commit()
    return vehicle_out(vehicle)


# --- Drivers -----------------------------------------------------------------------------------


@router.get("/drivers")
def list_drivers(
    plant_id: uuid.UUID | None = None,
    active: bool | None = Query(None),
    db: Session = Depends(get_db),
    _: CurrentUser = READER,
) -> list[DriverOut]:
    return [driver_out(d) for d in service.list_drivers(db, plant_id=plant_id, active=active)]


@router.post("/drivers", status_code=201, responses={403: {}, 404: {}, 422: {}})
def create_driver(body: DriverIn, db: Session = Depends(get_db), me: CurrentUser = MANAGER) -> DriverOut:
    try:
        driver = service.create_driver(db, body, me)
    except FleetError as e:
        raise http_error(e) from None
    db.commit()
    return driver_out(driver)


@router.get("/drivers/{driver_id}", responses={404: {}})
def get_driver(driver_id: uuid.UUID, db: Session = Depends(get_db), _: CurrentUser = READER) -> DriverOut:
    try:
        return driver_out(service.get_driver(db, driver_id))
    except FleetError as e:
        raise http_error(e) from None


@router.patch("/drivers/{driver_id}", responses={403: {}, 404: {}, 422: {}})
def update_driver(
    driver_id: uuid.UUID, body: DriverPatch, db: Session = Depends(get_db), me: CurrentUser = MANAGER
) -> DriverOut:
    try:
        driver = service.update_driver(db, driver_id, body, me)
    except FleetError as e:
        raise http_error(e) from None
    db.commit()
    return driver_out(driver)
