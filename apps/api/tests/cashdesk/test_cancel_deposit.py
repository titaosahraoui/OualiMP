import pytest
from conftest import client_as
from concrete.helpers import make_order
from helpers import cancel, deposit

from oualimp.config import get_settings
from oualimp.modules.identity import Role


def test_cancel_reverses_and_audits(cashier_client, admin_client, customer):
    d = deposit(cashier_client, customer).json()
    r = cancel(cashier_client, d)
    assert r.status_code == 200 and r.json()["cancelled_at"] is not None
    assert r.json()["cancel_reason"] == "Mauvais client"
    acct = cashier_client.get(f"/api/customers/{customer.id}/account").json()
    assert acct["balance"] == "0.00"
    assert acct["entries"][0]["kind"] == "reversal" and acct["entries"][0]["amount"] == "-15000.00"
    assert acct["entries"][0]["label"] == d["number"] and acct["entries"][0]["note"] == "Mauvais client"
    ev = admin_client.get("/api/admin/audit").json()["items"][0]
    assert (ev["action"], ev["entity_type"], ev["entity_id"], ev["actor_name"]) == (
        "deposit.cancelled",
        "deposit",
        d["id"],
        "cashier",
    )
    assert ev["data"] == {
        "number": d["number"],
        "amount": "15000.00",
        "method": "cash",
        "customer_id": str(customer.id),
        "reason": "Mauvais client",
    }
    assert cancel(cashier_client, d, "again").json() == {"detail": "already_cancelled"}
    assert cashier_client.get(f"/api/customers/{customer.id}/account").json()["balance"] == "0.00"


def test_cancelled_shows_in_list_and_receipt(cashier_client, customer):
    d = deposit(cashier_client, customer).json()
    cancel(cashier_client, d)
    assert cashier_client.get("/api/deposits").json()[0]["cancelled_at"] is not None
    assert cashier_client.get(f"/api/deposits/{d['id']}/receipt").json()["cancelled_at"] is not None


def test_cancelled_number_is_not_reused(cashier_client, customer):
    d = deposit(cashier_client, customer).json()
    cancel(cashier_client, d, "erreur")
    assert deposit(cashier_client, customer).json()["number"].endswith("000002")


def test_reason_validated(cashier_client, customer):
    d = deposit(cashier_client, customer).json()
    for bad in ("ab", "x" * 501, "   ", "a\x07bcd"):
        assert cancel(cashier_client, d, bad).json() == {"detail": "invalid_request"}


def test_cancel_unknown_deposit(cashier_client):
    r = cashier_client.post("/api/deposits/00000000-0000-4000-8000-000000000000/cancel", json={"reason": "erreur"})
    assert (r.status_code, r.json()) == (404, {"detail": "deposit_not_found"})


def test_agent_cannot_cancel(agent_client, cashier_client, customer):
    d = deposit(cashier_client, customer).json()
    assert cancel(agent_client, d, "erreur").json() == {"detail": "forbidden_role"}


def test_cashier_cancelling_another_cashiers_deposit_sees_not_found_manager_can(
    cashier_client, cashier2_client, manager_client, customer
):
    d = deposit(cashier_client, customer).json()
    r = cancel(cashier2_client, d, "erreur")
    assert (r.status_code, r.json()) == (404, {"detail": "deposit_not_found"})  # same as the Receipt: no leak
    assert cancel(manager_client, d, "erreur").status_code == 200


def test_cashier_cannot_cancel_yesterdays_deposit_manager_can(db, customer, freezer, monkeypatch):
    monkeypatch.setattr(get_settings(), "session_idle_minutes", 10_000)  # the clock jumps within this test
    freezer.move_to("2026-11-18T20:00:00Z")
    cashier_client = client_as(db, Role.CASHIER)
    manager_client = client_as(db, Role.MANAGER)
    d = deposit(cashier_client, customer).json()
    freezer.move_to("2026-11-18T23:30:00Z")  # 00:30 on the 19th in Algiers
    assert cancel(cashier_client, d, "erreur").json() == {"detail": "cancel_not_allowed"}
    assert cancel(manager_client, d, "erreur").status_code == 200


def balance_of(c, customer) -> str:
    return c.get(f"/api/customers/{customer.id}/account").json()["balance"]


def debit_order_in_full(agent_client, cashier_client, db, customer) -> dict:
    """An Order of 23 324.00 paid entirely by Account Debit, so it is confirmed and charged."""
    o = make_order(agent_client, db, customer)
    r = cashier_client.post(f"/api/orders/{o['id']}/payments", json={"method": "account_debit", "amount": "23324.00"})
    assert r.status_code == 201, r.json()
    return o


