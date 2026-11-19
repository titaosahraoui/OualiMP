import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, PlainSerializer

from oualimp.modules.cashdesk import DepositMethod
from oualimp.money import Money, SignedMoney, to_str

# Sums over a period can pass any column limit (e.g. > 9 999.99 m³ in a month): no upper bound.
Total = Annotated[Decimal, PlainSerializer(to_str, return_type=str)]


class MethodRow(BaseModel):
    method: DepositMethod
    count: int
    amount: Total


class PlantRow(BaseModel):
    plant_id: uuid.UUID
    code: str
    name: str
    delivered_m3: Total
    loads: int
    orders_confirmed: int
    sales_ttc: Total


class OverLimitRow(BaseModel):
    customer_id: uuid.UUID
    name: str
    debt: Total
    credit_limit: Money


class ClosingRow(BaseModel):
    day: date
    cashier_name: str
    difference: SignedMoney


class OverrideRow(BaseModel):
    order_id: uuid.UUID
    order_number: str
    customer_name: str
    approved_by_name: str
    reason: str
    created_at: datetime
    used: bool


class DayRow(BaseModel):
    day: date
    delivered_m3: Total
    loads: int
    sales_ttc: Total
    deposits_total: Total
    cash_collected: Total


class DashboardOut(BaseModel):
    """Admin dashboard. Period figures cover Algiers days from_day..to_day (inclusive);
    debt, over_limit and the three pending counts are as of now."""

    from_day: date
    to_day: date
    delivered_m3: Total
    loads: int
    sales_ttc: Total
    credits_ttc: Total
    deposits_total: Total
    cash_collected: Total
    deposits_by_method: list[MethodRow]
    plants: list[PlantRow]
    total_debt: Total
    customers_in_debt: int
    over_limit: list[OverLimitRow]  # the largest debts first, at most 20
    over_limit_count: int  # every Customer over its Credit Limit, even beyond the 20 listed
    awaiting_confirmation: int
    pending_increases: int
    unexited_withdrawals: int
    closing_differences: list[ClosingRow]
    overrides: list[OverrideRow]
    days: list[DayRow]
