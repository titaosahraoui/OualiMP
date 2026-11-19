import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from oualimp.modules.customers.models import CustomerKind
from oualimp.money import Money
from oualimp.text import optional_text

Name = optional_text(120)
CompanyName = optional_text(160)
Phone = optional_text(40)  # normalised and checked by the service (phone_invalid)
Nif = optional_text(60)  # normalised and checked by the service (nif_invalid)
Rc = optional_text(32)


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
    legacy_number: str | None
    credit_limit: Money
    active: bool
    created_at: datetime
