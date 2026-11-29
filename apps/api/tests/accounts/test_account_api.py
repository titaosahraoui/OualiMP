from decimal import Decimal

from oualimp.modules.accounts import EntryKind, post_entry


def test_statement_has_running_balance_and_pages(agent_client, db, customer):
    for a in ("100.00", "-30.00", "50.00"):
        post_entry(db, customer_id=customer.id, kind=EntryKind.ADJUSTMENT, amount=Decimal(a), actor=None)
    first = agent_client.get(f"/api/customers/{customer.id}/account?limit=2").json()
    assert (first["balance"], first["debt"]) == ("120.00", "0.00")
    assert [e["balance_after"] for e in first["entries"]] == ["120.00", "70.00"]
    rest = agent_client.get(f"/api/customers/{customer.id}/account?limit=2&cursor={first['next_cursor']}").json()
    assert [e["balance_after"] for e in rest["entries"]] == ["100.00"] and rest["next_cursor"] is None


def test_debt_shown_when_negative(agent_client, db, customer):
    post_entry(db, customer_id=customer.id, kind=EntryKind.ORDER_CHARGE, amount=Decimal("-75.00"), actor=None)
    body = agent_client.get(f"/api/customers/{customer.id}/account").json()
    assert (body["balance"], body["debt"]) == ("-75.00", "75.00")
    assert body["entries"][0]["actor_name"] is None


def test_net_zero_balance_has_no_debt(agent_client, db, customer):
    for a in ("100.00", "-100.00"):
        post_entry(db, customer_id=customer.id, kind=EntryKind.ADJUSTMENT, amount=Decimal(a), actor=None)
    body = agent_client.get(f"/api/customers/{customer.id}/account").json()
    assert (body["balance"], body["debt"]) == ("0.00", "0.00")


def test_unknown_customer_is_404(agent_client):
    r = agent_client.get("/api/customers/00000000-0000-0000-0000-000000000000/account")
    assert (r.status_code, r.json()) == (404, {"detail": "customer_not_found"})


def test_limit_is_capped(agent_client, customer):
    assert agent_client.get(f"/api/customers/{customer.id}/account?limit=201").status_code == 422


def test_gate_guard_is_refused(guard_client, customer):
    assert guard_client.get(f"/api/customers/{customer.id}/account").status_code == 403


def test_cashier_and_manager_can_view(cashier_client, manager_client, customer):
    assert cashier_client.get(f"/api/customers/{customer.id}/account").status_code == 200
    assert manager_client.get(f"/api/customers/{customer.id}/account").status_code == 200


def test_statement_rejects_a_bad_cursor(agent_client, customer):
    r = agent_client.get(f"/api/customers/{customer.id}/account?cursor=nonsense")
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_cursor"})
