import uuid

from pydantic import BaseModel, ConfigDict, Field

from oualimp.modules.identity.models import Role
from oualimp.modules.identity.passwords import MAX_PASSWORD_LENGTH

# No control characters (PostgreSQL rejects NUL; none belong in a username).
USERNAME_PATTERN = r"^[^\x00-\x1f\x7f]+$"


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
    name: str = Field(min_length=1, max_length=120)


class PlantUpdateIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=120)
    active: bool | None = None
    code: str | None = Field(default=None, description="Not changeable; present only to give a clear error.")


class MeOut(BaseModel):
    id: uuid.UUID
    username: str
    full_name: str
    role: Role
    plants: list[PlantOut]
