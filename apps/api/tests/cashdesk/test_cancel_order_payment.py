"""Cancelling an Order Payment (ADR 0004): the Cashier the same day on an unconfirmed Order, otherwise an Admin."""

from conftest import client_as
from sqlalchemy import select

from concrete.helpers import make_order
from oualimp.config import get_settings
from oualimp.modules.audit import AuditEvent
from oualimp.modules.identity import Role

TOTAL = "23324.00"  # make_order


def pay(c, o, amount, method="cash", **kw):
    r = c.post(f"/api/orders/{o['id']}/payments", json={"method": method, "amount": amount} | kw)
    assert r.status_code == 201, r.text
    return r.json()["payment"]


def cancel(c, p, reason="Erreur de montant"):
    return c.post(f"/api/order-payments/{p['id']}/cancel", json={"reason": reason})


def account(c, customer) -> dict:
    return c.get(f"/api/customers/{customer.id}/account").json()


def test_cashier_cancels_todays_payment_on_an_unconfirmed_order(cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    p = pay(cashier_client, o, "5000.00")

    r = cancel(cashier_client, p)
    assert r.status_code == 200, r.text
    assert r.json()["cancelled_at"] is not None and r.json()["cancel_reason"] == "Erreur de montant"

    acc = account(cashier_client, customer)
    assert acc["balance"] == "0.00"
    rev = acc["entries"][0]
    assert (rev["kind"], rev["amount"], rev["label"], rev["note"]) == (
        "reversal",
        "-5000.00",
        p["number"],
        "Erreur de montant",
    )
    prev = cashier_client.get(f"/api/orders/{o['id']}/payment").json()
    assert (prev["paid"], prev["left_to_pay"]) == ("0.00", TOTAL)
    assert cashier_client.get(f"/api/order-payments/{p['id']}/receipt").json()["cancelled_at"] is not None
    assert cashier_client.get("/api/cash-closings/preview").json()["cash_order_payments"] == "0.00"

    ev = db.scalars(select(AuditEvent).order_by(AuditEvent.seq.desc())).first()
    assert (ev.action, ev.entity_type, str(ev.entity_id), ev.actor_name) == (
        "order_payment.cancelled",
        "order_payment",
        p["id"],
        "cashier",
    )
    assert ev.data == {
        "number": p["number"],
        "order": o["number"],
        "method": "cash",
        "amount": "5000.00",
        "reason": "Erreur de montant",
        "order_reopened": False,
        "increase_reopened": False,
    }
    assert cancel(cashier_client, p).json() == {"detail": "already_cancelled"}


def test_cashier_cannot_cancel_after_closing_or_once_confirmed(cashier_client, agent_client, db, customer):
    o1 = make_order(agent_client, db, customer)
    full = pay(cashier_client, o1, TOTAL)  # confirms o1
    r = cancel(cashier_client, full)
    assert (r.status_code, r.json()) == (403, {"detail": "cancel_not_allowed"})

    o2 = make_order(agent_client, db, customer)
    part = pay(cashier_client, o2, "1000.00")
    assert cashier_client.post("/api/cash-closings", json={"counted_cash": "24324.00"}).status_code == 201
    assert cancel(cashier_client, part).json() == {"detail": "cancel_not_allowed"}
    assert account(cashier_client, customer)["balance"] == "1000.00"  # nothing reversed


def test_cashier_cannot_cancel_yesterdays_payment(db, agent_client, customer, freezer, monkeypatch):
    monkeypatch.setattr(get_settings(), "session_idle_minutes", 10_000)  # the clock jumps within this test
    freezer.move_to("2026-11-18T20:00:00Z")
    cashier_client = client_as(db, Role.CASHIER)
    p = pay(cashier_client, make_order(agent_client, db, customer), "1000.00")
    freezer.move_to("2026-11-18T23:30:00Z")  # 00:30 on the 19th in Algiers
    assert cancel(cashier_client, p).json() == {"detail": "cancel_not_allowed"}


def test_another_cashiers_payment_is_not_found_and_manager_may_not_cancel(
    cashier_client, cashier2_client, manager_client, agent_client, db, customer
):
    p = pay(cashier_client, make_order(agent_client, db, customer), "1000.00")
    r = cancel(cashier2_client, p)
    assert (r.status_code, r.json()) == (404, {"detail": "order_payment_not_found"})
    assert cancel(manager_client, p).json() == {"detail": "forbidden_role"}
    assert cancel(agent_client, p).json() == {"detail": "forbidden_role"}


def test_reason_is_required(cashier_client, agent_client, db, customer):
    p = pay(cashier_client, make_order(agent_client, db, customer), "1000.00")
    for bad in ("ab", "   ", "x" * 501):
        assert cancel(cashier_client, p, bad).json() == {"detail": "invalid_request"}


def test_admin_cancelling_a_payment_of_a_confirmed_order_reopens_it(
    cashier_client, cashier2_client, admin_client, agent_client, db, customer
):
    o = make_order(agent_client, db, customer)
    first = pay(cashier_client, o, "20000.00")
    pay(cashier_client, o, "3324.00")  # confirms
    assert cashier_client.post("/api/cash-closings", json={"counted_cash": TOTAL}).status_code == 201

    r = cancel(admin_client, first, "Chèque sans provision")
    assert r.status_code == 200, r.text
    got = cashier_client.get(f"/api/orders/{o['id']}").json()
    assert (got["status"], got["confirmed_at"]) == ("awaiting_payment", None)
    prev = cashier_client.get(f"/api/orders/{o['id']}/payment").json()
    assert (prev["paid"], prev["left_to_pay"]) == ("3324.00", "20000.00")

    acc = account(cashier_client, customer)
    assert acc["balance"] == "3324.00"  # the remaining payment, waiting for the Order
    kinds = sorted((e["kind"], e["amount"], e["label"]) for e in acc["entries"])
    assert kinds == [
        ("order_charge", "-23324.00", o["number"]),
        ("order_payment", "20000.00", first["number"]),
        ("order_payment", "3324.00", kinds[2][2]),
        ("reversal", "-20000.00", first["number"]),
        ("reversal", "23324.00", o["number"]),
    ]
    # The closing already taken keeps its snapshot.
    (closing,) = admin_client.get("/api/cash-closings").json()
    assert closing["cash_order_payments"] == TOTAL
    actions = [e.action for e in db.scalars(select(AuditEvent).order_by(AuditEvent.seq.desc())).all()[:2]]
    assert actions == ["order_payment.cancelled", "order.reopened"]
    # Paying again (at a desk still open) confirms it again, posting a fresh charge.
    assert pay(cashier2_client, o, "20000.00")["left_after"] == "0.00"
    assert cashier_client.get(f"/api/orders/{o['id']}").json()["status"] == "open"
    assert account(cashier_client, customer)["balance"] == "0.00"


def test_admin_cannot_cancel_once_something_was_withdrawn(cashier_client, admin_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    p = pay(cashier_client, o, TOTAL)
    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals", json={"quantity_m3": "1.00", "truck": "T1", "driver": "D1"}
    )
    assert w.status_code == 201, w.text
    r = cancel(admin_client, p)
    assert (r.status_code, r.json()) == (409, {"detail": "order_has_withdrawals"})
    assert account(cashier_client, customer)["balance"] == "0.00"
    # A cancelled Withdrawal does not count.
    agent_client.post(f"/api/withdrawals/{w.json()['id']}/cancel", json={"reason": "Erreur"})
    assert cancel(admin_client, p).status_code == 200


def test_admin_cannot_reopen_an_order_whose_quantity_changed(
    cashier_client, admin_client, agent_client, manager_client, db, customer
):
    o = make_order(agent_client, db, customer)
    p = pay(cashier_client, o, TOTAL)
    r = manager_client.post(f"/api/orders/{o['id']}/reduce", json={"new_quantity_m3": "1.00", "reason": "Moins"})
    assert r.status_code == 200, r.text
    assert cancel(admin_client, p).json() == {"detail": "charge_not_reopenable"}


def test_admin_cancels_an_account_debit_without_ledger_entry(cashier_client, admin_client, agent_client, db, customer):
    cashier_client.post("/api/deposits", json={"customer_id": str(customer.id), "method": "cash", "amount": "1000.00"})
    o = make_order(agent_client, db, customer)
    p = pay(cashier_client, o, "1000.00", method="account_debit")
    before = len(account(cashier_client, customer)["entries"])
    assert cancel(cashier_client, p).status_code == 200
    acc = account(cashier_client, customer)
    assert (len(acc["entries"]), acc["balance"]) == (before, "1000.00")
    assert cashier_client.get(f"/api/orders/{o['id']}/payment").json()["available_balance"] == "1000.00"


def test_admin_cancels_an_internal_payment_and_the_order_waits_again(admin_client, cashier_client, agent_client, db):
    o = make_order(agent_client, db, None, kind="internal", internal_recipient="Chantier interne")
    p = pay(cashier_client, o, "0.00", method="internal")
    assert cancel(cashier_client, p).json() == {"detail": "cancel_not_allowed"}  # confirmed at once
    assert cancel(admin_client, p).status_code == 200
    assert cashier_client.get(f"/api/orders/{o['id']}").json()["status"] == "awaiting_payment"


def test_cashier_is_told_cancel_not_allowed_even_when_the_order_has_withdrawals(
    cashier_client, agent_client, db, customer
):
    o = make_order(agent_client, db, customer)
    p = pay(cashier_client, o, TOTAL)
    body = {"quantity_m3": "1.00", "truck": "T1", "driver": "D1"}
    assert agent_client.post(f"/api/orders/{o['id']}/withdrawals", json=body).status_code == 201
    r = cancel(cashier_client, p)
    assert (r.status_code, r.json()) == (403, {"detail": "cancel_not_allowed"})


def test_cheques_of_closings_taken_before_the_breakdown_are_backfilled(cashier_client, customer, db):
    """Migration 0027 fills cheque_count/cheque_total of earlier closings from that day's cheques."""
    from sqlalchemy import text

    from helpers import deposit

    deposit(cashier_client, customer, method="cheque", reference="CH-1", bank="BNA", amount="400.00")
    c = cashier_client.post("/api/cash-closings", json={"counted_cash": "0.00"}).json()
    db.execute(text("update cash_closing set cheque_count = 0, cheque_total = 0 where id = :id"), {"id": c["id"]})
    import importlib.util
    import pathlib

    path = pathlib.Path(__file__).parents[2] / "alembic" / "versions" / "0027_cash_closing_breakdown.py"
    spec = importlib.util.spec_from_file_location("migration_0027", path)
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    db.execute(text(mig.BACKFILL_CHEQUES))
    (row,) = cashier_client.get("/api/cash-closings").json()
    assert (row["cheque_count"], row["cheque_total"]) == (1, "400.00")


INCREASE = "11662.00"  # 1.00 m3 more on make_order's 2.00 m3


def paid_increase(cashier_client, agent_client, db, customer):
    """A confirmed 2.00 m3 Order, then a 1.00 m3 increase paid in full (applied: 3.00 m3)."""
    o = make_order(agent_client, db, customer)
    base = pay(cashier_client, o, TOTAL)
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    r = cashier_client.post(f"/api/order-increases/{inc['id']}/payments", json={"method": "cash", "amount": INCREASE})
    assert r.json()["confirmation"] is not None, r.text
    assert agent_client.get(f"/api/orders/{o['id']}").json()["quantity_m3"] == "3.00"
    return o, base, inc, r.json()["payment"]


def test_admin_cancelling_an_applied_increase_payment_reopens_only_the_increase(
    cashier_client, admin_client, agent_client, db, customer
):
    o, _, inc, inc_pay = paid_increase(cashier_client, agent_client, db, customer)
    r = cancel(admin_client, inc_pay, "Chèque refusé")
    assert r.status_code == 200, r.text

    got = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (got["status"], got["quantity_m3"], got["total_ttc"]) == ("open", "2.00", TOTAL)
    assert got["pending_increase"]["id"] == inc["id"]
    prev = cashier_client.get(f"/api/order-increases/{inc['id']}/payment").json()
    assert (prev["paid"], prev["left_to_pay"]) == ("0.00", INCREASE)
    acc = account(cashier_client, customer)
    assert acc["balance"] == "0.00"
    assert ("reversal", INCREASE, o["number"]) in [(e["kind"], e["amount"], e["label"]) for e in acc["entries"]]
    assert db.scalars(select(AuditEvent.action).order_by(AuditEvent.seq.desc())).first() == "order_payment.cancelled"

    # Paying it again applies it again.
    r = cashier_client.post(f"/api/order-increases/{inc['id']}/payments", json={"method": "cash", "amount": INCREASE})
    assert r.json()["confirmation"] is not None, r.text
    assert agent_client.get(f"/api/orders/{o['id']}").json()["quantity_m3"] == "3.00"
    assert account(cashier_client, customer)["balance"] == "0.00"


def test_admin_cancelling_the_order_payment_after_an_increase_reopens_the_whole_order(
    cashier_client, admin_client, agent_client, db, customer
):
    o, base, _, _ = paid_increase(cashier_client, agent_client, db, customer)
    r = cancel(admin_client, base, "Chèque refusé")
    assert r.status_code == 200, r.text

    got = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (got["status"], got["quantity_m3"]) == ("awaiting_payment", "3.00")
    prev = cashier_client.get(f"/api/orders/{o['id']}/payment").json()
    # The increase is part of the Order now: its payment counts toward it, and only the cancelled one is left.
    assert (prev["total_ttc"], prev["paid"], prev["left_to_pay"]) == (got["total_ttc"], INCREASE, TOTAL)
    acc = account(cashier_client, customer)
    assert acc["balance"] == INCREASE  # the increase's payment, waiting for the Order
    reversals = sorted(e["amount"] for e in acc["entries"] if e["kind"] == "reversal")
    assert reversals == sorted([f"-{TOTAL}", "34986.00"])  # the payment, and both charges posted on the Order

    # Paying the rest confirms it again for its whole total.
    assert pay(cashier_client, o, TOTAL)["left_after"] == "0.00"
    assert agent_client.get(f"/api/orders/{o['id']}").json()["status"] == "open"
    assert account(cashier_client, customer)["balance"] == "0.00"


def test_cancelling_a_reopened_order_holds_what_was_paid_toward_it_once(
    cashier_client, admin_client, agent_client, db, customer
):
    o, base, _, _ = paid_increase(cashier_client, agent_client, db, customer)
    assert cancel(admin_client, base).status_code == 200
    assert agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Abandon"}).status_code == 200
    (dec,) = admin_client.get("/api/refund-decisions").json()
    assert (dec["amount"], dec["source"]) == (INCREASE, "cancellation")


def test_admin_cannot_reopen_while_an_increase_is_pending(cashier_client, admin_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    p = pay(cashier_client, o, TOTAL)
    agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"})
    assert cancel(admin_client, p).json() == {"detail": "increase_pending"}


def test_a_cancelled_increases_payment_cannot_be_cancelled(cashier_client, admin_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    pay(cashier_client, o, TOTAL)
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    r = cashier_client.post(f"/api/order-increases/{inc['id']}/payments", json={"method": "cash", "amount": "5000.00"})
    p = r.json()["payment"]
    assert agent_client.post(f"/api/order-increases/{inc['id']}/cancel").status_code == 200  # 5000.00 held
    assert cancel(admin_client, p).json() == {"detail": "charge_not_reopenable"}


def test_only_the_last_applied_increase_can_be_undone(cashier_client, admin_client, agent_client, db, customer):
    """Prices are rounded, so they are not exactly linear: taking an earlier increase back off would leave the
    Order a cent away from what the ledger charged. The last one applied always comes back exactly."""
    o, _, _, first_pay = paid_increase(cashier_client, agent_client, db, customer)
    inc2 = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    r = cashier_client.post(f"/api/order-increases/{inc2['id']}/payments", json={"method": "cash", "amount": INCREASE})
    second_pay = r.json()["payment"]

    r = cancel(admin_client, first_pay)
    assert (r.status_code, r.json()) == (409, {"detail": "increase_not_last"})
    assert agent_client.get(f"/api/orders/{o['id']}").json()["quantity_m3"] == "4.00"
    assert account(cashier_client, customer)["balance"] == "0.00"

    # The last one first: it waits for payment again, and is dropped before the earlier one is undone.
    assert cancel(admin_client, second_pay).status_code == 200
    assert agent_client.post(f"/api/order-increases/{inc2['id']}/cancel").status_code == 200
    assert cancel(admin_client, first_pay).status_code == 200
    got = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (got["quantity_m3"], got["total_ttc"]) == ("2.00", TOTAL)


def test_an_increase_payment_counting_toward_a_reopened_order_is_not_available_again(
    cashier_client, admin_client, agent_client, db, customer
):
    """Once the Order is reopened, its applied increase's payment counts toward it: spending that money
    again through an Account Debit would pay the Order twice with it and confirm it into Debt."""
    o, base, _, _ = paid_increase(cashier_client, agent_client, db, customer)
    assert cancel(admin_client, base).status_code == 200  # awaiting payment: 11 662.00 of 34 986.00 paid

    prev = cashier_client.get(f"/api/orders/{o['id']}/payment").json()
    assert (prev["paid"], prev["balance"], prev["available_balance"]) == (INCREASE, INCREASE, "0.00")
    r = cashier_client.post(f"/api/orders/{o['id']}/payments", json={"method": "account_debit", "amount": INCREASE})
    assert (r.status_code, r.json()) == (409, {"detail": "insufficient_balance"})
