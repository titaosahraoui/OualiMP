"""Refund Decisions and cash Refunds (ADR 0004, slice 5)."""

from decimal import Decimal

from concrete.helpers import confirmed_order, make_order
from sqlalchemy import select

from oualimp.clock import now_utc
from oualimp.modules.accounts import EntryKind, post_entry
from oualimp.modules.audit import AuditEvent
from oualimp.modules.cashdesk import OrderPayment


def account(c, customer) -> dict:
    return c.get(f"/api/customers/{customer.id}/account").json()


def test_close_early_creates_refund_decision_and_leaves_balances_unchanged(
    agent_client, cashier_client, manager_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    # Unrelated balance so we also verify available_balance does not drop.
    assert (
        cashier_client.post(
            "/api/deposits", json={"customer_id": str(customer.id), "method": "cash", "amount": "50000.00"}
        ).status_code
        == 201
    )
    o = confirmed_order(agent_client, cashier_client, db, customer)  # 23324.00
    o2 = make_order(agent_client, db, customer)
    assert account(cashier_client, customer)["balance"] == "50000.00"
    assert cashier_client.get(f"/api/orders/{o2['id']}/payment").json()["available_balance"] == "50000.00"

    r = manager_client.post(f"/api/orders/{o['id']}/close", json={"reason": "Chantier annulé"})
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["total_ttc"]) == ("closed_early", "0.00")

    acc = account(cashier_client, customer)
    assert (acc["balance"], acc["held"]) == ("50000.00", "23324.00")
    assert [e for e in acc["entries"] if e["kind"] == "order_credit"] == []
    assert cashier_client.get(f"/api/orders/{o2['id']}/payment").json()["available_balance"] == "50000.00"

    decisions = admin_client.get("/api/refund-decisions").json()
    assert len(decisions) == 1
    d = decisions[0]
    assert (
        d["order_id"],
        d["order_number"],
        d["customer_id"],
        d["customer_name"],
        d["source"],
        d["amount"],
        d["reason"],
        d["status"],
        d["created_by_name"],
    ) == (
        o["id"],
        o["number"],
        str(customer.id),
        "Ali Benali",
        "close_early",
        "23324.00",
        "Chantier annulé",
        "pending",
        "Manager",
    )
    ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "refund_decision.created")).one()
    assert ev.data["amount"] == "23324.00"


def test_reduce_quantity_creates_refund_decision(
    agent_client, cashier_client, manager_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)  # 2.00 m³, 23324.00
    r = manager_client.post(
        f"/api/orders/{o['id']}/reduce", json={"new_quantity_m3": "1.00", "reason": "Besoin moindre"}
    )
    assert r.status_code == 200, r.text
    acc = account(cashier_client, customer)
    assert (acc["balance"], acc["held"]) == ("0.00", "11662.00")
    assert [e for e in acc["entries"] if e["kind"] == "order_credit"] == []

    (d,) = admin_client.get("/api/refund-decisions").json()
    assert (d["source"], d["amount"], d["reason"], d["created_by_name"]) == (
        "reduction",
        "11662.00",
        "Besoin moindre",
        "Manager",
    )


def test_adjustment_credit_creates_refund_decision(
    agent_client, cashier_client, guard_client, manager_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)  # 2.00 m³, 23324.00
    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals", json={"quantity_m3": "2.00", "truck": "T1", "driver": "D1"}
    ).json()
    assert guard_client.post("/api/gate/exits", json={"number": w["number"]}).status_code == 200

    # Return only (no credit) creates no Refund Decision.
    assert (
        manager_client.post(
            f"/api/withdrawals/{w['id']}/adjustments",
            json={"quantity_returned_m3": "0.50", "credit_amount": "0.00", "reason": "Retour seul"},
        ).status_code
        == 201
    )
    assert admin_client.get("/api/refund-decisions").json() == []

    # Credit adjustment creates a Refund Decision and leaves balance unchanged.
    r = manager_client.post(
        f"/api/withdrawals/{w['id']}/adjustments",
        json={"quantity_returned_m3": "0.00", "credit_amount": "1000.00", "reason": "Béton déclassé"},
    )
    assert r.status_code == 201, r.text
    acc = account(cashier_client, customer)
    assert (acc["balance"], acc["held"]) == ("0.00", "1000.00")
    assert [e for e in acc["entries"] if e["kind"] == "adjustment"] == []

    (d,) = admin_client.get("/api/refund-decisions").json()
    assert (d["source"], d["amount"], d["reason"]) == ("adjustment", "1000.00", "Béton déclassé")


