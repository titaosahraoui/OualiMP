import uuid
from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel

from oualimp.modules.cashdesk.models import (
    DepositMethod,
    OrderPaymentMethod,
    OverrideRequestStatus,
    RefundDecisionStatus,
    RefundSource,
)
from oualimp.modules.concrete import OrderKind, OrderStatus
from oualimp.money import Money, NonNegativeQuantity, PositiveMoney, SignedMoney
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
    expected_cash: SignedMoney  # cash_top_ups + cash_order_payments - cash_refunds
    cash_top_ups: Money
    cash_order_payments: Money
    cash_refunds: Money
    cheque_count: int
    cheque_total: Money
    counted_cash: Money
    difference: SignedMoney
    note: str | None
    at: datetime


class ClosingPreviewOut(BaseModel):
    day: date
    expected_cash: SignedMoney  # cash_top_ups + cash_order_payments - cash_refunds
    cash_top_ups: Money
    cash_top_up_count: int
    cash_order_payments: Money
    cash_order_payment_count: int
    cash_refunds: Money  # cash Refunds paid out
    cash_refund_count: int
    cheque_total: Money  # cheque Top-ups and Order Payments, listed apart for the bank
    cheque_count: int
    closed: ClosingOut | None


class OverrideIn(BaseModel):
    reason: required_text(3, 500)


class OverrideOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    approved_by_name: str
    reason: str
    remainder: Money | None  # what is left to pay it covers; None on Overrides granted before requests
    created_at: datetime
    used_at: datetime | None
    debt_after: Money | None


class OverrideRequestOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    increase_id: uuid.UUID | None
    order_number: str
    customer_id: uuid.UUID
    customer_name: str
    total_ttc: Money
    paid: Money
    remainder: Money
    status: OverrideRequestStatus
    requested_by_name: str
    requested_at: datetime
    decided_by_name: str | None
    decided_at: datetime | None
    decision_reason: str | None


class InboxItemOut(OverrideRequestOut):
    balance: SignedMoney  # the Customer's balance now
    debt: Money  # the Customer's existing Debt now (0 when the balance is not negative)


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
    balance_after: SignedMoney
    covered: bool  # confirmable without an Override: fully paid by Order Payments
    override: OverrideOut | None  # the Order's unused Override, if one was granted
    override_request: OverrideRequestOut | None  # the Order's pending Override request, if any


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
    cancel_reason: str | None


class OrderPaymentResultOut(BaseModel):
    payment: OrderPaymentOut
    # Set when this payment left nothing to pay and confirmed the Order (or applied the increase).
    confirmation: ConfirmationOut | None


class OrderSheetOut(BaseModel):
    """What the printed Order sheet needs beyond the Order and its Withdrawals. Amounts are None for an
    Internal Order (no price, no Customer Account)."""

    company_name: str
    customer: ReceiptCustomer | None  # None for an Internal Order
    concrete_ht: Money | None  # Unit Price HT x quantity, before the discount
    discount_ht: Money | None  # concrete_ht + pump travel - total HT: the lines add up to the total exactly
    paid: Money | None  # the Order Payments counted toward the Order (applied increases included)
    # What of `paid` went back to the Customer (credit or Refund Decision): all of it for a cancelled
    # Order, the excess over the total after a reduction or an early close.
    returned: Money | None
    left_to_pay: Money | None  # 0 once the Order is closed (cancelled or closed early)
    left_to_deliver_m3: NonNegativeQuantity  # not yet out of the gate; 0 once the Order is closed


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


class RefundDecisionOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    order_number: str
    customer_id: uuid.UUID
    customer_name: str
    source: RefundSource
    amount: Money
    reason: str
    status: RefundDecisionStatus
    created_by_name: str
    created_at: datetime
    decided_by_name: str | None
    decided_at: datetime | None
    cash_refund_allowed: bool  # False while a cash Refund would leave the Customer in Debt


class RefundOut(BaseModel):
    id: uuid.UUID
    decision_id: uuid.UUID
    order_id: uuid.UUID
    order_number: str
    customer_id: uuid.UUID
    customer_name: str
    source: RefundSource
    reason: str
    amount: Money
    number: str | None
    cashier_name: str | None
    paid_at: datetime | None
    created_at: datetime


class RefundReceiptOut(BaseModel):
    company_name: str
    number: str
    at: datetime
    customer: ReceiptCustomer
    order_number: str
    source: RefundSource
    reason: str
    amount: Money
    cashier_name: str
