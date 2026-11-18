from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

from oualimp.modules.pricing import Prices, quote

P = Prices(
    price_list_id=uuid4(),
    product_m3=Decimal("9000.00"),
    admixture_m3=Decimal("800.00"),
    transport_km=Decimal("50.00"),
    pump_m3=Decimal("1500.00"),
    pump_km=Decimal("100.00"),
)


def test_quote_rounds_half_up():
    q = quote(
        P,
        km=12,
        collected=False,
        with_pump=True,
        quantity_m3=Decimal("10.5"),
        discount_pct=Decimal("5"),
    )
    assert (q.unit_price_ht, q.pump_travel_ht, q.total_ht, q.vat, q.total_ttc) == (
        Decimal("11900.00"),
        Decimal("1200.00"),
        Decimal("119842.50"),
        Decimal("22770.08"),
        Decimal("142612.58"),
    )
    assert q.vat_rate == Decimal("19.00")


def test_collected_has_no_transport_and_no_pump_travel_without_pump():
    q = quote(
        P,
        km=0,
        collected=True,
        with_pump=False,
        quantity_m3=Decimal("2"),
        discount_pct=Decimal("0"),
    )
    assert (q.unit_price_ht, q.pump_travel_ht, q.total_ttc) == (
        Decimal("9800.00"),
        Decimal("0.00"),
        Decimal("23324.00"),
    )


def test_no_admixture():
    q = quote(
        replace(P, admixture_m3=None),
        km=10,
        collected=False,
        with_pump=False,
        quantity_m3=Decimal("1"),
        discount_pct=Decimal("0"),
    )
    assert q.unit_price_ht == Decimal("9500.00")
