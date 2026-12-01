import uuid
from datetime import datetime

from pydantic import BaseModel

from oualimp.modules.fleet.models import Ownership, VehicleKind
from oualimp.money import Quantity
from oualimp.text import optional_text, required_text

LessorName = required_text(2, 120)
Phone = optional_text(20)
Plate = required_text(2, 20)
Label = required_text(1, 40)
FullName = required_text(2, 80)
Reason = required_text(3, 500)


class LessorIn(BaseModel):
    name: LessorName
    phone: Phone = None


class LessorPatch(BaseModel):
    """Only the fields present in the request are changed (`model_fields_set`)."""

    name: LessorName | None = None
    phone: Phone = None
    active: bool | None = None


class LessorOut(BaseModel):
    id: uuid.UUID
    name: str
    phone: str | None
    active: bool
    deletable: bool  # nothing refers to it: an Admin may delete it (otherwise deactivate it)


class VehicleIn(BaseModel):
    kind: VehicleKind
    ownership: Ownership
    lessor_id: uuid.UUID | None = None
    plate: Plate
    label: Label
    capacity_m3: Quantity | None = None
    home_plant_id: uuid.UUID


class VehiclePatch(BaseModel):
    """Only the fields present in the request are changed; `lessor_id` and `capacity_m3` may be set to null."""

    kind: VehicleKind | None = None
    ownership: Ownership | None = None
    lessor_id: uuid.UUID | None = None
    plate: Plate | None = None
    label: Label | None = None
    capacity_m3: Quantity | None = None
    home_plant_id: uuid.UUID | None = None
    active: bool | None = None


class VehicleOut(BaseModel):
    id: uuid.UUID
    kind: VehicleKind
    ownership: Ownership
    lessor_id: uuid.UUID | None
    lessor_name: str | None
    plate: str
    label: str
    capacity_m3: Quantity | None
    home_plant_id: uuid.UUID
    home_plant_code: str
    active: bool
    out_of_service: bool
    out_of_service_since: datetime | None
    out_of_service_reason: str | None
    deletable: bool


class OutOfServiceIn(BaseModel):
    reason: Reason


class DriverIn(BaseModel):
    full_name: FullName
    phone: Phone = None
    home_plant_id: uuid.UUID
    lessor_id: uuid.UUID | None = None


class DriverPatch(BaseModel):
    full_name: FullName | None = None
    phone: Phone = None
    home_plant_id: uuid.UUID | None = None
    lessor_id: uuid.UUID | None = None
    active: bool | None = None


class DriverOut(BaseModel):
    id: uuid.UUID
    full_name: str
    phone: str | None
    home_plant_id: uuid.UUID
    home_plant_code: str
    lessor_id: uuid.UUID | None
    lessor_name: str | None
    active: bool
    deletable: bool
