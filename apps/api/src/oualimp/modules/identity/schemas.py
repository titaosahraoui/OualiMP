import uuid

from pydantic import BaseModel, Field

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


class MeOut(BaseModel):
    id: uuid.UUID
    username: str
    full_name: str
    role: Role
    plants: list[PlantOut]
