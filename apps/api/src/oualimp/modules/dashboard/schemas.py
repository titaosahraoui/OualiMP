import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, PlainSerializer

from oualimp.modules.cashdesk import DepositMethod
from oualimp.modules.fleet import Ownership
from oualimp.money import SignedMoney, to_str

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


class DebtRow(BaseModel):
    customer_id: uuid.UUID
    name: str
    debt: Total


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
    used: bool  # consumed by the Order's confirmation
    expired: bool  # expired unused when Overrides became Admin-only (granted by a Manager before)
    voided: bool  # dropped unused: its Order was cancelled or closed, or its increase cancelled


class DayRow(BaseModel):
    day: date
    delivered_m3: Total
    loads: int
    sales_ttc: Total
    deposits_total: Total
    cash_collected: Total


class DashboardOut(BaseModel):
    """Admin dashboard. Period figures cover Algiers days from_day..to_day (inclusive);
    debt, largest_debts and the three pending counts are as of now."""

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
    largest_debts: list[DebtRow]  # the Customers in Debt, largest first, at most 20
    awaiting_payment: int
    pending_increases: int
    unexited_withdrawals: int
    closing_differences: list[ClosingRow]
    overrides: list[OverrideRow]
    days: list[DayRow]


class VehicleFigure(BaseModel):
    vehicle_id: uuid.UUID
    label: str
    plate: str
    ownership: Ownership
    lessor_name: str | None
    loads: int
    m3: Total
    est_km: Total
    days_used: int


class DriverFigure(BaseModel):
    driver_id: uuid.UUID
    full_name: str
    lessor_name: str | None
    loads: int
    m3: Total
    est_km: Total


class PumpFigure(BaseModel):
    vehicle_id: uuid.UUID
    label: str
    plate: str
    ownership: Ownership
    lessor_name: str | None
    orders: int
    m3: Total


class LessorFigure(BaseModel):
    lessor_id: uuid.UUID
    name: str
    truck_loads: int
    truck_m3: Total
    truck_est_km: Total
    pump_orders: int
    pump_m3: Total


class FleetTotals(BaseModel):
    owned_loads: int
    rented_loads: int
    owned_m3: Total
    rented_m3: Total


class FleetFiguresOut(BaseModel):
    """Fleet figures over exited Withdrawals in the Algiers days from..to that name a Vehicle.
    Estimated km = 2 x the Order km per load. Lists are sorted by m3, largest first."""

    trucks: list[VehicleFigure]
    drivers: list[DriverFigure]
    pumps: list[PumpFigure]
    lessors: list[LessorFigure]
    totals: FleetTotals
