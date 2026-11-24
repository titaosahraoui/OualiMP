import uuid
from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel

from oualimp.modules.cashdesk.models import DepositMethod, OrderPaymentMethod
from oualimp.modules.concrete import OrderKind, OrderStatus
from oualimp.money import Money, PositiveMoney, SignedMoney
from oualimp.text import optional_text, required_text


class TopUpMethod(StrEnum):
    """What a new Account Top-up accepts (ADR 0004). Past Deposits keep their method (`DepositMethod`)."""

    CASH = DepositMethod.CASH.value
    CHEQUE = DepositMethod.CHEQUE.value


class DepositIn(BaseModel):
    customer_id: uuid.UUID
    method: TopUpMethod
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


class OverrideIn(BaseModel):
    reason: required_text(3, 500)


class OverrideOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    approved_by_name: str
    reason: str
    created_at: datetime
    used_at: datetime | None
    debt_after: Money | None


class PaymentPreviewOut(BaseModel):
    order_id: uuid.UUID
    number: str
    customer_id: uuid.UUID
    customer_name: str
    total_ttc: Money
    paid: Money
    left_to_pay: Money
    balance: SignedMoney
    available_balance: Money  # what an Account Debit may take now
    credit_limit: Money
    balance_after: SignedMoney
    within_limit: bool
    override: OverrideOut | None  # the Order's unused Override, if one was granted


class ConfirmationOut(BaseModel):
    order_id: uuid.UUID
    number: str
    status: OrderStatus
    total_ttc: Money
    balance_after: SignedMoney | None  # None for an Internal Order: no Customer Account
    override_used: bool


class OrderPaymentIn(BaseModel):
    method: OrderPaymentMethod
    amount: Money  # > 0, except 0 with the Internal method (checked by the service)
    reference: optional_text(40) = None
    bank: optional_text(80) = None


class OrderPaymentOut(BaseModel):
    id: uuid.UUID
    number: str
    at: datetime
    order_id: uuid.UUID
    increase_id: uuid.UUID | None
    order_number: str
    customer_id: uuid.UUID | None  # None for an Internal payment
    customer_name: str  # the Customer, or the Internal Order's recipient
    method: OrderPaymentMethod
    amount: Money
    charge_ttc: Money
    left_after: Money
    reference: str | None
    bank: str | None
    cashier_name: str
    cancelled_at: datetime | None


class OrderPaymentResultOut(BaseModel):
    payment: OrderPaymentOut
    # Set when this payment left nothing to pay and confirmed the Order (or applied the increase).
    confirmation: ConfirmationOut | None


class OrderPaymentReceiptOut(BaseModel):
    company_name: str
    number: str
    at: datetime
    customer: ReceiptCustomer
    order_number: str
    is_increase: bool
    charge_ttc: Money
    method: OrderPaymentMethod
    amount: Money
    left_after: Money
    reference: str | None
    bank: str | None
    cashier_name: str
    cancelled_at: datetime | None


class QueueItemOut(BaseModel):
    order_id: uuid.UUID
    increase_id: uuid.UUID | None
    number: str
    kind: OrderKind
    plant_name: str
    customer_id: uuid.UUID | None  # None for an Internal Order
    customer_name: str  # the Customer, or the Internal Order's recipient
    since: datetime
    total_ttc: Money
    paid: Money
    left_to_pay: Money