def test_a_top_up_spent_on_a_confirmed_order_cannot_be_cancelled(agent_client, cashier_client, db, customer):
    """Otherwise the Order keeps its concrete, the cash leaves with the top-up and the Customer is in Debt
    without an Override (ADR 0004)."""
    d = deposit(cashier_client, customer, amount="23324.00").json()
    debit_order_in_full(agent_client, cashier_client, db, customer)

    r = cancel(cashier_client, d, "Erreur de saisie")
    assert (r.status_code, r.json()) == (409, {"detail": "top_up_in_use"})
    assert balance_of(cashier_client, customer) == "0.00"


def in_debt(agent_client, cashier_client, admin_client, db, customer) -> None:
    """The Customer owes 23 324.00: an Order confirmed unpaid under an Admin Override."""
    o = make_order(agent_client, db, customer)
    assert admin_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Accord"}).status_code == 201
    assert cashier_client.post(f"/api/orders/{o['id']}/confirm-payment").status_code == 200
    assert balance_of(cashier_client, customer) == "-23324.00"


def test_an_admin_may_cancel_a_top_up_that_went_against_a_debt(
    agent_client, cashier_client, admin_client, db, customer
):
    """Back to the Debt the Customer had before the top-up: no new Debt is created."""
    in_debt(agent_client, cashier_client, admin_client, db, customer)
    d = deposit(cashier_client, customer, amount="5000.00").json()

    assert cancel(admin_client, d, "Erreur de saisie").status_code == 200
    assert balance_of(cashier_client, customer) == "-23324.00"


def test_an_admin_cannot_cancel_a_top_up_spent_on_a_confirmed_order(
    agent_client, cashier_client, admin_client, db, customer
):
    d = deposit(cashier_client, customer, amount="23324.00").json()
    debit_order_in_full(agent_client, cashier_client, db, customer)

    assert cancel(admin_client, d, "Erreur de saisie").json() == {"detail": "top_up_in_use"}
    assert balance_of(cashier_client, customer) == "0.00"


def test_an_admin_cannot_cancel_a_top_up_backing_a_pending_account_debit(
    agent_client, cashier_client, admin_client, db, customer
):
    """Not below the balance before the top-up, yet the Order would count 2 500.00 paid with 2 000.00 behind it."""
    deposit(cashier_client, customer, amount="2000.00")
    d = deposit(cashier_client, customer, amount="500.00").json()
    o = make_order(agent_client, db, customer)
    r = cashier_client.post(f"/api/orders/{o['id']}/payments", json={"method": "account_debit", "amount": "2500.00"})
    assert r.status_code == 201, r.json()

    assert cancel(admin_client, d, "Erreur de saisie").json() == {"detail": "top_up_in_use"}
    assert balance_of(cashier_client, customer) == "2500.00"


def test_only_an_admin_may_cancel_a_top_up_that_went_against_a_debt(
    agent_client, cashier_client, manager_client, admin_client, db, customer
):
    in_debt(agent_client, cashier_client, admin_client, db, customer)
    d = deposit(cashier_client, customer, amount="5000.00").json()

    assert cancel(cashier_client, d, "Erreur de saisie").json() == {"detail": "top_up_in_use"}
    assert cancel(manager_client, d, "Erreur de saisie").json() == {"detail": "top_up_in_use"}
    assert balance_of(cashier_client, customer) == "-18324.00"


@pytest.mark.parametrize("decided_cash", [False, True], ids=["decision_pending", "cash_refund_queued"])
def test_an_admin_cannot_cancel_a_top_up_held_for_a_refund(
    agent_client, cashier_client, admin_client, db, customer, decided_cash
):
    """Issue #101. The top-up was spent by an Account Debit on an Order that was then cancelled: all that
    was paid toward it is held for the Customer (a pending Refund Decision, or a cash Refund queued at the
    desk). Taking the top-up back would leave the Account below what the company owes back."""
    d = deposit(cashier_client, customer, amount="1000.00").json()
    o = make_order(agent_client, db, customer)  # total 23 324.00, awaiting payment
    pay = f"/api/orders/{o['id']}/payments"
    assert cashier_client.post(pay, json={"method": "cash", "amount": "10000.00"}).status_code == 201
    assert cashier_client.post(pay, json={"method": "account_debit", "amount": "1000.00"}).status_code == 201
    r = agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Abandon du client"})
    assert r.status_code == 200, r.json()
    (decision,) = admin_client.get("/api/refund-decisions").json()
    assert (decision["source"], decision["amount"]) == ("cancellation", "11000.00")
    if decided_cash:
        assert admin_client.post(f"/api/refund-decisions/{decision['id']}/cash").status_code == 200

    assert cancel(admin_client, d, "Erreur de saisie").json() == {"detail": "top_up_in_use"}
    assert balance_of(cashier_client, customer) == "11000.00"
