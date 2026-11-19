"""Plant administration. Raises IdentityError with stable codes; the API layer maps them to HTTP."""

import re
import uuid

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from oualimp.modules.audit import changes
from oualimp.modules.identity.auditing import audit
from oualimp.modules.identity.deps import CurrentUser
from oualimp.modules.identity.models import Plant
from oualimp.modules.identity.service import IdentityError

PLANT_CODE = re.compile(r"[A-Za-z0-9]{1,6}")


def normalize_plant_code(raw: str) -> str:
    """Validate before upper-casing: Unicode case mapping can change the text (ß → SS),
    and the code is permanent (it appears in every Delivery Note number)."""
    code = raw.strip()
    if not code.isascii() or not PLANT_CODE.fullmatch(code):
        raise IdentityError("plant_code_invalid")
    return code.upper()


def get_plant(db: Session, plant_id: uuid.UUID) -> Plant:
    plant = db.get(Plant, plant_id)
    if plant is None:
        raise HTTPException(404, "plant_not_found")
    return plant


def list_plants(db: Session) -> list[Plant]:
    return list(db.scalars(select(Plant).order_by(Plant.code)))


def create_plant(db: Session, *, code: str, name: str, actor: CurrentUser | None) -> Plant:
    code = normalize_plant_code(code)
    if db.scalar(select(Plant.id).where(Plant.code == code)) is not None:
        raise IdentityError("plant_code_taken")
    plant = Plant(code=code, name=name)
    try:
        # A concurrent insert of the same code lands here; adding inside the savepoint keeps the
        # session usable afterwards (the audit write shares it).
        with db.begin_nested():
            db.add(plant)
            db.flush()
    except IntegrityError:
        raise IdentityError("plant_code_taken") from None
    audit(db, actor, "plant.created", "plant", plant.id, {"code": plant.code, "name": plant.name})
    return plant


def _snapshot(p: Plant) -> dict[str, object]:
    return {"name": p.name, "active": p.active}


def update_plant(
    db: Session, plant_id: uuid.UUID, *, name: str | None, active: bool | None, actor: CurrentUser | None
) -> Plant:
    plant = db.get(Plant, plant_id)
    if plant is None:
        raise IdentityError("plant_not_found")
    before = _snapshot(plant)
    if name is not None:
        plant.name = name
    if active is not None:
        plant.active = active
    db.flush()
    if diff := changes(before, _snapshot(plant)):
        audit(db, actor, "plant.updated", "plant", plant.id, {"code": plant.code, "changes": diff})
    return plant
