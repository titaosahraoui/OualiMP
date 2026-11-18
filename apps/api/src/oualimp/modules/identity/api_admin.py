"""Admin-only endpoints of the identity module (Plants now; users and ceilings in later issues)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.identity import plants
from oualimp.modules.identity.deps import require_roles
from oualimp.modules.identity.models import Plant, Role
from oualimp.modules.identity.schemas import PlantAdminOut, PlantCreateIn, PlantUpdateIn
from oualimp.modules.identity.service import IdentityError

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_roles(Role.ADMIN))])

STATUS = {"plant_not_found": 404, "plant_code_taken": 409}


def http_error(e: IdentityError) -> HTTPException:
    return HTTPException(STATUS.get(e.code, 422), e.code)


def plant_out(p: Plant) -> PlantAdminOut:
    return PlantAdminOut(id=p.id, code=p.code, name=p.name, active=p.active)


@router.get("/plants")
def list_plants(db: Session = Depends(get_db)) -> list[PlantAdminOut]:
    return [plant_out(p) for p in plants.list_plants(db)]


@router.post("/plants", status_code=201, responses={409: {}, 422: {}})
def create_plant(body: PlantCreateIn, db: Session = Depends(get_db)) -> PlantAdminOut:
    try:
        plant = plants.create_plant(db, code=body.code, name=body.name)
    except IdentityError as e:
        raise http_error(e) from None
    db.commit()
    return plant_out(plant)


@router.patch("/plants/{plant_id}", responses={404: {}, 422: {}})
def update_plant(plant_id: uuid.UUID, body: PlantUpdateIn, db: Session = Depends(get_db)) -> PlantAdminOut:
    if body.code is not None:
        raise HTTPException(422, "plant_code_immutable")
    try:
        plant = plants.update_plant(db, plant_id, name=body.name, active=body.active)
    except IdentityError as e:
        raise http_error(e) from None
    db.commit()
    return plant_out(plant)
