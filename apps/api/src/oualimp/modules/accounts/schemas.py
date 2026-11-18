import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, PlainSerializer

from oualimp.modules.accounts.models import EntryKind
from oualimp.money import to_str

# Ledger amounts are signed, so they cannot use `Money` (which is non-negative).
SignedMoney = Annotated[Decimal, PlainSerializer(to_str, return_type=str)]


class EntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    seq: int
    at: datetime
    kind: EntryKind
    amount: SignedMoney
    balance_after: SignedMoney
    label: str | None
    note: str | None
    actor_name: str | None


class AccountOut(BaseModel):
    customer_id: uuid.UUID
    balance: SignedMoney
    debt: SignedMoney
    credit_limit: SignedMoney
    available_credit: SignedMoney
    entries: list[EntryOut]
    next_before: int | None