def test_cancel_order_with_partial_payments_holds_paid_sum_and_blocks_available_balance(
    agent_client, cashier_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    # Unpaid order cancellation creates no Refund Decision.
    o_unpaid = make_order(agent_client, db, customer)
    assert (
        agent_client.post(f"/api/orders/{o_unpaid['id']}/cancel", json={"reason": "Annulé sans paiement"}).status_code
        == 200
    )
    assert admin_client.get("/api/refund-decisions").json() == []

    # Paid partially by deposit + account_debit AND cash, plus one cancelled payment that must not count.
    assert (
        cashier_client.post(
            "/api/deposits", json={"customer_id": str(customer.id), "method": "cash", "amount": "4000.00"}
        ).status_code
        == 201
    )
    o = make_order(agent_client, db, customer)  # 23324.00
    assert (
        cashier_client.post(
            f"/api/orders/{o['id']}/payments", json={"method": "account_debit", "amount": "4000.00"}
        ).status_code
        == 201
    )
    assert (
        cashier_client.post(f"/api/orders/{o['id']}/payments", json={"method": "cash", "amount": "6000.00"}).status_code
        == 201
    )
    cancelled_pay = cashier_client.post(
        f"/api/orders/{o['id']}/payments", json={"method": "cash", "amount": "2000.00"}
    ).json()["payment"]
    db.get(OrderPayment, __import__("uuid").UUID(cancelled_pay["id"])).cancelled_at = now_utc()
    post_entry(
        db,
        customer_id=customer.id,
        kind=EntryKind.REVERSAL,
        amount=Decimal("-2000.00"),
        actor=None,
        label=cancelled_pay["number"],
    )
    db.flush()

    r = agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Client annule"})
    assert r.status_code == 200, r.text

    acc = account(cashier_client, customer)
    assert (acc["balance"], acc["held"]) == ("10000.00", "10000.00")

    o2 = make_order(agent_client, db, customer)
    assert cashier_client.get(f"/api/orders/{o2['id']}/payment").json()["available_balance"] == "0.00"
    r_debit = cashier_client.post(
        f"/api/orders/{o2['id']}/payments", json={"method": "account_debit", "amount": "1.00"}
    )
    assert (r_debit.status_code, r_debit.json()) == (409, {"detail": "insufficient_balance"})

    (d,) = admin_client.get("/api/refund-decisions").json()
    assert (d["source"], d["amount"], d["reason"], d["created_by_name"]) == (
        "cancellation",
        "10000.00",
        "Client annule",
        "Commercial_Agent",
    )


def test_only_admin_can_list_and_decide_refund_decisions(
    agent_client, cashier_client, manager_client, guard_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    manager_client.post(f"/api/orders/{o['id']}/close", json={"reason": "Fin"})
    (d,) = admin_client.get("/api/refund-decisions").json()

    for c in (agent_client, cashier_client, manager_client, guard_client):
        assert (c.get("/api/refund-decisions").status_code, c.get("/api/refund-decisions").json()) == (
            403,
            {"detail": "forbidden_role"},
        )
        for action in ("credit", "cash"):
            r = c.post(f"/api/refund-decisions/{d['id']}/{action}")
            assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})


