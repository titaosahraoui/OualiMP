"""Internal Orders at the cash desk (ADR 0004): confirmed by the Cashier with an Internal Order Payment,
which moves no money and writes no Customer Account entry, but still gets a Receipt and an audit event."""

from sqlalchemy import func, select

from concrete.helpers import make_order, order_body, priced_plant
from oualimp.modules.accounts import AccountEntry
from oualimp.modules.audit import AuditEvent


def make_internal(agent_client, db, recipient="Sarl Ouali") -> dict:
    """A collected Internal Order of 2.00 m3 B25 at Plant P1."""
    plant, b25, _ = priced_plant(db)
    r = agent_client.post(
        "/api/orders",
        json=order_body(plant, b25, None, kind="internal", internal_recipient=recipient, collected=True, km=0),
    )
    assert r.status_code == 201, r.text
    return r.json()


def pay(c, o, method="internal", amount="0.00", **kw):
    return c.post(f"/api/orders/{o['id']}/payments", json={"method": method, "amount": amount} | kw)


def test_internal_order_waits_in_the_queue_and_is_confirmed_with_internal(agent_client, cashier_client, db, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    o = make_internal(agent_client, db)

    q = cashier_client.get("/api/cash-queue").json()
    row = next(i for i in q if i["order_id"] == o["id"])
    assert (row["kind"], row["customer_id"], row["customer_name"], row["total_ttc"], row["left_to_pay"]) == (
        "internal",
        None,
        "Sarl Ouali",
        "0.00",
        "0.00",
    )

    r = pay(cashier_client, o)
    assert r.status_code == 201, r.json()
    body = r.json()
    p = body["payment"]
    assert (p["method"], p["amount"], p["customer_id"], p["customer_name"], p["left_after"]) == (
        "internal",
        "0.00",
        None,
        "Sarl Ouali",
        "0.00",
    )
    assert p["number"].startswith("RC-2026-")
    assert body["confirmation"]["status"] == "open"
    assert cashier_client.get(f"/api/orders/{o['id']}").json()["status"] == "open"
    assert all(i["order_id"] != o["id"] for i in cashier_client.get("/api/cash-queue").json())

    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals", json={"quantity_m3": "1.00", "truck": "12345-120-16", "driver": "Karim"}
    )
    assert w.status_code == 201, w.json()


def test_internal_method_is_refused_for_a_customer_order(agent_client, cashier_client, db, customer):
    o = make_order(agent_client, db, customer)
    r = pay(cashier_client, o)
    assert (r.status_code, r.json()) == (422, {"detail": "method_not_allowed"})
    assert cashier_client.get(f"/api/orders/{o['id']}/payments").json() == []


def test_an_internal_order_takes_no_money_method(agent_client, cashier_client, db):
    o = make_internal(agent_client, db)
    for method, kw in (("cash", {}), ("cheque", {"reference": "CH-1", "bank": "BNA"}), ("account_debit", {})):
        r = pay(cashier_client, o, method=method, amount="100.00", **kw)
        assert (r.status_code, r.json()) == (422, {"detail": "method_not_allowed"}), method
    r = pay(cashier_client, o, amount="100.00")
    assert (r.status_code, r.json()) == (409, {"detail": "amount_exceeds_left_to_pay"})
    assert cashier_client.post(f"/api/orders/{o['id']}/confirm-payment").json() == {"detail": "method_not_allowed"}
    assert cashier_client.get(f"/api/orders/{o['id']}").json()["status"] == "awaiting_payment"


def test_a_money_payment_still_needs_an_amount(agent_client, cashier_client, db, customer):
    o = make_order(agent_client, db, customer)
    r = pay(cashier_client, o, method="cash", amount="0.00")
    assert (r.status_code, r.json()) == (422, {"detail": "amount_required"})


def test_internal_payment_writes_no_ledger_entry_but_a_receipt_and_an_audit_event(
    agent_client, cashier_client, db, freezer
):
    freezer.move_to("2026-11-18T09:00:00Z")
    o = make_internal(agent_client, db)
    entries_before = db.scalar(select(func.count()).select_from(AccountEntry))
    p = pay(cashier_client, o).json()["payment"]
    assert db.scalar(select(func.count()).select_from(AccountEntry)) == entries_before

    rec = cashier_client.get(f"/api/order-payments/{p['id']}/receipt").json()
    assert (rec["number"], rec["order_number"], rec["method"], rec["amount"], rec["customer"]["display_name"]) == (
        p["number"],
        o["number"],
        "internal",
        "0.00",
        "Sarl Ouali",
    )
    # By this payment: the append-only trail may hold events other tests committed for real.
    ev = db.scalars(
        select(AuditEvent).where(AuditEvent.action == "order_payment.recorded", AuditEvent.entity_id == p["id"])
    ).one()
    assert (ev.data["number"], ev.data["order"], ev.data["method"], ev.data["amount"]) == (
        p["number"],
        o["number"],
        "internal",
        "0.00",
    )


def test_internal_payment_does_not_count_in_the_cash_closing(agent_client, cashier_client, db, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    pay(cashier_client, make_internal(agent_client, db))
    assert cashier_client.get("/api/cash-closings/preview").json()["expected_cash"] == "0.00"


def test_an_internal_order_can_be_confirmed_after_the_cash_closing(agent_client, cashier_client, db, freezer):
    """No money moves, so a closed desk does not hold up the site until the next day."""
    freezer.move_to("2026-11-18T09:00:00Z")
    o = make_internal(agent_client, db)
    assert cashier_client.post("/api/cash-closings", json={"counted_cash": "0.00"}).status_code == 201
    r = pay(cashier_client, o)
    assert r.status_code == 201, r.json()
