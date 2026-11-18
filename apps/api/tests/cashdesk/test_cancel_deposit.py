from conftest import client_as

from oualimp.config import get_settings
from oualimp.modules.identity import Role


def deposit(c, customer, **kw):
    return c.post("/api/deposits", json={"customer_id": str(customer.id), "method": "cash", "amount": "15000.00"} | kw)


def cancel(c, d, reason="Mauvais client"):
    return c.post(f"/api/deposits/{d['id']}/cancel", json={"reason": reason})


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


def test_cashier_cannot_cancel_another_cashiers_deposit_manager_can(
    cashier_client, cashier2_client, manager_client, customer
):
    d = deposit(cashier_client, customer).json()
    r = cancel(cashier2_client, d, "erreur")
    assert (r.status_code, r.json()) == (403, {"detail": "cancel_not_allowed"})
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