def test_decide_account_credit_for_early_close_and_adjustment_credits_account(
    agent_client, cashier_client, guard_client, manager_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o1 = confirmed_order(agent_client, cashier_client, db, customer)  # 23324.00
    manager_client.post(f"/api/orders/{o1['id']}/close", json={"reason": "Fin"})

    o2 = confirmed_order(agent_client, cashier_client, db, customer)  # 23324.00
    w = agent_client.post(
        f"/api/orders/{o2['id']}/withdrawals", json={"quantity_m3": "2.00", "truck": "T1", "driver": "D1"}
    ).json()
    guard_client.post("/api/gate/exits", json={"number": w["number"]})
    manager_client.post(
        f"/api/withdrawals/{w['id']}/adjustments",
        json={"quantity_returned_m3": "0.00", "credit_amount": "1500.00", "reason": "Qualité"},
    )

    d_close, d_adj = admin_client.get("/api/refund-decisions").json()
    assert account(cashier_client, customer)["held"] == "24824.00"

    r1 = admin_client.post(f"/api/refund-decisions/{d_close['id']}/credit")
    assert r1.status_code == 200, r1.text
    assert (r1.json()["status"], r1.json()["decided_by_name"]) == ("account_credit", "Admin")

    # Cannot decide twice.
    r_dup = admin_client.post(f"/api/refund-decisions/{d_close['id']}/cash")
    assert (r_dup.status_code, r_dup.json()) == (409, {"detail": "refund_decision_not_pending"})

    r2 = admin_client.post(f"/api/refund-decisions/{d_adj['id']}/credit")
    assert r2.status_code == 200, r2.text

    assert admin_client.get("/api/refund-decisions").json() == []
    acc = account(cashier_client, customer)
    assert (acc["balance"], acc["held"]) == ("24824.00", "0.00")
    entries = {(e["kind"], e["amount"], e["label"], e["note"]) for e in acc["entries"]}
    assert ("order_credit", "23324.00", o1["number"], "Fin") in entries
    assert ("adjustment", "1500.00", w["number"], "Qualité") in entries

    o3 = make_order(agent_client, db, customer)
    assert cashier_client.get(f"/api/orders/{o3['id']}/payment").json()["available_balance"] == "24824.00"
    assert len(list(db.scalars(select(AuditEvent).where(AuditEvent.action == "refund_decision.credited")))) == 2


def test_decide_account_credit_for_cancelled_order_unlocks_without_double_crediting(
    agent_client, cashier_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = make_order(agent_client, db, customer)
    assert (
        cashier_client.post(
            f"/api/orders/{o['id']}/payments", json={"method": "cash", "amount": "10000.00"}
        ).status_code
        == 201
    )
    assert agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Annulé"}).status_code == 200

    (d,) = admin_client.get("/api/refund-decisions").json()
    assert admin_client.post(f"/api/refund-decisions/{d['id']}/credit").status_code == 200

    acc = account(cashier_client, customer)
    assert (acc["balance"], acc["held"]) == ("10000.00", "0.00")
    assert [e for e in acc["entries"] if e["kind"] == "order_credit"] == []

    o2 = make_order(agent_client, db, customer)
    assert cashier_client.get(f"/api/orders/{o2['id']}/payment").json()["available_balance"] == "10000.00"
    assert (
        cashier_client.post(
            f"/api/orders/{o2['id']}/payments", json={"method": "account_debit", "amount": "10000.00"}
        ).status_code
        == 201
    )


def test_decide_cash_refund_queues_refund_without_moving_cash_or_unlocking_balance(
    agent_client, cashier_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = make_order(agent_client, db, customer)
    assert (
        cashier_client.post(
            f"/api/orders/{o['id']}/payments", json={"method": "cash", "amount": "10000.00"}
        ).status_code
        == 201
    )
    assert agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Annulé"}).status_code == 200

    (d,) = admin_client.get("/api/refund-decisions").json()
    r = admin_client.post(f"/api/refund-decisions/{d['id']}/cash")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cash_refund"
    assert admin_client.get("/api/refund-decisions").json() == []

    # Still no cash paid out, and balance from cancelled payment is still not usable.
    acc = account(cashier_client, customer)
    assert (acc["balance"], acc["held"]) == ("10000.00", "0.00")
    o2 = make_order(agent_client, db, customer)
    assert cashier_client.get(f"/api/orders/{o2['id']}/payment").json()["available_balance"] == "0.00"

    queued = cashier_client.get("/api/refunds", params={"pending": "true"}).json()
    assert len(queued) == 1
    ref = queued[0]
    assert (ref["order_number"], ref["customer_name"], ref["amount"], ref["paid_at"], ref["number"]) == (
        o["number"],
        "Ali Benali",
        "10000.00",
        None,
        None,
    )
    ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "refund_decision.cash_ordered")).one()
    assert ev.data["amount"] == "10000.00"


def test_pay_cash_refund_for_confirmed_order_and_cancelled_order(
    agent_client, cashier_client, cashier2_client, manager_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o_conf = confirmed_order(agent_client, cashier_client, db, customer)  # 23324.00
    manager_client.post(f"/api/orders/{o_conf['id']}/close", json={"reason": "Fin chantier"})

    o_canc = make_order(agent_client, db, customer)
    cashier_client.post(f"/api/orders/{o_canc['id']}/payments", json={"method": "cash", "amount": "10000.00"})
    agent_client.post(f"/api/orders/{o_canc['id']}/cancel", json={"reason": "Annulé client"})

    d1, d2 = admin_client.get("/api/refund-decisions").json()
    admin_client.post(f"/api/refund-decisions/{d1['id']}/cash")
    admin_client.post(f"/api/refund-decisions/{d2['id']}/cash")

    queued = cashier_client.get("/api/refunds", params={"pending": "true"}).json()
    r1 = next(r for r in queued if r["order_id"] == o_conf["id"])
    r2 = next(r for r in queued if r["order_id"] == o_canc["id"])

    # Check shared RC numbering series with Deposits.
    dep = cashier_client.post(
        "/api/deposits", json={"customer_id": str(customer.id), "method": "cash", "amount": "1000.00"}
    ).json()
    assert account(cashier_client, customer)["balance"] == "11000.00"

    # Pay refund for confirmed order (close_early): net balance stays 11000.00.
    p1 = cashier_client.post(f"/api/refunds/{r1['id']}/pay")
    assert p1.status_code == 200, p1.text
    paid1 = p1.json()
    assert int(paid1["number"].rsplit("-", 1)[1]) == int(dep["number"].rsplit("-", 1)[1]) + 1
    assert (paid1["cashier_name"], paid1["amount"]) == ("Cashier", "23324.00")
    assert paid1["paid_at"] is not None
    assert account(cashier_client, customer)["balance"] == "11000.00"

    # Pay refund for cancelled order: balance drops by 10000.00 -> 1000.00.
    p2 = cashier_client.post(f"/api/refunds/{r2['id']}/pay")
    assert p2.status_code == 200, p2.text
    assert account(cashier_client, customer)["balance"] == "1000.00"
    entries = account(cashier_client, customer)["entries"]
    assert ("refund", "-23324.00", paid1["number"]) in [(e["kind"], e["amount"], e["label"]) for e in entries]
    assert ("refund", "-10000.00", p2.json()["number"]) in [(e["kind"], e["amount"], e["label"]) for e in entries]

    # Queue is empty; today's paid refunds lists both.
    assert cashier_client.get("/api/refunds", params={"pending": "true"}).json() == []
    assert [x["id"] for x in cashier_client.get("/api/refunds").json()] == [r1["id"], r2["id"]]
    assert cashier2_client.get("/api/refunds").json() == []

    # Double payout refused.
    dup = cashier_client.post(f"/api/refunds/{r1['id']}/pay")
    assert (dup.status_code, dup.json()) == (409, {"detail": "refund_already_paid"})

    # Refund Receipt & visibility.
    rec = cashier_client.get(f"/api/refunds/{r1['id']}/receipt")
    assert rec.status_code == 200, rec.text
    rj = rec.json()
    assert (rj["number"], rj["order_number"], rj["amount"], rj["reason"], rj["cashier_name"]) == (
        paid1["number"],
        o_conf["number"],
        "23324.00",
        "Fin chantier",
        "Cashier",
    )
    assert rj["customer"]["display_name"] == "Ali Benali"
    assert cashier2_client.get(f"/api/refunds/{r1['id']}/receipt").status_code == 404
    assert len(list(db.scalars(select(AuditEvent).where(AuditEvent.action == "refund.paid")))) == 2


def test_only_cashier_can_pay_refund_and_closed_desk_refuses(
    agent_client, cashier_client, cashier2_client, manager_client, guard_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    manager_client.post(f"/api/orders/{o['id']}/close", json={"reason": "Fin"})
    (d,) = admin_client.get("/api/refund-decisions").json()
    admin_client.post(f"/api/refund-decisions/{d['id']}/cash")
    (ref,) = cashier_client.get("/api/refunds", params={"pending": "true"}).json()

    # Unpaid refund has no receipt yet.
    assert (
        cashier_client.get(f"/api/refunds/{ref['id']}/receipt").status_code,
        cashier_client.get(f"/api/refunds/{ref['id']}/receipt").json(),
    ) == (
        409,
        {"detail": "refund_not_paid"},
    )

    for c in (agent_client, manager_client, guard_client):
        r = c.post(f"/api/refunds/{ref['id']}/pay")
        assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})

    assert cashier_client.post("/api/cash-closings", json={"counted_cash": "23324.00"}).status_code == 201
    r_closed = cashier_client.post(f"/api/refunds/{ref['id']}/pay")
    assert (r_closed.status_code, r_closed.json()) == (409, {"detail": "cash_desk_closed"})

    # No number gap on cashier2's next receipt.
    dep = cashier2_client.post(
        "/api/deposits", json={"customer_id": str(customer.id), "method": "cash", "amount": "100.00"}
    ).json()
    assert dep["number"].endswith("000002")  # only confirmed_order's deposit used 000001


def test_confirm_payment_cannot_spend_held_cancelled_order_money(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o1 = make_order(agent_client, db, customer)  # 23324.00
    assert (
        cashier_client.post(
            f"/api/orders/{o1['id']}/payments", json={"method": "cash", "amount": "10000.00"}
        ).status_code
        == 201
    )
    assert agent_client.post(f"/api/orders/{o1['id']}/cancel", json={"reason": "Annulé"}).status_code == 200

    # A second order with 10000.00 left cannot be confirmed on the balance because the 10000.00 is held.
    o2 = make_order(agent_client, db, customer)  # 23324.00
    assert (
        cashier_client.post(
            f"/api/orders/{o2['id']}/payments", json={"method": "cash", "amount": "13324.00"}
        ).status_code
        == 201
    )
    prev = cashier_client.get(f"/api/orders/{o2['id']}/payment").json()
    assert prev["covered"] is False
    r_conf = cashier_client.post(f"/api/orders/{o2['id']}/confirm-payment")
    assert (r_conf.status_code, r_conf.json()) == (409, {"detail": "override_required"})


def test_deposit_backing_held_cancelled_account_debit_cannot_be_cancelled(
    agent_client, cashier_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    dep = cashier_client.post(
        "/api/deposits", json={"customer_id": str(customer.id), "method": "cash", "amount": "10000.00"}
    ).json()
    o = make_order(agent_client, db, customer)
    assert (
        cashier_client.post(
            f"/api/orders/{o['id']}/payments", json={"method": "account_debit", "amount": "4000.00"}
        ).status_code
        == 201
    )
    assert agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Annulé"}).status_code == 200

    r = cashier_client.post(f"/api/deposits/{dep['id']}/cancel", json={"reason": "Erreur"})
    assert (r.status_code, r.json()) == (409, {"detail": "top_up_in_use"})


def test_cancelling_a_partly_paid_increase_holds_what_was_paid(
    agent_client, cashier_client, admin_client, db, customer, freezer
):
    """Spec #45: money going back is held. A cancelled increase's payments do not become usable."""
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)  # balance 0.00
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()  # 11662.00
    r = cashier_client.post(f"/api/order-increases/{inc['id']}/payments", json={"method": "cash", "amount": "5000.00"})
    assert (r.status_code, r.json()["confirmation"]) == (201, None)

    assert agent_client.post(f"/api/order-increases/{inc['id']}/cancel").status_code == 200

    acc = account(cashier_client, customer)
    assert (acc["balance"], acc["held"]) == ("5000.00", "5000.00")
    o2 = make_order(agent_client, db, customer)
    assert cashier_client.get(f"/api/orders/{o2['id']}/payment").json()["available_balance"] == "0.00"
    (dec,) = admin_client.get("/api/refund-decisions").json()
    assert (dec["order_id"], dec["amount"], dec["source"]) == (o["id"], "5000.00", "cancellation")


def test_cancelling_an_unpaid_increase_holds_nothing(agent_client, cashier_client, admin_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    assert agent_client.post(f"/api/order-increases/{inc['id']}/cancel").status_code == 200
    assert admin_client.get("/api/refund-decisions").json() == []


def _order_in_debt(agent_client, cashier_client, admin_client, db, customer) -> dict:
    """make_order (23324.00) paid 10000.00 cash and confirmed with an Override: balance -13324.00."""
    o = make_order(agent_client, db, customer)
    assert (
        cashier_client.post(
            f"/api/orders/{o['id']}/payments", json={"method": "cash", "amount": "10000.00"}
        ).status_code
        == 201
    )
    req = cashier_client.post(f"/api/orders/{o['id']}/override-requests").json()
    assert (
        admin_client.post(f"/api/override-requests/{req['id']}/approve", json={"reason": "Client fidèle"}).status_code
        == 200
    )
    assert cashier_client.post(f"/api/orders/{o['id']}/confirm-payment").status_code == 200
    assert account(cashier_client, customer)["balance"] == "-13324.00"
    return o


def test_no_cash_refund_while_the_customer_is_in_debt(
    agent_client, cashier_client, manager_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = _order_in_debt(agent_client, cashier_client, admin_client, db, customer)
    assert (
        manager_client.post(
            f"/api/orders/{o['id']}/reduce", json={"new_quantity_m3": "1.00", "reason": "Moins"}
        ).status_code
        == 200
    )

    (d,) = admin_client.get("/api/refund-decisions").json()
    assert (d["amount"], d["cash_refund_allowed"]) == ("11662.00", False)
    r = admin_client.post(f"/api/refund-decisions/{d['id']}/cash")
    assert (r.status_code, r.json()) == (409, {"detail": "refund_while_in_debt"})
    assert cashier_client.get("/api/refunds", params={"pending": "true"}).json() == []

    # The credit goes against the Debt instead.
    assert admin_client.post(f"/api/refund-decisions/{d['id']}/credit").status_code == 200
    assert account(cashier_client, customer)["balance"] == "-1662.00"


def test_no_cash_refund_of_a_cancelled_payment_that_would_push_the_customer_into_debt(
    agent_client, cashier_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    _order_in_debt(agent_client, cashier_client, admin_client, db, customer)
    o2 = make_order(agent_client, db, customer)
    cashier_client.post(f"/api/orders/{o2['id']}/payments", json={"method": "cash", "amount": "20000.00"})
    assert agent_client.post(f"/api/orders/{o2['id']}/cancel", json={"reason": "Annulé"}).status_code == 200
    assert account(cashier_client, customer)["balance"] == "6676.00"

    (d,) = admin_client.get("/api/refund-decisions").json()
    assert d["cash_refund_allowed"] is False
    r = admin_client.post(f"/api/refund-decisions/{d['id']}/cash")
    assert (r.status_code, r.json()) == (409, {"detail": "refund_while_in_debt"})


def test_cash_refund_allowed_without_debt(
    agent_client, cashier_client, manager_client, admin_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    manager_client.post(f"/api/orders/{o['id']}/reduce", json={"new_quantity_m3": "1.00", "reason": "Moins"})
    (d,) = admin_client.get("/api/refund-decisions").json()
    assert d["cash_refund_allowed"] is True
    assert admin_client.post(f"/api/refund-decisions/{d['id']}/cash").status_code == 200
