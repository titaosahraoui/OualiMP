from concrete.helpers import confirmed_order


def test_adjustment_returns_quantity_and_credits(
    agent_client, cashier_client, guard_client, manager_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)  # 2.00 m³
    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "2.00", "truck": "T1", "driver": "D1"},
    ).json()
    # Guard scans exit
    guard_client.post("/api/gate/exits", json={"number": w["number"]})
    assert agent_client.get(f"/api/orders/{o['id']}").json()["status"] == "completed"

    # Manager creates adjustment: returns 0.50 m³ and holds 1000.00 DZD credit
    r_adj = manager_client.post(
        f"/api/withdrawals/{w['id']}/adjustments",
        json={"quantity_returned_m3": "0.50", "credit_amount": "1000.00", "reason": "Béton déclassé"},
    )
    assert r_adj.status_code == 201, r_adj.text
    adj = r_adj.json()
    assert (adj["quantity_returned_m3"], adj["credit_amount"]) == ("0.50", "1000.00")

    # Order reopens to in_progress with remaining 0.50 m³
    o2 = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (o2["status"], o2["withdrawn_m3"], o2["remaining_m3"]) == ("in_progress", "1.50", "0.50")

    # Held until Admin decides account credit
    (d,) = admin_client.get("/api/refund-decisions").json()
    assert admin_client.post(f"/api/refund-decisions/{d['id']}/credit").status_code == 200
    entries = cashier_client.get(f"/api/customers/{customer.id}/account").json()["entries"]
    adj_entries = [e for e in entries if e["kind"] == "adjustment"]
    assert len(adj_entries) == 1
    assert (adj_entries[0]["amount"], adj_entries[0]["label"]) == ("1000.00", w["number"])

    # Attempting to return more than what remains of that withdrawal (2.00 - 0.50 = 1.50 max) -> 1.51 is refused
    r_too_much = manager_client.post(
        f"/api/withdrawals/{w['id']}/adjustments",
        json={"quantity_returned_m3": "1.51", "reason": "Erreur"},
    )
    assert (r_too_much.status_code, r_too_much.json()) == (422, {"detail": "quantity_returned_too_large"})


def test_adjustment_needs_exited_withdrawal(agent_client, cashier_client, manager_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "1.00", "truck": "T1", "driver": "D1"},
    ).json()
    # Withdrawal is 'created', not 'exited'
    r = manager_client.post(
        f"/api/withdrawals/{w['id']}/adjustments",
        json={"quantity_returned_m3": "0.50", "reason": "Trop tôt"},
    )
    assert (r.status_code, r.json()) == (409, {"detail": "withdrawal_not_exited"})

    # Commercial agent cannot make adjustments
    r_agent = agent_client.post(
        f"/api/withdrawals/{w['id']}/adjustments",
        json={"quantity_returned_m3": "0.50", "reason": "Non autorisé"},
    )
    assert r_agent.status_code == 403


def test_adjustment_both_zero_refused(
    agent_client, cashier_client, guard_client, manager_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "1.00", "truck": "T1", "driver": "D1"},
    ).json()
    guard_client.post("/api/gate/exits", json={"number": w["number"]})

    r = manager_client.post(
        f"/api/withdrawals/{w['id']}/adjustments",
        json={"quantity_returned_m3": "0.00", "credit_amount": "0.00", "reason": "Vide"},
    )
    assert (r.status_code, r.json()) == (422, {"detail": "adjustment_empty"})
