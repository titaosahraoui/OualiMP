
import uuid
from decimal import Decimal

from sqlalchemy import select

from concrete.helpers import confirmed_order, order_body, priced_plant
from oualimp.modules.audit import AuditEvent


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


# --- Credit Limit and Override on a quantity increase (same rules as an Order's confirmation) ------

INCREASE = "11662.00"  # 1.00 m3 more on confirmed_order's 2.00 m3


def pending_increase_of(agent_client, cashier_client, db, customer, credit_limit: str) -> tuple[dict, dict]:
    """A confirmed Order (balance back to 0.00) with a pending 1.00 m3 increase, and the Credit Limit set."""
    o = confirmed_order(agent_client, cashier_client, db, customer)
    customer.credit_limit = Decimal(credit_limit)
    db.flush()
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    assert inc["amount_ttc"] == INCREASE
    return o, inc


def events(db, action: str) -> list[AuditEvent]:
    return list(db.scalars(select(AuditEvent).where(AuditEvent.action == action).order_by(AuditEvent.seq)))


def account(c, customer) -> dict:
    return c.get(f"/api/customers/{customer.id}/account").json()


def test_increase_beyond_limit_without_override_posts_nothing(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o, inc = pending_increase_of(agent_client, cashier_client, db, customer, "11661.99")
    r = cashier_client.post(f"/api/order-increases/{inc['id']}/confirm-payment")
    assert (r.status_code, r.json()) == (409, {"detail": "credit_limit_exceeded"})
    acc = account(cashier_client, customer)
    assert (acc["balance"], [e["kind"] for e in acc["entries"]]) == ("0.00", ["order_charge", "deposit"])
    order = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (order["quantity_m3"], order["pending_increase"]["id"]) == ("2.00", inc["id"])


def test_override_lets_increase_pass_beyond_limit(agent_client, cashier_client, manager_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o, inc = pending_increase_of(agent_client, cashier_client, db, customer, "11661.99")
    ov = manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Client fidèle"}).json()
    r = cashier_client.post(f"/api/order-increases/{inc['id']}/confirm-payment")
    assert r.status_code == 200
    assert r.json() == {
        "order_id": o["id"],
        "number": o["number"],
        "status": "open",
        "total_ttc": INCREASE,
        "balance_after": "-11662.00",
        "override_used": True,
    }
    used = events(db, "override.used")
    assert [(e.entity_id, e.data) for e in used] == [
        (uuid.UUID(ov["id"]), {"number": o["number"], "debt_after": "11662.00", "needed": True})
    ]
    assert account(cashier_client, customer)["entries"][0]["amount"] == "-11662.00"
    order = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (order["quantity_m3"], order["pending_increase"]) == ("3.00", None)


def test_unneeded_override_is_consumed_by_increase(agent_client, cashier_client, manager_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o, inc = pending_increase_of(agent_client, cashier_client, db, customer, "50000.00")
    assert manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Au cas où"}).status_code == 201
    r = cashier_client.post(f"/api/order-increases/{inc['id']}/confirm-payment")
    assert (r.status_code, r.json()["override_used"], r.json()["balance_after"]) == (200, True, "-11662.00")
    assert events(db, "override.used")[0].data == {"number": o["number"], "debt_after": "11662.00", "needed": False}
    # Consumed: nothing is payable any more, so no new Override can be granted.
    r2 = manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Encore"})
    assert (r2.status_code, r2.json()) == (409, {"detail": "order_not_awaiting_payment"})


def test_override_for_increase_records_its_amount(agent_client, cashier_client, manager_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o, inc = pending_increase_of(agent_client, cashier_client, db, customer, "1000.00")
    r = manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Client fidèle"})
    assert r.status_code == 201
    assert events(db, "override.granted")[0].data == {
        "number": o["number"],
        "customer_id": str(customer.id),
        "total_ttc": INCREASE,
        "balance": "0.00",
        "credit_limit": "1000.00",
        "reason": "Client fidèle",
    }
    p = cashier_client.get(f"/api/order-increases/{inc['id']}/payment").json()
    assert (p["total_ttc"], p["balance_after"], p["within_limit"], p["override"]["id"]) == (
        INCREASE,
        "-11662.00",
        False,
        r.json()["id"],
    )


def test_increase_of_internal_order_is_not_payable(agent_client, cashier_client, manager_client, db, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    plant, b25, _ = priced_plant(db)
    body = order_body(plant, b25, None, kind="internal", internal_recipient="Chantier Nord")
    o = manager_client.post("/api/orders", json=body).json()
    r = cashier_client.post(f"/api/orders/{o['id']}/payments", json={"method": "internal", "amount": "0.00"})
    assert r.status_code == 201, r.json()
    inc = manager_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    for r in (
        cashier_client.get(f"/api/order-increases/{inc['id']}/payment"),
        cashier_client.post(f"/api/order-increases/{inc['id']}/confirm-payment"),
        manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Interne"}),
    ):
        assert (r.status_code, r.json()) == (422, {"detail": "not_sale"})


def test_increase_not_pending_any_more(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    _, inc = pending_increase_of(agent_client, cashier_client, db, customer, "50000.00")
    assert cashier_client.post(f"/api/order-increases/{inc['id']}/confirm-payment").status_code == 200
    for r in (
        cashier_client.get(f"/api/order-increases/{inc['id']}/payment"),
        cashier_client.post(f"/api/order-increases/{inc['id']}/confirm-payment"),
    ):
        assert (r.status_code, r.json()) == (409, {"detail": "increase_not_pending"})
