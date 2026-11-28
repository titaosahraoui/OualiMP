"""The printable Order sheet: what `GET /api/orders/{id}` and its Withdrawals lack to print the Order
(company name, the Customer's phone and NIF, line amounts, paid / left to pay, left to deliver)."""

from decimal import Decimal

from concrete.helpers import confirmed_order, make_order, order_body, priced_plant, set_discount_ceiling
from oualimp.modules.identity import Role


def sheet(c, o):
    return c.get(f"/api/orders/{o['id']}/sheet")


def test_sheet_of_an_unpaid_sale(agent_client, db, customer):
    customer.phone = "+213550123456"
    customer.nif = "123456789012345"
    db.flush()
    o = make_order(agent_client, db, customer)
    r = sheet(agent_client, o)
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["company_name"] == "OualiMP"
    assert s["customer"] == {"display_name": customer.display_name, "phone": "+213550123456", "nif": "123456789012345"}
    assert (s["paid"], s["left_to_pay"], s["left_to_deliver_m3"]) == ("0.00", "23324.00", "2.00")
    assert Decimal(s["concrete_ht"]) - Decimal(s["discount_ht"]) + Decimal(o["pump_travel_ht"]) == Decimal(
        o["total_ht"]
    )


def test_sheet_after_a_partial_payment(agent_client, cashier_client, db, customer):
    o = make_order(agent_client, db, customer)
    r = cashier_client.post(f"/api/orders/{o['id']}/payments", json={"method": "cash", "amount": "10000.00"})
    assert r.status_code == 201, r.text
    s = sheet(cashier_client, o).json()
    assert (s["paid"], s["left_to_pay"]) == ("10000.00", "13324.00")


def test_sheet_lines_add_up_with_discount_and_pump(agent_client, db, customer):
    set_discount_ceiling(db, Role.COMMERCIAL_AGENT, "5.00")
    o = make_order(agent_client, db, customer, with_pump=True, collected=False, km=12, discount_pct="5.00")
    s = sheet(agent_client, o).json()
    assert s["discount_ht"] != "0.00"
    assert Decimal(s["concrete_ht"]) - Decimal(s["discount_ht"]) + Decimal(o["pump_travel_ht"]) == Decimal(
        o["total_ht"]
    )


def test_sheet_of_an_internal_order(agent_client, db):
    plant, b25, _ = priced_plant(db)
    body = order_body(plant, b25, None, kind="internal", internal_recipient="Sarl Ouali", collected=True, km=0)
    o = agent_client.post("/api/orders", json=body).json()
    s = sheet(agent_client, o).json()
    assert s["customer"] is None
    assert (s["concrete_ht"], s["discount_ht"], s["paid"], s["left_to_pay"]) == (None, None, None, None)
    assert s["left_to_deliver_m3"] == "2.00"


def test_sheet_counts_only_exited_withdrawals(agent_client, cashier_client, guard_client, db, customer):
    o = confirmed_order(agent_client, cashier_client, db, customer)
    w1 = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals", json={"quantity_m3": "1.00", "truck": "12345-120-16", "driver": "Karim"}
    ).json()
    assert guard_client.post("/api/gate/exits", json={"number": w1["number"]}).status_code == 200
    w2 = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals", json={"quantity_m3": "0.50", "truck": "12345-120-16", "driver": "Karim"}
    ).json()
    assert agent_client.post(f"/api/withdrawals/{w2['id']}/cancel", json={"reason": "Panne camion"}).status_code == 200
    assert sheet(agent_client, o).json()["left_to_deliver_m3"] == "1.00"


def test_sheet_unknown_order_is_404(agent_client):
    r = agent_client.get("/api/orders/00000000-0000-0000-0000-000000000000/sheet")
    assert (r.status_code, r.json()) == (404, {"detail": "order_not_found"})


def test_sheet_is_refused_to_a_gate_guard(agent_client, guard_client, db, customer):
    o = make_order(agent_client, db, customer)
    assert sheet(guard_client, o).status_code == 403


def lines_add_up(s, o):
    return Decimal(s["concrete_ht"]) - Decimal(s["discount_ht"]) + Decimal(o["pump_travel_ht"]) == Decimal(
        o["total_ht"]
    )


def test_sheet_of_a_cancelled_order_owes_nothing_and_shows_the_money_returned(
    agent_client, cashier_client, db, customer
):
    o = make_order(agent_client, db, customer)
    assert (
        cashier_client.post(
            f"/api/orders/{o['id']}/payments", json={"method": "cash", "amount": "10000.00"}
        ).status_code
        == 201
    )
    assert agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Client parti"}).status_code == 200
    s = sheet(agent_client, o).json()
    assert (s["paid"], s["returned"], s["left_to_pay"], s["left_to_deliver_m3"]) == (
        "10000.00",
        "10000.00",
        "0.00",
        "0.00",
    )


def test_sheet_of_an_order_closed_before_any_delivery(agent_client, cashier_client, manager_client, db, customer):
    o = confirmed_order(agent_client, cashier_client, db, customer)
    assert manager_client.post(f"/api/orders/{o['id']}/close", json={"reason": "Chantier annulé"}).status_code == 200
    o = agent_client.get(f"/api/orders/{o['id']}").json()
    s = sheet(agent_client, o).json()
    assert (s["concrete_ht"], s["discount_ht"]) == ("0.00", "0.00")
    assert lines_add_up(s, o)
    assert (s["paid"], s["returned"], s["left_to_pay"], s["left_to_deliver_m3"]) == (
        "23324.00",
        "23324.00",
        "0.00",
        "0.00",
    )


def test_sheet_of_a_reduced_order_shows_the_money_returned(agent_client, cashier_client, manager_client, db, customer):
    o = confirmed_order(agent_client, cashier_client, db, customer)
    r = manager_client.post(f"/api/orders/{o['id']}/reduce", json={"new_quantity_m3": "1.00", "reason": "Erreur"})
    assert r.status_code == 200, r.text
    o = r.json()
    s = sheet(agent_client, o).json()
    assert lines_add_up(s, o)
    assert s["paid"] == "23324.00"
    assert Decimal(s["returned"]) == Decimal("23324.00") - Decimal(o["total_ttc"])
    assert (s["left_to_pay"], s["left_to_deliver_m3"]) == ("0.00", "1.00")
