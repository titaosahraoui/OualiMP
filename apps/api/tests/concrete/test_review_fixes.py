"""Regression tests for review issues #18 and #19 (money leaks and inconsistencies on order changes)."""

from decimal import Decimal

from concrete.helpers import confirmed_order


def _deliver(agent_client, guard_client, order_id: str, qty: str) -> dict:
    w = agent_client.post(
        f"/api/orders/{order_id}/withdrawals",
        json={"quantity_m3": qty, "truck": "T1", "driver": "D1"},
    ).json()
    assert guard_client.post("/api/gate/exits", json={"number": w["number"]}).status_code in (200, 201)
    return w


def _refunds(admin_client, cashier_client, customer) -> Decimal:
    for d in admin_client.get("/api/refund-decisions").json():
        assert admin_client.post(f"/api/refund-decisions/{d['id']}/credit").status_code == 200
    entries = cashier_client.get(f"/api/customers/{customer.id}/account").json()["entries"]
    return sum(
        (Decimal(e["amount"]) for e in entries if e["kind"] in ("order_credit", "adjustment")),
        Decimal("0.00"),
    )


def _adjust(manager_client, withdrawal_id: str, returned: str, credit: str):
    return manager_client.post(
        f"/api/withdrawals/{withdrawal_id}/adjustments",
        json={"quantity_returned_m3": returned, "credit_amount": credit, "reason": "Contrôle"},
    )


# #19-1: adjustment credits are capped in total, not one by one.
def test_adjustment_credits_capped_cumulatively(
    agent_client, cashier_client, guard_client, manager_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)  # 2.00 m³, 23324.00
    w = _deliver(agent_client, guard_client, o["id"], "2.00")
    assert _adjust(manager_client, w["id"], "0.00", "20000.00").status_code == 201
    r = _adjust(manager_client, w["id"], "0.00", "20000.00")
    assert (r.status_code, r.json()) == (422, {"detail": "credit_too_large"})
    assert _refunds(admin_client, cashier_client, customer) == Decimal("20000.00")


# #19-2: a credit cannot pay for returned concrete that close_early refunds again.
def test_returned_concrete_is_not_refunded_twice(
    agent_client, cashier_client, guard_client, manager_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)  # 2.00 m³, 23324.00
    w = _deliver(agent_client, guard_client, o["id"], "1.00")
    # Everything delivered comes back: no delivered concrete left to credit.
    r = _adjust(manager_client, w["id"], "1.00", "11662.00")
    assert (r.status_code, r.json()) == (422, {"detail": "credit_too_large"})
    assert _adjust(manager_client, w["id"], "1.00", "0.00").status_code == 201
    assert manager_client.post(f"/api/orders/{o['id']}/close", json={"reason": "Fin"}).status_code == 200
    assert _refunds(admin_client, cashier_client, customer) == Decimal("23324.00")


# #19-2: a later return cannot leave earlier credits above the value of what is still delivered.
def test_return_after_credit_cannot_exceed_delivered_value(
    agent_client, cashier_client, guard_client, manager_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)  # 11662.00 per m³
    w = _deliver(agent_client, guard_client, o["id"], "2.00")
    assert _adjust(manager_client, w["id"], "0.00", "15000.00").status_code == 201
    # Returning 1.00 m³ leaves 11662.00 delivered < 15000.00 already credited.
    r = _adjust(manager_client, w["id"], "1.00", "0.00")
    assert (r.status_code, r.json()) == (422, {"detail": "credit_too_large"})
    # Returning 0.50 leaves 17493.00 delivered, enough to cover the credit; closing refunds the rest.
    assert _adjust(manager_client, w["id"], "0.50", "0.00").status_code == 201
    assert manager_client.post(f"/api/orders/{o['id']}/close", json={"reason": "Fin"}).status_code == 200
    assert _refunds(admin_client, cashier_client, customer) <= Decimal("23324.00")


# #19-3: an increase past the maximum quantity is a 422, not a numeric overflow.
def test_increase_beyond_max_quantity(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)  # 2.00 m³
    r = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "9999.99"})
    assert (r.status_code, r.json()) == (422, {"detail": "quantity_too_large"})


# #19-4: cancelling an increase voids the override granted for it.
def test_cancelled_increase_voids_its_override(agent_client, cashier_client, admin_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "0.10"}).json()
    assert admin_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Petit ajout"}).status_code == 201
    assert agent_client.post(f"/api/order-increases/{inc['id']}/cancel").status_code == 200

    inc2 = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "5.00"}).json()
    r = cashier_client.post(f"/api/order-increases/{inc2['id']}/confirm-payment")
    assert (r.status_code, r.json()) == (409, {"detail": "override_required"})


# #19-6: the order list counts returned concrete like the order page does.
def test_order_list_matches_order_page_after_return(
    agent_client, cashier_client, guard_client, manager_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    w = _deliver(agent_client, guard_client, o["id"], "2.00")
    assert _adjust(manager_client, w["id"], "0.50", "0.00").status_code == 201
    page = agent_client.get(f"/api/orders/{o['id']}").json()
    row = next(r for r in agent_client.get("/api/orders").json()["items"] if r["id"] == o["id"])
    assert (
        (row["withdrawn_m3"], row["remaining_m3"]) == (page["withdrawn_m3"], page["remaining_m3"]) == ("1.50", "0.50")
    )


# #18-2 / #19-7: closing early with nothing delivered zeroes the order's money totals.
def test_close_early_with_nothing_withdrawn_zeroes_totals(
    agent_client, cashier_client, manager_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    closed = manager_client.post(f"/api/orders/{o['id']}/close", json={"reason": "Annulé"}).json()
    assert (closed["status"], closed["total_ht"], closed["vat"], closed["total_ttc"], closed["withdrawn_m3"]) == (
        "closed_early",
        "0.00",
        "0.00",
        "0.00",
        "0.00",
    )
    assert _refunds(admin_client, cashier_client, customer) == Decimal("23324.00")


# #19-9: an unknown increase status is rejected instead of silently matching nothing.
def test_list_increases_rejects_unknown_status(cashier_client):
    r = cashier_client.get("/api/order-increases", params={"status": "Pending"})
    assert r.status_code == 422
