import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from concrete.helpers import confirmed_order, make_order, priced_plant
from sqlalchemy import select

from oualimp.config import get_settings
from oualimp.modules.accounts import EntryKind, post_entry
from oualimp.modules.cashdesk import Deposit, DepositMethod
from oualimp.modules.customers import Customer, CustomerKind
from oualimp.modules.dashboard import DashboardOut
from oualimp.modules.identity import Plant


@pytest.fixture(autouse=True)
def long_sessions(monkeypatch):
    monkeypatch.setattr(get_settings(), "session_idle_minutes", 10_000)  # the clock jumps across days here


def exit_load(agent_client, guard_client, order_id: str, qty: str) -> dict:
    w = agent_client.post(
        f"/api/orders/{order_id}/withdrawals", json={"quantity_m3": qty, "truck": "T1", "driver": "D1"}
    ).json()
    assert guard_client.post("/api/gate/exits", json={"number": w["number"]}).status_code == 200
    return w


def dash(admin_client, **params) -> dict:
    r = admin_client.get("/api/dashboard", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_today_figures(admin_client, agent_client, cashier_client, guard_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)  # sale 23324.00, paid by a cash deposit of 23324.00
    exit_load(agent_client, guard_client, o["id"], "1.50")
    agent_client.post(f"/api/orders/{o['id']}/withdrawals", json={"quantity_m3": "0.50", "truck": "T2", "driver": "D2"})
    d = dash(admin_client)
    assert (d["from_day"], d["to_day"]) == ("2026-11-18", "2026-11-18")
    assert (d["delivered_m3"], d["loads"], d["sales_ttc"], d["credits_ttc"]) == ("1.50", 1, "23324.00", "0.00")
    assert (d["deposits_total"], d["cash_collected"]) == ("23324.00", "23324.00")
    assert [m["method"] for m in d["deposits_by_method"]] == ["cash", "cheque"]
    cash = next(m for m in d["deposits_by_method"] if m["method"] == "cash")
    assert (cash["count"], cash["amount"]) == (1, "23324.00")
    p1 = next(p for p in d["plants"] if p["code"] == "P1")
    assert (p1["delivered_m3"], p1["loads"], p1["orders_confirmed"], p1["sales_ttc"]) == ("1.50", 1, 1, "23324.00")
    assert (d["unexited_withdrawals"], d["awaiting_payment"], d["pending_increases"]) == (1, 0, 0)
    assert [r["day"] for r in d["days"]] == ["2026-11-18"]


def test_algiers_day_boundary(admin_client, agent_client, cashier_client, guard_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    freezer.move_to("2026-11-18T23:30:00Z")  # Algiers 2026-11-19 00:30
    exit_load(agent_client, guard_client, o["id"], "1.00")
    assert dash(admin_client, **{"from": "2026-11-18", "to": "2026-11-18"})["delivered_m3"] == "0.00"
    assert dash(admin_client, **{"from": "2026-11-19", "to": "2026-11-19"})["delivered_m3"] == "1.00"
    two = dash(admin_client, **{"from": "2026-11-18", "to": "2026-11-19"})
    assert [(r["day"], r["delivered_m3"]) for r in two["days"]] == [("2026-11-18", "0.00"), ("2026-11-19", "1.00")]


def test_days_cover_the_period(admin_client, agent_client, cashier_client, guard_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    exit_load(agent_client, guard_client, o["id"], "2.00")
    d = dash(admin_client, **{"from": "2026-11-16", "to": "2026-11-18"})
    assert [r["day"] for r in d["days"]] == ["2026-11-16", "2026-11-17", "2026-11-18"]
    zero = {"delivered_m3": "0.00", "loads": 0, "sales_ttc": "0.00", "deposits_total": "0.00", "cash_collected": "0.00"}
    assert d["days"][0] == {"day": "2026-11-16", **zero}
    assert d["days"][1] == {"day": "2026-11-17", **zero}
    assert d["days"][2] == {
        "day": "2026-11-18",
        "delivered_m3": "2.00",
        "loads": 1,
        "sales_ttc": "23324.00",
        "deposits_total": "23324.00",
        "cash_collected": "23324.00",
    }


def test_excluded_things(
    admin_client, agent_client, cashier_client, guard_client, manager_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)  # 23324.00 for 2.00 m³
    exit_load(agent_client, guard_client, o["id"], "1.00")
    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals", json={"quantity_m3": "0.50", "truck": "T2", "driver": "D2"}
    ).json()
    agent_client.post(f"/api/withdrawals/{w['id']}/cancel", json={"reason": "Panne"})
    dep = cashier_client.post(
        "/api/deposits",
        json={
            "customer_id": str(customer.id),
            "method": "cheque",
            "amount": "500.00",
            "reference": "CHQ1",
            "bank": "BNA",
        },
    ).json()
    assert cashier_client.post(f"/api/deposits/{dep['id']}/cancel", json={"reason": "Erreur"}).status_code == 200
    assert (
        manager_client.post(f"/api/orders/{o['id']}/close", json={"reason": "Fin"}).status_code == 200
    )  # holds 11662.00
    (dec,) = admin_client.get("/api/refund-decisions").json()
    assert admin_client.post(f"/api/refund-decisions/{dec['id']}/credit").status_code == 200
    d = dash(admin_client)
    assert (d["delivered_m3"], d["loads"], d["unexited_withdrawals"]) == ("1.00", 1, 0)
    assert (d["sales_ttc"], d["credits_ttc"]) == ("23324.00", "11662.00")
    assert d["deposits_total"] == "23324.00"
    cheque = next(m for m in d["deposits_by_method"] if m["method"] == "cheque")
    assert (cheque["count"], cheque["amount"]) == (0, "0.00")


def test_internal_order_delivers_without_sales(admin_client, agent_client, cashier_client, guard_client, db, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    plant, b25, _ = priced_plant(db)
    body = {
        "plant_id": str(plant.id),
        "kind": "internal",
        "internal_recipient": "Atelier",
        "destination": "Centrale",
        "km": 0,
        "product_id": str(b25.id),
        "admixture_id": None,
        "with_pump": False,
        "collected": True,
        "quantity_m3": "2.00",
    }
    o = agent_client.post("/api/orders", json=body).json()
    r = cashier_client.post(f"/api/orders/{o['id']}/payments", json={"method": "internal", "amount": "0.00"})
    assert r.status_code == 201, r.json()
    exit_load(agent_client, guard_client, o["id"], "2.00")
    d = dash(admin_client)
    assert (d["delivered_m3"], d["loads"], d["sales_ttc"]) == ("2.00", 1, "0.00")
    p1 = next(p for p in d["plants"] if p["code"] == "P1")
    assert (p1["delivered_m3"], p1["orders_confirmed"], p1["sales_ttc"]) == ("2.00", 1, "0.00")


def test_debt_and_largest_debts(admin_client, db, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    a = Customer(kind=CustomerKind.BUSINESS, company_name="Sarl Atlas")
    b = Customer(kind=CustomerKind.INDIVIDUAL, name="Amine B.")
    c = Customer(kind=CustomerKind.INDIVIDUAL, name="Nadia K.")
    db.add_all([a, b, c])
    db.flush()
    for cust, amount in ((a, "-5000.00"), (b, "-1000.00"), (c, "800.00")):
        post_entry(db, customer_id=cust.id, kind=EntryKind.OPENING_BALANCE, amount=Decimal(amount), actor=None)
    d = dash(admin_client)
    assert (d["total_debt"], d["customers_in_debt"]) == ("6000.00", 2)
    assert d["largest_debts"] == [
        {"customer_id": str(a.id), "name": "Sarl Atlas", "debt": "5000.00"},
        {"customer_id": str(b.id), "name": "Amine B.", "debt": "1000.00"},
    ]


def test_largest_debts_list_is_capped_but_counted(admin_client, db, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    for i in range(25):
        c = Customer(kind=CustomerKind.INDIVIDUAL, name=f"Client {i:02d}")
        db.add(c)
        db.flush()
        post_entry(db, customer_id=c.id, kind=EntryKind.OPENING_BALANCE, amount=Decimal(-1000 - i), actor=None)
    d = dash(admin_client)
    assert (len(d["largest_debts"]), d["customers_in_debt"]) == (20, 25)
    assert d["largest_debts"][0]["name"] == "Client 24"  # largest debt first


def test_attention_lists(admin_client, agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    awaiting = make_order(agent_client, db, customer)
    admin_client.post(f"/api/orders/{awaiting['id']}/override", json={"reason": "Client fidèle"})
    o = confirmed_order(agent_client, cashier_client, db, customer)
    agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"})
    assert (
        cashier_client.post("/api/cash-closings", json={"counted_cash": "23124.00", "note": "Manque 200"}).status_code
        == 201
    )  # -200.00
    d = dash(admin_client)
    assert (d["awaiting_payment"], d["pending_increases"]) == (1, 1)
    assert [(r["day"], r["difference"]) for r in d["closing_differences"]] == [("2026-11-18", "-200.00")]
    assert len(d["overrides"]) == 1
    ov = d["overrides"][0]
    assert (ov["order_id"], ov["order_number"], ov["customer_name"], ov["reason"], ov["used"]) == (
        awaiting["id"],
        awaiting["number"],
        "Ali Benali",
        "Client fidèle",
        False,
    )


def test_zero_closing_difference_not_listed(admin_client, cashier_client, db, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    assert cashier_client.post("/api/cash-closings", json={"counted_cash": "0.00"}).status_code == 201
    assert dash(admin_client)["closing_differences"] == []


def test_period_validation(admin_client, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    r = admin_client.get("/api/dashboard", params={"from": "2026-11-19", "to": "2026-11-18"})
    assert (r.status_code, r.json()) == (422, {"detail": "range_invalid"})
    r = admin_client.get("/api/dashboard", params={"from": "2025-01-01", "to": "2026-11-18"})
    assert (r.status_code, r.json()) == (422, {"detail": "range_too_long"})
    assert (
        admin_client.get("/api/dashboard", params={"from": "2025-11-17", "to": "2026-11-17"}).status_code == 200
    )  # 366 days
    assert admin_client.get("/api/dashboard", params={"from": "18/11/2026"}).status_code == 422


def test_empty_database(admin_client, db, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    priced_plant(db)
    d = dash(admin_client)
    for key in ("delivered_m3", "sales_ttc", "credits_ttc", "deposits_total", "cash_collected", "total_debt"):
        assert d[key] == "0.00", key
    assert [(m["method"], m["count"], m["amount"]) for m in d["deposits_by_method"]] == [
        ("cash", 0, "0.00"),
        ("cheque", 0, "0.00"),
    ]
    assert d["largest_debts"] == d["closing_differences"] == d["overrides"] == []
    active = sorted(p.code for p in db.scalars(select(Plant).where(Plant.active.is_(True))))
    assert [p["code"] for p in d["plants"]] == active
    assert all(p["delivered_m3"] == "0.00" and p["loads"] == 0 for p in d["plants"])


def test_admin_only(agent_client, cashier_client, manager_client, guard_client):
    for c in (agent_client, cashier_client, manager_client, guard_client):
        r = c.get("/api/dashboard")
        assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})


def test_big_totals_serialise():
    zero = Decimal("0.00")
    out = DashboardOut(
        from_day=date(2026, 1, 1),
        to_day=date(2026, 12, 31),
        delivered_m3=Decimal("12000.00"),
        loads=900,
        sales_ttc=Decimal("1000000000000.00"),
        credits_ttc=zero,
        deposits_total=zero,
        cash_collected=zero,
        deposits_by_method=[],
        plants=[],
        total_debt=zero,
        customers_in_debt=0,
        largest_debts=[],
        awaiting_payment=0,
        pending_increases=0,
        unexited_withdrawals=0,
        closing_differences=[],
        overrides=[],
        days=[],
    ).model_dump(mode="json")
    assert (out["delivered_m3"], out["sales_ttc"]) == ("12000.00", "1000000000000.00")


def test_an_override_voided_by_cancelling_its_order_is_voided_not_expired(
    admin_client, agent_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = make_order(agent_client, db, customer)
    assert admin_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Client fidèle"}).status_code == 201
    assert agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Abandon"}).status_code == 200
    (ov,) = dash(admin_client)["overrides"]
    assert (ov["used"], ov["expired"], ov["voided"]) == (False, False, True)


def test_retired_methods_show_only_when_the_period_holds_some(admin_client, db, customer, freezer):
    """ADR 0004: transfer/card/bank deposit take no new Top-ups, but past ones still count where they fall."""
    freezer.move_to("2026-11-18T10:00:00Z")
    db.add(
        Deposit(
            number="RC-2026-999001",
            customer_id=customer.id,
            method=DepositMethod.TRANSFER,
            amount=Decimal("800.00"),
            reference="VIR-1",
            cashier_id=uuid.uuid4(),
            cashier_name="Caissier",
            at=datetime(2026, 11, 18, 9, tzinfo=UTC),
        )
    )
    db.flush()
    d = dash(admin_client)
    assert [(m["method"], m["count"], m["amount"]) for m in d["deposits_by_method"]] == [
        ("cash", 0, "0.00"),
        ("cheque", 0, "0.00"),
        ("transfer", 1, "800.00"),
    ]
    assert d["deposits_total"] == "800.00"
    d = dash(admin_client, **{"from": "2026-11-17", "to": "2026-11-17"})
    assert [m["method"] for m in d["deposits_by_method"]] == ["cash", "cheque"]
