"""Debt only via an Admin Override (ADR 0004): the Cashier requests, the Admin approves or refuses in the
À valider inbox (or grants directly), and the Cashier confirms the Order with the Override."""

from sqlalchemy import select

from concrete.helpers import confirmed_order, make_order
from oualimp.modules.audit import AuditEvent

TOTAL = "23324.00"  # make_order: collected 2 m3 B25 + Plastifiant, no pump
INCREASE = "11662.00"  # 1.00 m3 more on confirmed_order's 2.00 m3


def pay(c, o, amount, method="cash"):
    return c.post(f"/api/orders/{o['id']}/payments", json={"method": method, "amount": amount})


def request(c, o):
    return c.post(f"/api/orders/{o['id']}/override-requests")


def account(c, customer) -> dict:
    return c.get(f"/api/customers/{customer.id}/account").json()


def events(db, action: str) -> list[AuditEvent]:
    return list(db.scalars(select(AuditEvent).where(AuditEvent.action == action).order_by(AuditEvent.seq)))


def test_an_order_with_a_remainder_cannot_be_confirmed_without_an_override(cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    assert pay(cashier_client, o, "10000.00").status_code == 201
    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()) == (409, {"detail": "override_required"})
    assert cashier_client.get(f"/api/orders/{o['id']}").json()["status"] == "awaiting_payment"
    assert account(cashier_client, customer)["balance"] == "10000.00"


def test_request_approve_confirm_leaves_the_customer_in_debt_by_the_remainder(
    cashier_client, admin_client, agent_client, db, customer
):
    o = make_order(agent_client, db, customer)
    assert pay(cashier_client, o, "10000.00").status_code == 201

    r = request(cashier_client, o)
    assert r.status_code == 201, r.json()
    req = r.json()
    assert (req["order_id"], req["order_number"], req["status"], req["remainder"], req["requested_by_name"]) == (
        o["id"],
        o["number"],
        "pending",
        "13324.00",
        "Cashier",
    )
    assert cashier_client.get(f"/api/orders/{o['id']}/payment").json()["override_request"]["id"] == req["id"]

    inbox = admin_client.get("/api/override-requests").json()
    assert [
        (i["id"], i["customer_name"], i["total_ttc"], i["paid"], i["remainder"], i["balance"], i["debt"]) for i in inbox
    ] == [(req["id"], "Ali Benali", TOTAL, "10000.00", "13324.00", "10000.00", "0.00")]

    r = admin_client.post(f"/api/override-requests/{req['id']}/approve", json={"reason": "Client fidèle"})
    assert r.status_code == 200, r.json()
    ov = r.json()
    assert (ov["order_id"], ov["remainder"], ov["reason"], ov["approved_by_name"], ov["used_at"]) == (
        o["id"],
        "13324.00",
        "Client fidèle",
        "Admin",
        None,
    )
    assert admin_client.get("/api/override-requests").json() == []

    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()["status"], r.json()["override_used"]) == (200, "open", True)
    assert r.json()["balance_after"] == "-13324.00"
    assert account(cashier_client, customer)["balance"] == "-13324.00"

    requested, granted, used = (
        events(db, "override.requested"),
        events(db, "override.granted"),
        events(db, "override.used"),
    )
    assert len(requested) == len(granted) == len(used) == 1
    assert requested[0].data == {"number": o["number"], "remainder": "13324.00"}
    assert granted[0].data == {
        "number": o["number"],
        "customer_id": str(customer.id),
        "remainder": "13324.00",
        "balance": "10000.00",
        "reason": "Client fidèle",
        "request_id": req["id"],
    }
    assert used[0].data == {"number": o["number"], "debt_after": "13324.00"}


def test_refusal_keeps_the_order_waiting_and_is_audited(cashier_client, admin_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    req = request(cashier_client, o).json()
    r = admin_client.post(f"/api/override-requests/{req['id']}/refuse", json={"reason": "Trop de dette"})
    assert r.status_code == 200, r.json()
    assert (r.json()["status"], r.json()["decision_reason"], r.json()["decided_by_name"]) == (
        "refused",
        "Trop de dette",
        "Admin",
    )
    assert admin_client.get("/api/override-requests").json() == []
    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()) == (409, {"detail": "override_required"})
    assert events(db, "override.refused")[0].data == {"number": o["number"], "reason": "Trop de dette"}
    # Decided: neither approved nor refused again.
    r = admin_client.post(f"/api/override-requests/{req['id']}/approve", json={"reason": "Finalement"})
    assert (r.status_code, r.json()) == (409, {"detail": "override_request_not_pending"})
    # A new request may follow a refusal.
    assert request(cashier_client, o).status_code == 201


