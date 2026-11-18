"""Plant administration. Raises IdentityError with stable codes; the API layer maps them to HTTP."""

import re
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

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


def list_plants(db: Session) -> list[Plant]:
    return list(db.scalars(select(Plant).order_by(Plant.code)))


def create_plant(db: Session, *, code: str, name: str) -> Plant:
    code = normalize_plant_code(code)
    if db.scalar(select(Plant.id).where(Plant.code == code)) is not None:
        raise IdentityError("plant_code_taken")
    plant = Plant(code=code, name=name)
    db.add(plant)
    try:
        with db.begin_nested():  # a concurrent insert of the same code lands here
            db.flush()
    except IntegrityError:
        raise IdentityError("plant_code_taken") from None
    return plant


def update_plant(db: Session, plant_id: uuid.UUID, *, name: str | None, active: bool | None) -> Plant:
    plant = db.get(Plant, plant_id)
    if plant is None:
        raise IdentityError("plant_not_found")
    if name is not None:
        plant.name = name
    if active is not None:
        plant.active = active
    db.flush()
    return plant
