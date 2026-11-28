"""Order Payments (ADR 0004): pay a charge in one or more payments; the last one confirms it."""

from sqlalchemy import select

from concrete.helpers import confirmed_order, make_order
from oualimp.modules.audit import AuditEvent

TOTAL = "23324.00"  # make_order: collected 2 m3 B25 + Plastifiant, no pump
INCREASE = "11662.00"  # 1.00 m3 more on confirmed_order's 2.00 m3


def pay(c, o, amount, method="cash", **kw):
    return c.post(f"/api/orders/{o['id']}/payments", json={"method": method, "amount": amount} | kw)


def account(c, customer) -> dict:
    return c.get(f"/api/customers/{customer.id}/account").json()


def test_two_payments_confirm_the_order_at_the_second(cashier_client, agent_client, db, customer, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    o = make_order(agent_client, db, customer)

    r = pay(cashier_client, o, "10000.00", method="cheque", reference="CH-1", bank="BNA")
    assert r.status_code == 201, r.json()
    first = r.json()
    assert first["confirmation"] is None
    p = first["payment"]
    assert (p["order_number"], p["method"], p["amount"], p["charge_ttc"], p["left_after"]) == (
        o["number"],
        "cheque",
        "10000.00",
        TOTAL,
        "13324.00",
    )
    assert p["number"].startswith("RC-2026-")
    assert cashier_client.get(f"/api/orders/{o['id']}").json()["status"] == "awaiting_payment"
    prev = cashier_client.get(f"/api/orders/{o['id']}/payment").json()
    assert (prev["paid"], prev["left_to_pay"]) == ("10000.00", "13324.00")

    r = pay(cashier_client, o, "13324.00")
    assert r.status_code == 201, r.json()
    second = r.json()
    assert second["payment"]["left_after"] == "0.00"
    assert second["confirmation"]["status"] == "open"
    assert second["confirmation"]["balance_after"] == "0.00"
    assert cashier_client.get(f"/api/orders/{o['id']}").json()["status"] == "open"

    acc = account(cashier_client, customer)
    assert acc["balance"] == "0.00"
    kinds = sorted((e["kind"], e["amount"]) for e in acc["entries"])
    assert kinds == [("order_charge", "-23324.00"), ("order_payment", "10000.00"), ("order_payment", "13324.00")]
    assert [x["number"] for x in cashier_client.get(f"/api/orders/{o['id']}/payments").json()] == [
        first["payment"]["number"],
        second["payment"]["number"],
    ]


def test_overpaying_is_refused_and_posts_nothing(cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    r = pay(cashier_client, o, "23324.01")
    assert (r.status_code, r.json()) == (409, {"detail": "amount_exceeds_left_to_pay"})
    assert account(cashier_client, customer)["entries"] == []


def test_a_customer_in_debt_can_still_pay_in_full(cashier_client, admin_client, agent_client, db, customer):
    """A full payment confirms whatever the balance: an Override only matters for what is left unpaid."""
    o1 = make_order(agent_client, db, customer)
    assert admin_client.post(f"/api/orders/{o1['id']}/override", json={"reason": "Accord"}).status_code == 201
    assert cashier_client.post(f"/api/orders/{o1['id']}/confirm-payment").status_code == 200  # -23324.00
    o2 = make_order(agent_client, db, customer)
    r = pay(cashier_client, o2, TOTAL)
    assert r.status_code == 201, r.json()
    assert r.json()["confirmation"]["balance_after"] == "-23324.00"


def test_cheque_needs_reference_and_bank(cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    assert pay(cashier_client, o, "100.00", method="cheque").json() == {"detail": "reference_required"}
    assert pay(cashier_client, o, "100.00", method="cheque", reference="X").json() == {"detail": "bank_required"}


def test_transfer_is_not_an_order_payment_method(cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    assert pay(cashier_client, o, "100.00", method="transfer").status_code == 422


def test_only_a_cashier_pays(agent_client, manager_client, db, customer):
    o = make_order(agent_client, db, customer)
    assert pay(agent_client, o, "100.00").status_code == 403
    assert pay(manager_client, o, "100.00").status_code == 403


def test_paying_a_confirmed_order_is_refused(agent_client, cashier_client, db, customer):
    o = confirmed_order(agent_client, cashier_client, db, customer)
    assert pay(cashier_client, o, "100.00").json() == {"detail": "order_not_awaiting_payment"}


def test_paying_an_increase_in_full_applies_it(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    inc = agent_client.post(f"/api/orders/{o['id']}/increases", json={"quantity_m3": "1.00"}).json()
    assert inc["amount_ttc"] == INCREASE

    r = cashier_client.post(f"/api/order-increases/{inc['id']}/payments", json={"method": "cash", "amount": "5000.00"})
    assert (r.status_code, r.json()["confirmation"]) == (201, None)
    r = cashier_client.post(f"/api/order-increases/{inc['id']}/payments", json={"method": "cash", "amount": "6662.00"})
    assert r.status_code == 201, r.json()
    assert r.json()["payment"]["increase_id"] == inc["id"]
    assert r.json()["confirmation"] is not None
    assert cashier_client.get(f"/api/orders/{o['id']}").json()["quantity_m3"] == "3.00"


def test_queue_lists_orders_and_increases_with_what_is_left(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    confirmed = confirmed_order(agent_client, cashier_client, db, customer)
    freezer.move_to("2026-11-18T09:01:00Z")
    waiting = make_order(agent_client, db, customer)
    pay(cashier_client, waiting, "3324.00")
    freezer.move_to("2026-11-18T09:02:00Z")
    inc = agent_client.post(f"/api/orders/{confirmed['id']}/increases", json={"quantity_m3": "1.00"}).json()

    q = cashier_client.get("/api/cash-queue").json()
    rows = [(i["number"], i["increase_id"], i["total_ttc"], i["paid"], i["left_to_pay"]) for i in q]
    assert rows == [
        (waiting["number"], None, TOTAL, "3324.00", "20000.00"),
        (confirmed["number"], inc["id"], INCREASE, "0.00", INCREASE),
    ]
    assert q[0]["customer_name"] == customer.display_name


def test_receipt_and_day_list(agent_client, cashier_client, cashier2_client, db, customer, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    o = make_order(agent_client, db, customer)
    p = pay(cashier_client, o, "1000.00").json()["payment"]

    rec = cashier_client.get(f"/api/order-payments/{p['id']}/receipt").json()
    assert (rec["number"], rec["order_number"], rec["charge_ttc"], rec["amount"], rec["left_after"]) == (
        p["number"],
        o["number"],
        TOTAL,
        "1000.00",
        "22324.00",
    )
    assert rec["customer"]["display_name"] == customer.display_name
    assert cashier2_client.get(f"/api/order-payments/{p['id']}/receipt").status_code == 404  # another Cashier's
    assert [x["id"] for x in cashier_client.get("/api/order-payments").json()] == [p["id"]]
    assert cashier2_client.get("/api/order-payments").json() == []


def test_receipt_numbers_are_shared_with_deposits(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    d = cashier_client.post(
        "/api/deposits", json={"customer_id": str(customer.id), "method": "cash", "amount": "50.00"}
    ).json()
    o = make_order(agent_client, db, customer)
    p = pay(cashier_client, o, "1000.00").json()["payment"]
    assert int(p["number"].rsplit("-", 1)[1]) == int(d["number"].rsplit("-", 1)[1]) + 1


def test_payment_is_audited(agent_client, cashier_client, db, customer):
    o = make_order(agent_client, db, customer)
    p = pay(cashier_client, o, TOTAL).json()["payment"]
    ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "order_payment.recorded")).one()
    assert (ev.data["number"], ev.data["order"], ev.data["amount"], ev.data["left_after"]) == (
        p["number"],
        o["number"],
        TOTAL,
        "0.00",
    )


def test_closed_cash_desk_refuses_payments(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    o = make_order(agent_client, db, customer)
    assert cashier_client.post("/api/cash-closings", json={"counted_cash": "0.00"}).status_code == 201
    assert pay(cashier_client, o, "100.00").json() == {"detail": "cash_desk_closed"}


def top_up(c, customer, amount):
    r = c.post("/api/deposits", json={"customer_id": str(customer.id), "method": "cash", "amount": amount})
    assert r.status_code == 201, r.json()


def test_account_debit_and_cash_confirm_the_order_and_empty_the_balance(agent_client, cashier_client, db, customer):
    top_up(cashier_client, customer, "10000.00")
    o = make_order(agent_client, db, customer)
    assert cashier_client.get(f"/api/orders/{o['id']}/payment").json()["available_balance"] == "10000.00"

    r = pay(cashier_client, o, "10000.00", method="account_debit")
    assert r.status_code == 201, r.json()
    assert (r.json()["payment"]["method"], r.json()["payment"]["left_after"]) == ("account_debit", "13324.00")
    assert r.json()["confirmation"] is None
    prev = cashier_client.get(f"/api/orders/{o['id']}/payment").json()
    assert (prev["paid"], prev["available_balance"]) == ("10000.00", "0.00")

    r = pay(cashier_client, o, "13324.00")
    assert r.json()["confirmation"]["status"] == "open"

    acc = account(cashier_client, customer)
    assert acc["balance"] == "0.00"
    kinds = sorted((e["kind"], e["amount"]) for e in acc["entries"])  # the Account Debit posts no entry
    assert kinds == [("deposit", "10000.00"), ("order_charge", "-23324.00"), ("order_payment", "13324.00")]


def test_account_debit_over_the_available_balance_is_refused(agent_client, cashier_client, db, customer):
    top_up(cashier_client, customer, "10000.00")
    o = make_order(agent_client, db, customer)
    r = pay(cashier_client, o, "10000.01", method="account_debit")
    assert (r.status_code, r.json()) == (409, {"detail": "insufficient_balance"})
    assert cashier_client.get(f"/api/orders/{o['id']}/payments").json() == []


def test_account_debit_never_takes_a_balance_in_debt_lower(agent_client, cashier_client, admin_client, db, customer):
    o1 = make_order(agent_client, db, customer)
    assert admin_client.post(f"/api/orders/{o1['id']}/override", json={"reason": "Accord"}).status_code == 201
    assert cashier_client.post(f"/api/orders/{o1['id']}/confirm-payment").status_code == 200  # -23324.00
    o2 = make_order(agent_client, db, customer)
    assert cashier_client.get(f"/api/orders/{o2['id']}/payment").json()["available_balance"] == "0.00"
    assert pay(cashier_client, o2, "1.00", method="account_debit").json() == {"detail": "insufficient_balance"}


def test_a_top_up_used_by_a_pending_account_debit_cannot_be_cancelled(agent_client, cashier_client, db, customer):
    """Otherwise the Order would still count the debit as paid with no money behind it, and its last
    payment would confirm it into Debt."""
    r = cashier_client.post(
        "/api/deposits", json={"customer_id": str(customer.id), "method": "cash", "amount": "10000.00"}
    )
    d = r.json()
    o = make_order(agent_client, db, customer)
    assert pay(cashier_client, o, "6000.00", method="account_debit").status_code == 201

    r = cashier_client.post(f"/api/deposits/{d['id']}/cancel", json={"reason": "Erreur de saisie"})
    assert (r.status_code, r.json()) == (409, {"detail": "top_up_in_use"})
    assert account(cashier_client, customer)["balance"] == "10000.00"


def test_money_paid_toward_another_unconfirmed_order_is_not_available(agent_client, cashier_client, db, customer):
    """Cash paid on one Order sits on the balance until that Order is confirmed: it is not the Customer's to spend."""
    top_up(cashier_client, customer, "5000.00")
    o1 = make_order(agent_client, db, customer)
    o2 = make_order(agent_client, db, customer)
    assert pay(cashier_client, o1, "3000.00", method="account_debit").status_code == 201
    assert pay(cashier_client, o1, "8000.00").status_code == 201  # cash on o1: balance 13000.00

    assert cashier_client.get(f"/api/orders/{o2['id']}/payment").json()["available_balance"] == "2000.00"
    assert pay(cashier_client, o2, "2000.01", method="account_debit").json() == {"detail": "insufficient_balance"}
    assert pay(cashier_client, o2, "2000.00", method="account_debit").status_code == 201
