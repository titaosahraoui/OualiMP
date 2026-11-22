import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from oualimp.modules.accounts.models import EntryKind
from oualimp.money import SignedMoney


class EntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    seq: int
    at: datetime
    kind: EntryKind
    amount: SignedMoney
    balance_after: SignedMoney
    label: str | None
    # The document behind the line ("order", "deposit", "adjustment"), so the statement can link to it.
    ref_type: str | None
    ref_id: uuid.UUID | None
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
