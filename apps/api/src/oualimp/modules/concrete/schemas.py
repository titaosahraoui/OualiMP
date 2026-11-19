import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from oualimp.modules.concrete.models import OrderKind, OrderStatus
from oualimp.money import Money, Percent, Quantity
from oualimp.text import optional_text, required_text


class OrderIn(BaseModel):
    plant_id: uuid.UUID
    kind: OrderKind
    customer_id: uuid.UUID | None = None  # required for a sale (customer_required)
    internal_recipient: optional_text(120) = None  # required for an Internal Order (internal_recipient_required)
    destination: required_text(1, 200)
    km: int = Field(ge=0, le=500)
    product_id: uuid.UUID
    admixture_id: uuid.UUID | None = None
    with_pump: bool
    collected: bool
    quantity_m3: Quantity
    discount_pct: Percent = Decimal("0.00")


class CancelIn(BaseModel):
    reason: required_text(3, 500)


class DiscountIn(BaseModel):
    discount_pct: Percent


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
    internal_recipient: str | None
    destination: str
    km: int
    product: OrderProductOut
    admixture: OrderAdmixtureOut | None
    with_pump: bool
    collected: bool
    quantity_m3: Quantity
    prices: OrderPricesOut | None
    unit_price_ht: Money | None
    pump_travel_ht: Money | None
    discount_pct: Percent
    total_ht: Money | None
    vat_rate: Percent | None
    vat: Money | None
    total_ttc: Money | None
    status: OrderStatus
    created_by_name: str
    created_at: datetime
    confirmed_by_name: str | None
    confirmed_at: datetime | None
    cancel_reason: str | None
