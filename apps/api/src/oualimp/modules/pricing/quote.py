"""The pure pricing formula (overview section 6). Decimal only, never float."""

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from oualimp.money import round_cents

VAT_RATE = Decimal("19.00")


@dataclass(frozen=True)
class Prices:
    """The unit prices in force for one Product (+ optional Admixture) at one Plant."""

    price_list_id: UUID
    product_m3: Decimal
    admixture_m3: Decimal | None
    transport_km: Decimal
    pump_m3: Decimal
    pump_km: Decimal


@dataclass(frozen=True)
class Quote:
    unit_price_ht: Decimal
    pump_travel_ht: Decimal
    total_ht: Decimal
    vat_rate: Decimal
    vat: Decimal
    total_ttc: Decimal


def quote(
    prices: Prices,
    *,
    km: int,
    collected: bool,
    with_pump: bool,
    quantity_m3: Decimal,
    discount_pct: Decimal,
) -> Quote:
    unit = prices.product_m3
    if not collected:
        unit += km * prices.transport_km
    if prices.admixture_m3 is not None:
        unit += prices.admixture_m3
    if with_pump:
        unit += prices.pump_m3
    pump_travel = km * prices.pump_km if with_pump else Decimal(0)
    total_ht = round_cents((unit * quantity_m3 + pump_travel) * (100 - discount_pct) / 100)
    vat = round_cents(total_ht * VAT_RATE / 100)
    return Quote(
        unit_price_ht=round_cents(unit),
        pump_travel_ht=round_cents(pump_travel),
        total_ht=total_ht,
        vat_rate=VAT_RATE,
        vat=vat,
        total_ttc=total_ht + vat,
    )
