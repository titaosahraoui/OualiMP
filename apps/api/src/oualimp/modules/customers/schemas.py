import re
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

from oualimp.modules.customers.models import CustomerKind
from oualimp.money import Money

CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


def _clean(value: str | None) -> str | None:
    """Trimmed (by the type) and empty -> None; control characters are refused."""
    if value is None or value == "":
        return None
    if CONTROL_CHARS.search(value):
        raise ValueError("control characters")
    return value


def _text(max_length: int):
    return Annotated[
        str | None, StringConstraints(strip_whitespace=True, max_length=max_length), AfterValidator(_clean)
    ]


Name = _text(120)
CompanyName = _text(160)
Phone = _text(40)  # normalised and checked by the service (phone_invalid)
Nif = _text(60)  # normalised and checked by the service (nif_invalid)
Rc = _text(32)


class CustomerIn(BaseModel):
    kind: CustomerKind
    name: Name = None
    company_name: CompanyName = None
    phone: Phone = None
    nif: Nif = None
    rc: Rc = None


class CustomerPatch(BaseModel):
    """Only the fields present in the request are changed (`model_fields_set`)."""

    kind: CustomerKind | None = None
    name: Name = None
    company_name: CompanyName = None
    phone: Phone = None
    nif: Nif = None
    rc: Rc = None
    active: bool | None = None


class CreditLimitIn(BaseModel):
    credit_limit: Money


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: CustomerKind
    name: str | None
    company_name: str | None
    display_name: str
    phone: str | None
    nif: str | None
    rc: str | None
    credit_limit: Money
    active: bool
    created_at: datetime
