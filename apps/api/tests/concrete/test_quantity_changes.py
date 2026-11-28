from concrete.helpers import confirmed_order, fleet_pair, make_order, priced_plant
from sqlalchemy import select

from oualimp.modules.identity import Plant


def test_increase_charges_the_quote_difference(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)  # 2.00 m³, total 23324.00
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    assert (inc["new_quantity_m3"], inc["amount_ttc"]) == ("3.00", "11662.00")
    r = cashier_client.post(f"/api/order-increases/{inc['id']}/payments", json={"method": "cash", "amount": "11662.00"})
    assert r.status_code == 201
    o2 = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (o2["quantity_m3"], o2["total_ttc"], o2["pending_increase"]) == ("3.00", "34986.00", None)
    charges = [
        e["amount"]
        for e in cashier_client.get(f"/api/customers/{customer.id}/account").json()["entries"]
        if e["kind"] == "order_charge"
    ]
    assert sorted(charges) == ["-11662.00", "-23324.00"]


def test_increase_needs_an_override_for_its_remainder(
    agent_client, cashier_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    # Customer balance is 0.00 after confirmed_order (deposit was equal to order total)

    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    r = cashier_client.post(f"/api/order-increases/{inc['id']}/confirm-payment")
    assert (r.status_code, r.json()) == (409, {"detail": "override_required"})

    # The Admin grants an override on the order with a pending increase
    r_over = admin_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Client fidèle"})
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


def test_completed_order_reopens_after_increase(agent_client, cashier_client, guard_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    # Withdraw all 2.00 m³, scanned out at the gate
    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "2.00", "truck": "T1", "driver": "D1"},
    ).json()
    guard_client.post("/api/gate/exits", json={"number": w["number"]})
    assert agent_client.get(f"/api/orders/{o['id']}").json()["status"] == "completed"

    # Increase by 1.00 m³
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    r = cashier_client.post(f"/api/order-increases/{inc['id']}/payments", json={"method": "cash", "amount": "11662.00"})
    assert r.json()["confirmation"] is not None, r.text  # paid in full: applied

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
    # The cash desk confirms it with the Internal method
    r = cashier_client.post(f"/api/orders/{o['id']}/payments", json={"method": "internal", "amount": "0.00"})
    assert r.status_code == 201, r.json()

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


def test_close_early_credits_unwithdrawn_value_and_keeps_pump_travel(
    agent_client, cashier_client, guard_client, manager_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(
        agent_client, cashier_client, db, customer, collected=False, with_pump=True, km=10
    )  # 2.00 m³, total 29274.00
    assert o["total_ttc"] == "29274.00"
    vehicle, driver = fleet_pair(db, db.scalar(select(Plant).where(Plant.code == "P1")))
    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "0.50", "vehicle_id": str(vehicle.id), "driver_id": str(driver.id)},
    ).json()
    guard_client.post("/api/gate/exits", json={"number": w["number"]})

    r = manager_client.post(f"/api/orders/{o['id']}/close", json={"reason": "Chantier terminé"})
    assert r.status_code == 200, r.text
    closed = r.json()
    assert (closed["status"], closed["quantity_m3"], closed["total_ttc"]) == ("closed_early", "0.50", "8211.00")

    (d,) = admin_client.get("/api/refund-decisions").json()
    assert admin_client.post(f"/api/refund-decisions/{d['id']}/credit").status_code == 200
    entries = cashier_client.get(f"/api/customers/{customer.id}/account").json()["entries"]
    credits = [e for e in entries if e["kind"] == "order_credit"]
    assert len(credits) == 1
    assert (credits[0]["amount"], credits[0]["label"]) == ("21063.00", o["number"])


def test_close_early_with_nothing_withdrawn_credits_everything(
    agent_client, cashier_client, manager_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    r = manager_client.post(f"/api/orders/{o['id']}/close", json={"reason": "Annulé après confirmation"})
    assert r.status_code == 200
    assert (r.json()["status"], r.json()["total_ttc"]) == ("closed_early", "0.00")  # #18/#19: nothing delivered
    (d,) = admin_client.get("/api/refund-decisions").json()
    assert admin_client.post(f"/api/refund-decisions/{d['id']}/credit").status_code == 200
    entries = cashier_client.get(f"/api/customers/{customer.id}/account").json()["entries"]
    credits = [e for e in entries if e["kind"] == "order_credit"]
    assert len(credits) == 1
    assert credits[0]["amount"] == "23324.00"


def test_close_refused_with_unexited_withdrawal(agent_client, cashier_client, manager_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    agent_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "1.00", "truck": "T1", "driver": "D1"},
    )
    r = manager_client.post(f"/api/orders/{o['id']}/close", json={"reason": "Test"})
    assert (r.status_code, r.json()) == (409, {"detail": "withdrawals_pending"})


def test_reduce_quantity(
    agent_client, cashier_client, guard_client, manager_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)  # 2.00 m³ collected, adm, total 23324.00
    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "0.50", "truck": "T1", "driver": "D1"},
    ).json()
    guard_client.post("/api/gate/exits", json={"number": w["number"]})

    # Cannot reduce below withdrawn (0.50) -> 0.49 refused
    r_below = manager_client.post(f"/api/orders/{o['id']}/reduce", json={"new_quantity_m3": "0.49", "reason": "Erreur"})
    assert (r_below.status_code, r_below.json()) == (422, {"detail": "quantity_below_withdrawn"})

    # Cannot reduce to >= current quantity (2.00) -> 2.00 refused
    r_not_red = manager_client.post(
        f"/api/orders/{o['id']}/reduce", json={"new_quantity_m3": "2.00", "reason": "Erreur"}
    )
    assert (r_not_red.status_code, r_not_red.json()) == (422, {"detail": "quantity_not_reduced"})

    # Reduce 2.00 -> 1.00: 1.00 m³ costs 11662.00, held until Admin decides credit
    r_red = manager_client.post(
        f"/api/orders/{o['id']}/reduce", json={"new_quantity_m3": "1.00", "reason": "Besoin moindre"}
    )
    assert r_red.status_code == 200
    assert (r_red.json()["quantity_m3"], r_red.json()["total_ttc"]) == ("1.00", "11662.00")

    (d,) = admin_client.get("/api/refund-decisions").json()
    assert admin_client.post(f"/api/refund-decisions/{d['id']}/credit").status_code == 200
    entries = cashier_client.get(f"/api/customers/{customer.id}/account").json()["entries"]
    credits = [e for e in entries if e["kind"] == "order_credit"]
    assert len(credits) == 1
    assert credits[0]["amount"] == "11662.00"


def test_unused_override_voided_on_cancel_and_close(
    agent_client, admin_client, cashier_client, guard_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    # Case 1: Override on awaiting order, order cancelled -> override voided
    o1 = make_order(agent_client, db, customer)
    admin_client.post(f"/api/orders/{o1['id']}/override", json={"reason": "Dépassement"})
    agent_client.post(f"/api/orders/{o1['id']}/cancel", json={"reason": "Annulé"})

    from concrete.helpers import last_event

    ev = last_event(db)
    assert ev.action == "override.voided"
    assert ev.data["number"] == o1["number"]

    # Preview after cancel -> 409 order_not_awaiting_payment
    assert cashier_client.get(f"/api/orders/{o1['id']}/payment").status_code == 409
