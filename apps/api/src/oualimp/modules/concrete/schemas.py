import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import AwareDatetime, BaseModel, Field

from oualimp.modules.concrete.models import OrderKind, OrderStatus, WithdrawalStatus
from oualimp.modules.customers import WalkInIn
from oualimp.money import Money, NonNegativeQuantity, Percent, Quantity
from oualimp.text import optional_text, required_text


class WithdrawalIn(BaseModel):
    quantity_m3: Quantity
    vehicle_id: uuid.UUID | None = None
    driver_id: uuid.UUID | None = None
    truck: optional_text(20) = None
    driver: optional_text(80) = None


class PaperWithdrawalIn(WithdrawalIn):
    """A paper Delivery Note written during an outage, entered afterwards with the exit time on the paper."""

    paper_number: required_text(1, 28)
    exited_at: AwareDatetime


class WithdrawalOut(BaseModel):
    id: uuid.UUID
    number: str
    order_id: uuid.UUID
    order_number: str
    quantity_m3: Quantity
    truck: str
    driver: str
    vehicle_id: uuid.UUID | None
    driver_id: uuid.UUID | None
    status: WithdrawalStatus
    created_by_name: str
    created_at: datetime
    exited_at: datetime | None
    exited_by_name: str | None
    cancelled_at: datetime | None
    cancel_reason: str | None
    paper: bool


class DeliveryNotePlantOut(BaseModel):
    code: str
    name: str


class DeliveryNoteCustomerOut(BaseModel):
    display_name: str
    phone: str | None


class DeliveryNoteProductOut(BaseModel):
    code: str
    name: str


class DeliveryNoteAdmixtureOut(BaseModel):
    name: str
    dosage: str | None


class DeliveryNoteOut(BaseModel):
    company_name: str
    number: str
    status: WithdrawalStatus
    created_at: datetime
    exited_at: datetime | None
    plant: DeliveryNotePlantOut
    order_id: uuid.UUID
    order_number: str
    customer: DeliveryNoteCustomerOut | None
    internal_recipient: str | None
    destination: str
    product: DeliveryNoteProductOut
    admixture: DeliveryNoteAdmixtureOut | None
    quantity_m3: Quantity
    truck: str
    driver: str
    collected: bool
    with_pump: bool
    created_by_name: str


class OrderIn(BaseModel):
    plant_id: uuid.UUID
    kind: OrderKind
    customer_id: uuid.UUID | None = None  # a sale needs this or `walk_in` (customer_required)
    walk_in: WalkInIn | None = None  # a sale to a Walk-in Customer, created or found by phone with the Order
    internal_recipient: optional_text(120) = None  # required for an Internal Order (internal_recipient_required)
    # With `commune_code`, `destination` is the optional site detail (120 max) and the stored destination
    # becomes "detail, Commune, Daïra, Wilaya"; without it, a free-text destination is required.
    commune_code: int | None = Field(default=None, ge=1)
    destination: optional_text(200) = None
    km: int = Field(ge=0, le=500)
    product_id: uuid.UUID
    admixture_id: uuid.UUID | None = None
    with_pump: bool
    pump_vehicle_id: uuid.UUID | None = None  # the Pump sent (pump_not_allowed unless with_pump)
    collected: bool
    quantity_m3: Quantity
    discount_pct: Percent = Decimal("0.00")


class IncreaseIn(BaseModel):
    quantity_m3: Quantity


class OrderIncreaseOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    order_number: str
    plant_code: str
    customer_name: str | None = None
    internal_recipient: str | None = None
    quantity_m3: Quantity
    new_quantity_m3: Quantity
    amount_ttc: Money | None = None
    status: str
    requested_by_name: str
    requested_at: datetime


class PendingIncreaseOut(BaseModel):
    id: uuid.UUID
    quantity_m3: Quantity
    new_quantity_m3: Quantity
    amount_ttc: Money | None = None
    requested_by_name: str
    requested_at: datetime


class CancelIn(BaseModel):
    reason: required_text(3, 500)


class DiscountIn(BaseModel):
    discount_pct: Percent


class OrderPumpIn(BaseModel):
    pump_vehicle_id: uuid.UUID | None


class QuoteOut(BaseModel):
    """All null for an Internal Order (it carries no price)."""

    unit_price_ht: Money | None
    pump_travel_ht: Money | None
    total_ht: Money | None
    vat_rate: Percent | None
    vat: Money | None
    total_ttc: Money | None


class OrderPlantOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str


class OrderProductOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str


class OrderAdmixtureOut(BaseModel):
    id: uuid.UUID
    name: str
    dosage: str | None


class OrderPricesOut(BaseModel):
    """The unit prices copied from the Price List when the Order was taken."""

    product_m3: Money
    admixture_m3: Money | None
    transport_km: Money
    pump_m3: Money
    pump_km: Money


class OrderOut(BaseModel):
    id: uuid.UUID
    number: str
    plant: OrderPlantOut
    kind: OrderKind
    customer_id: uuid.UUID | None
    customer_name: str | None
    customer_occasional: bool = False  # a Walk-in Customer
    customer_returning: bool = False  # a Walk-in Customer with at least 2 sale Orders: suggest registering them
    internal_recipient: str | None
    commune_code: int | None = None
    destination: str
    km: int
    product: OrderProductOut
    admixture: OrderAdmixtureOut | None
    with_pump: bool
    pump_vehicle_id: uuid.UUID | None
    pump_label: str | None
    collected: bool
    quantity_m3: Quantity
    withdrawn_m3: NonNegativeQuantity
    exited_m3: NonNegativeQuantity
    remaining_m3: NonNegativeQuantity
    prices: OrderPricesOut | None
    unit_price_ht: Money | None
    pump_travel_ht: Money | None
    discount_pct: Percent
    total_ht: Money | None
    vat_rate: Percent | None
    vat: Money | None
    total_ttc: Money | None
    status: OrderStatus
    pending_increase: PendingIncreaseOut | None = None
    created_by_name: str
    created_at: datetime
    confirmed_by_name: str | None
    confirmed_at: datetime | None
    cancel_reason: str | None


class ReduceIn(BaseModel):
    new_quantity_m3: Quantity
    reason: required_text(3, 500)


class CloseEarlyIn(BaseModel):
    reason: required_text(3, 500)


class AdjustmentIn(BaseModel):
    quantity_returned_m3: NonNegativeQuantity = Field(default=Decimal("0.00"))
    credit_amount: Money = Field(default=Decimal("0.00"))
    reason: required_text(3, 500)


class AdjustmentOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    withdrawal_id: uuid.UUID
    quantity_returned_m3: NonNegativeQuantity
    credit_amount: Money
    reason: str
    manager_id: uuid.UUID
    manager_name: str
    created_at: datetime
