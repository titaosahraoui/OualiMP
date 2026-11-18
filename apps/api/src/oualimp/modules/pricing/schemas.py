import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from oualimp.text import optional_text, required_text

Name = required_text(1, 120)
Dosage = optional_text(60)


class ProductIn(BaseModel):
    code: str = Field(max_length=40)  # trimmed, upper-cased and checked by the service (product_code_invalid)
    name: Name


class ProductPatch(BaseModel):
    name: Name | None = None
    active: bool | None = None


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    active: bool
    created_at: datetime


class AdmixtureIn(BaseModel):
    name: Name
    dosage: Dosage = None


class AdmixturePatch(BaseModel):
    name: Name | None = None
    dosage: Dosage = None
    active: bool | None = None


class AdmixtureOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    dosage: str | None
    active: bool
    created_at: datetime
