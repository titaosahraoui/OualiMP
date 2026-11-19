import uuid
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from oualimp.money import Money, Percent
from oualimp.modules.identity.models import Role
from oualimp.modules.identity.passwords import MAX_PASSWORD_LENGTH

# Free text that people type and that ends up in tables and printed documents:
# no control characters (PostgreSQL rejects NUL; tabs/newlines/bells break layouts).
SAFE_TEXT = r"^[^\x00-\x1f\x7f]+$"
USERNAME_PATTERN = SAFE_TEXT
MAX_PLANTS_PER_USER = 100  # far above the company's Plant count; keeps queries bounded

# Text with surrounding spaces removed. Use per field; never on passwords.
Trimmed = Annotated[str, StringConstraints(strip_whitespace=True)]


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64, pattern=USERNAME_PATTERN)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class PlantOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str


class PlantAdminOut(PlantOut):
    active: bool


class PlantCreateIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    code: str = Field(max_length=32)
    name: str = Field(min_length=1, max_length=120, pattern=SAFE_TEXT)


class PlantUpdateIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=120, pattern=SAFE_TEXT)
    active: bool | None = None
    code: str | None = Field(default=None, description="Not changeable; present only to give a clear error.")


class UserOut(BaseModel):
    id: uuid.UUID
    username: str
    full_name: str
    role: Role
    active: bool
    plants: list[PlantOut]


class UserCreateIn(BaseModel):
    # No str_strip_whitespace here: it would also trim the password, which must be stored as typed.
    username: str = Field(max_length=200)  # normalised and checked by the service (username_invalid)
    full_name: Trimmed = Field(min_length=1, max_length=120, pattern=SAFE_TEXT)
    password: str = Field(max_length=10_000)  # length rules checked by the service
    role: Role
    plant_ids: list[uuid.UUID] = Field(default=[], max_length=MAX_PLANTS_PER_USER)


class UserUpdateIn(BaseModel):
    full_name: Trimmed | None = Field(default=None, min_length=1, max_length=120, pattern=SAFE_TEXT)
    role: Role | None = None
    plant_ids: list[uuid.UUID] | None = Field(default=None, max_length=MAX_PLANTS_PER_USER)
    active: bool | None = None


class PasswordResetIn(BaseModel):
    password: str = Field(max_length=10_000)


class RoleCeilingOut(BaseModel):
    role: Role
    credit_limit_max: Decimal | None  # DZD; None = unlimited (Admin)
    discount_max_pct: Decimal | None  # 0–100; None = unlimited (Admin)


class RoleCeilingIn(BaseModel):
    credit_limit_max: Money
    discount_max_pct: Percent


class MyCeilingOut(BaseModel):
    credit_limit_max: Money | None = None
    discount_max_pct: Percent | None = None


class MeOut(BaseModel):
    id: uuid.UUID
    username: str
    full_name: str
    role: Role
    plants: list[PlantOut]
