from decimal import Decimal

import pytest
from concrete.helpers import confirmed_order, make_order, priced_plant
from oualimp.modules.concrete import OrderKind, OrderStatus


def test_increase_charges_the_quote_difference(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    customer.credit_limit = Decimal("50000.00")
    db.flush()
    o = confirmed_order(agent_client, cashier_client, db, customer)  # 2.00 m³, total 23324.00
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    assert (inc["new_quantity_m3"], inc["amount_ttc"]) == ("3.00", "11662.00")
    r = cashier_client.post(f"/api/order-increases/{inc['id']}/confirm-payment")
    assert r.status_code == 200
    o2 = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (o2["quantity_m3"], o2["total_ttc"], o2["pending_increase"]) == ("3.00", "34986.00", None)
    charges = [
        e["amount"]
        for e in cashier_client.get(f"/api/customers/{customer.id}/account").json()["entries"]
        if e["kind"] == "order_charge"
    ]
    assert sorted(charges) == ["-11662.00", "-23324.00"]


def test_increase_respects_credit_limit_and_override(agent_client, cashier_client, manager_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    # Customer balance is 0.00 after confirmed_order (deposit was equal to order total)
    # Give customer a credit limit of 11661.99: one cent short of 11662.00
    customer.credit_limit = Decimal("11661.99")
    db.flush()

    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    r = cashier_client.post(f"/api/order-increases/{inc['id']}/confirm-payment")
    assert (r.status_code, r.json()) == (409, {"detail": "credit_limit_exceeded"})

    # Manager grants an override on the order with a pending increase
    r_over = manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Client fidèle"})
    assert r_over.status_code == 201

    # Confirmation now succeeds and uses the override
    r_conf = cashier_client.post(f"/api/order-increases/{inc['id']}/confirm-payment")
    assert r_conf.status_code == 200
    assert r_conf.json()["override_used"] is True


def test_one_pending_increase(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    r_second = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "0.50"})
    assert (r_second.status_code, r_second.json()) == (409, {"detail": "increase_pending"})

    # Cancel pending increase
    r_canc = agent_client.post(f"/api/order-increases/{inc['id']}/cancel")
    assert r_canc.status_code == 200
    assert r_canc.json()["status"] == "cancelled"

    # Now a new increase can be requested
    r_new = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "0.50"})
    assert r_new.status_code == 201


def test_completed_order_reopens_after_increase(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    # Withdraw all 2.00 m³
    agent_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "2.00", "truck": "T1", "driver": "D1"},
    )
    assert agent_client.get(f"/api/orders/{o['id']}").json()["status"] == "completed"

    # Increase by 1.00 m³
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    cashier_client.post(f"/api/deposits", json={"customer_id": str(customer.id), "method": "cash", "amount": "11662.00"})
    cashier_client.post(f"/api/order-increases/{inc['id']}/confirm-payment")

    # Order status is back to in_progress with remaining 1.00 m³
    o2 = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (o2["status"], o2["quantity_m3"], o2["withdrawn_m3"], o2["remaining_m3"]) == (
        "in_progress",
        "3.00",
        "2.00",
        "1.00",
    )


def test_internal_increase_needs_manager(agent_client, cashier_client, manager_client, db, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    plant, b25, adm = priced_plant(db)
    # Create internal order
    body = {
        "plant_id": str(plant.id),
        "kind": "internal",
        "internal_recipient": "Atelier Maintenance",
        "destination": "Centrale P1",
        "km": 0,
        "product_id": str(b25.id),
        "admixture_id": None,
        "with_pump": False,
        "collected": True,
        "quantity_m3": "2.00",
    }
    o = agent_client.post("/api/orders", json=body).json()
    # Manager approves it
    manager_client.post(f"/api/orders/{o['id']}/approve")

    # Agent requests internal increase
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    assert inc["amount_ttc"] is None

    # Cashier cannot confirm internal increase (not_internal or not_sale)
    r_caisse = cashier_client.post(f"/api/order-increases/{inc['id']}/confirm-payment")
    assert r_caisse.status_code == 422

    # Manager approves internal increase
    r_appr = manager_client.post(f"/api/order-increases/{inc['id']}/approve")
    assert r_appr.status_code == 200
    assert r_appr.json()["status"] == "confirmed"

    o2 = agent_client.get(f"/api/orders/{o['id']}").json()
    assert o2["quantity_m3"] == "3.00"


def test_closed_order_cannot_increase(agent_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = make_order(agent_client, db, customer)
    agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Annulé"})
    r = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"})
    assert (r.status_code, r.json()) == (409, {"detail": "order_not_changeable"})
