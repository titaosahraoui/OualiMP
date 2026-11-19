from decimal import Decimal

import pytest
from concrete.helpers import confirmed_order


def test_increase_preview_and_queue(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()

    # Cashier sees it in the pending queue
    q = cashier_client.get("/api/order-increases?status=pending&order=asc&limit=50").json()
    assert any(item["id"] == inc["id"] for item in q)

    # Cashier gets payment preview
    prev = cashier_client.get(f"/api/order-increases/{inc['id']}/payment").json()
    assert prev["total_ttc"] == "11662.00"
    assert prev["order_id"] == o["id"]
    assert prev["customer_id"] == str(customer.id)


def test_agent_cannot_confirm_increase(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    r = agent_client.post(f"/api/order-increases/{inc['id']}/confirm-payment")
    assert r.status_code == 403
