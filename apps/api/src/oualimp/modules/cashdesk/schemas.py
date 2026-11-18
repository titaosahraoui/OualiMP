import uuid
from datetime import date, datetime

from pydantic import BaseModel

from oualimp.modules.cashdesk.models import DepositMethod
from oualimp.money import Money, PositiveMoney, SignedMoney
from oualimp.text import optional_text, required_text


class DepositIn(BaseModel):
    customer_id: uuid.UUID
    method: DepositMethod
    amount: PositiveMoney
    reference: optional_text(40) = None
    bank: optional_text(80) = None
    note: optional_text(500) = None


class CancelIn(BaseModel):
    reason: required_text(3, 500)


class DepositOut(BaseModel):
    id: uuid.UUID
    number: str
    at: datetime
    customer_id: uuid.UUID
    customer_name: str
    method: DepositMethod
    amount: Money
    reference: str | None
    bank: str | None
    note: str | None
    cashier_name: str
    cancelled_at: datetime | None
    cancel_reason: str | None
    # The Customer's balance right after the action; only set on the responses of record and cancel.
    balance_after: str | None = None


class ReceiptCustomer(BaseModel):
    display_name: str
    phone: str | None
    nif: str | None


class ReceiptOut(BaseModel):
    company_name: str
    number: str
    at: datetime
    customer: ReceiptCustomer
    method: DepositMethod
    amount: Money
    reference: str | None
    bank: str | None
    cashier_name: str
    cancelled_at: datetime | None


class ClosingIn(BaseModel):
    day: date | None = None  # default: today in Africa/Algiers
    counted_cash: Money
    note: optional_text(500) = None


class ClosingOut(BaseModel):
    id: uuid.UUID
    day: date
    cashier_name: str
    expected_cash: Money
    counted_cash: Money
    difference: SignedMoney
    note: str | None
    at: datetime


class ClosingPreviewOut(BaseModel):
    day: date
    expected_cash: Money
    cash_deposit_count: int
    closed: ClosingOut | None
