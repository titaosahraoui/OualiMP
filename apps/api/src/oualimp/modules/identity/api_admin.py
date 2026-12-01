"""Admin-only endpoints of the identity module (Plants now; users and ceilings in later issues)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.identity import ceilings, plants, users
from oualimp.modules.identity.deps import CurrentUser, get_current_user, require_roles
from oualimp.modules.identity.models import Plant, Role, User
from oualimp.modules.identity.schemas import (
    PasswordResetIn,
    PlantAdminOut,
    PlantCreateIn,
    PlantOut,
    PlantUpdateIn,
    RoleCeilingIn,
    RoleCeilingOut,
    UserCreateIn,
    UserOut,
    UserUpdateIn,
)

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_roles(Role.ADMIN))])


def plant_out(p: Plant) -> PlantAdminOut:
    return PlantAdminOut(id=p.id, code=p.code, name=p.name, active=p.active)


@router.get("/plants")
def list_plants(db: Session = Depends(get_db)) -> list[PlantAdminOut]:
    return [plant_out(p) for p in plants.list_plants(db)]


@router.post("/plants", status_code=201, responses={409: {}, 422: {}})
def create_plant(
    body: PlantCreateIn, db: Session = Depends(get_db), me: CurrentUser = Depends(get_current_user)
) -> PlantAdminOut:
    plant = plants.create_plant(db, code=body.code, name=body.name, actor=me)
    db.commit()
    return plant_out(plant)


@router.patch("/plants/{plant_id}", responses={404: {}, 422: {}})
def update_plant(
    plant_id: uuid.UUID,
    body: PlantUpdateIn,
    db: Session = Depends(get_db),
    me: CurrentUser = Depends(get_current_user),
) -> PlantAdminOut:
    if body.code is not None:
        raise HTTPException(422, "plant_code_immutable")
    plant = plants.update_plant(db, plant_id, name=body.name, active=body.active, actor=me)
    db.commit()
    return plant_out(plant)


def user_out(u: User, deletable: bool) -> UserOut:
    return UserOut(
        id=u.id,
        username=u.username,
        full_name=u.full_name,
        role=u.role,
        active=u.active,
        plants=[PlantOut(id=p.id, code=p.code, name=p.name) for p in u.plants],
        deletable=deletable,
    )


def _undeletable(db: Session, listed: list[User], me: CurrentUser) -> set[uuid.UUID]:
    """Accounts that acted on record, plus your own: nobody deletes their own account."""
    return users.in_use_ids(db, listed) | {me.id}


@router.get("/users")
def list_users(db: Session = Depends(get_db), me: CurrentUser = Depends(get_current_user)) -> list[UserOut]:
    listed = users.list_users(db)
    kept = _undeletable(db, listed, me)
    return [user_out(u, deletable=u.id not in kept) for u in listed]


@router.post("/users", status_code=201, responses={409: {}, 422: {}})
def create_user(
    body: UserCreateIn, db: Session = Depends(get_db), me: CurrentUser = Depends(get_current_user)
) -> UserOut:
    user = users.create_user(
        db,
        username=body.username,
        full_name=body.full_name,
        password=body.password,
        role=body.role,
        plant_ids=body.plant_ids,
        actor=me,
    )
    db.commit()
    return user_out(user, deletable=True)


@router.patch("/users/{user_id}", responses={404: {}, 409: {}, 422: {}})
def update_user(
    user_id: uuid.UUID,
    body: UserUpdateIn,
    db: Session = Depends(get_db),
    me: CurrentUser = Depends(get_current_user),
) -> UserOut:
    user = users.update_user(
        db, user_id, full_name=body.full_name, role=body.role, plant_ids=body.plant_ids, active=body.active, actor=me
    )
    db.commit()
    return user_out(user, deletable=user.id not in _undeletable(db, [user], me))


@router.delete("/users/{user_id}", status_code=204, responses={404: {}, 409: {}})
def delete_user(user_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = Depends(get_current_user)) -> None:
    users.delete_user(db, user_id, actor=me)
    db.commit()


@router.post("/users/{user_id}/reset-password", status_code=204, responses={404: {}, 422: {}})
def reset_password(
    user_id: uuid.UUID,
    body: PasswordResetIn,
    db: Session = Depends(get_db),
    me: CurrentUser = Depends(get_current_user),
) -> None:
    users.reset_password(db, user_id, body.password, actor=me)
    db.commit()


def ceiling_out(c) -> RoleCeilingOut:
    return RoleCeilingOut(role=c.role, discount_max_pct=c.discount_max_pct)


@router.get("/role-ceilings")
def list_role_ceilings(db: Session = Depends(get_db)) -> list[RoleCeilingOut]:
    return [ceiling_out(c) for c in ceilings.list_ceilings(db)]


@router.put("/role-ceilings/{role}", responses={422: {}})
def update_role_ceiling(
    role: Role, body: RoleCeilingIn, db: Session = Depends(get_db), me: CurrentUser = Depends(get_current_user)
) -> RoleCeilingOut:
    ceiling = ceilings.update_ceiling(db, role, discount_max_pct=body.discount_max_pct, actor=me)
    db.commit()
    return ceiling_out(ceiling)