def test_one_pending_request_per_order(cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    assert request(cashier_client, o).status_code == 201
    r = request(cashier_client, o)
    assert (r.status_code, r.json()) == (409, {"detail": "override_request_exists"})


def test_no_request_once_an_override_is_granted(cashier_client, admin_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    assert admin_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Accord"}).status_code == 201
    r = request(cashier_client, o)
    assert (r.status_code, r.json()) == (409, {"detail": "override_exists"})


def test_a_manager_cannot_grant_or_approve_an_override(cashier_client, manager_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    req = request(cashier_client, o).json()
    for r in (
        manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Client fidèle"}),
        manager_client.post(f"/api/override-requests/{req['id']}/approve", json={"reason": "Client fidèle"}),
        manager_client.post(f"/api/override-requests/{req['id']}/refuse", json={"reason": "Non"}),
        manager_client.get("/api/override-requests"),
        cashier_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Client fidèle"}),
        cashier_client.get("/api/override-requests"),
    ):
        assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})
    for c in (manager_client, agent_client):
        assert request(c, o).status_code == 403


def test_admin_grants_directly_for_what_is_left_to_pay(cashier_client, admin_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    assert pay(cashier_client, o, "3324.00").status_code == 201
    req = request(cashier_client, o).json()
    r = admin_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Accord du directeur"})
    assert r.status_code == 201, r.json()
    assert (r.json()["remainder"], r.json()["approved_by_name"]) == ("20000.00", "Admin")
    # The pending request is settled by the direct grant.
    assert admin_client.get("/api/override-requests").json() == []
    assert events(db, "override.granted")[0].data["request_id"] == req["id"]
    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()["balance_after"]) == (200, "-20000.00")


def test_override_does_not_cover_a_larger_remainder(cashier_client, admin_client, agent_client, db, customer):
    """An Override covers the remainder it was granted for; a payment cancelled since would leave more."""
    o = make_order(agent_client, db, customer)
    pay_r = pay(cashier_client, o, "10000.00").json()
    assert admin_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Accord"}).status_code == 201
    from oualimp.clock import now_utc
    from oualimp.modules.cashdesk import OrderPayment

    db.get(OrderPayment, __import__("uuid").UUID(pay_r["payment"]["id"])).cancelled_at = now_utc()
    db.flush()
    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()) == (409, {"detail": "override_too_small"})


def test_increase_goes_through_the_same_flow(cashier_client, admin_client, agent_client, db, customer):
    o = confirmed_order(agent_client, cashier_client, db, customer, collected=True, km=0)
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"})
    assert inc.status_code == 201, inc.json()
    req = request(cashier_client, o).json()
    assert (req["increase_id"] is not None, req["remainder"]) == (True, INCREASE)
    assert (
        admin_client.post(f"/api/override-requests/{req['id']}/approve", json={"reason": "Accord"}).status_code == 200
    )
    r = cashier_client.post(f"/api/order-increases/{req['increase_id']}/confirm-payment")
    assert (r.status_code, r.json()["override_used"]) == (200, True)
    assert account(cashier_client, customer)["balance"] == f"-{INCREASE}"


def test_confirming_by_full_payment_voids_the_pending_request(cashier_client, admin_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    assert request(cashier_client, o).status_code == 201
    assert pay(cashier_client, o, TOTAL).status_code == 201
    assert admin_client.get("/api/override-requests").json() == []


def test_cancelling_the_order_voids_the_pending_request(cashier_client, admin_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    assert request(cashier_client, o).status_code == 201
    assert agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Annulée"}).status_code == 200
    assert admin_client.get("/api/override-requests").json() == []


def test_walk_in_customer_cannot_request(cashier_client, agent_client, db, customer):
    customer.occasional = True
    db.flush()
    o = make_order(agent_client, db, customer)
    r = request(cashier_client, o)
    assert (r.status_code, r.json()) == (409, {"detail": "occasional_override_forbidden"})


def test_an_outdated_request_cannot_be_approved(cashier_client, admin_client, agent_client, db, customer):
    """More is left to pay than was asked for (a payment cancelled since): the Admin refuses it and the
    Cashier asks again, rather than granting an Override too small to confirm the Order."""
    from uuid import UUID

    from oualimp.clock import now_utc
    from oualimp.modules.cashdesk import OrderPayment

    o = make_order(agent_client, db, customer)
    paid = pay(cashier_client, o, "10000.00").json()
    req = request(cashier_client, o).json()
    db.get(OrderPayment, UUID(paid["payment"]["id"])).cancelled_at = now_utc()
    db.flush()
    r = admin_client.post(f"/api/override-requests/{req['id']}/approve", json={"reason": "Accord"})
    assert (r.status_code, r.json()) == (409, {"detail": "override_request_outdated"})
    assert (
        admin_client.post(f"/api/override-requests/{req['id']}/refuse", json={"reason": "Périmée"}).status_code == 200
    )
    assert request(cashier_client, o).json()["remainder"] == TOTAL
