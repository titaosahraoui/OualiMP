from decimal import Decimal

import pytest
from conftest import set_ceiling

from oualimp.modules.identity import Role


def audited(admin_client):
    return [
        e for e in admin_client.get("/api/admin/audit").json()["items"] if e["action"] == "customer.credit_limit_changed"
    ]


def test_limit_up_to_ceiling(db, agent_client, customer):
    set_ceiling(db, Role.COMMERCIAL_AGENT, "100000.00")
    url = f"/api/customers/{customer.id}/credit-limit"
    assert agent_client.put(url, json={"credit_limit": "100000.00"}).json()["credit_limit"] == "100000.00"
    r = agent_client.put(url, json={"credit_limit": "100000.01"})
    assert (r.status_code, r.json()) == (403, {"detail": "credit_limit_above_ceiling"})


def test_cashier_cannot_set_limit(cashier_client, customer):
    r = cashier_client.put(f"/api/customers/{customer.id}/credit-limit", json={"credit_limit": "1.00"})
    assert r.json() == {"detail": "forbidden_role"}


def test_admin_is_unlimited(admin_client, customer):
    r = admin_client.put(f"/api/customers/{customer.id}/credit-limit", json={"credit_limit": "999999999999.99"})
    assert r.status_code == 200


def test_agent_may_lower_a_higher_limit(db, agent_client, customer):
    customer.credit_limit = Decimal("500000")
    set_ceiling(db, Role.COMMERCIAL_AGENT, "100000.00")
    r = agent_client.put(f"/api/customers/{customer.id}/credit-limit", json={"credit_limit": "0"})
    assert (r.status_code, r.json()["credit_limit"]) == (200, "0.00")


def test_limit_change_is_audited_once(admin_client, customer):
    for _ in range(2):
        admin_client.put(f"/api/customers/{customer.id}/credit-limit", json={"credit_limit": "250000.00"})
    events = audited(admin_client)
    assert len(events) == 1 and events[0]["data"] == {"from": "0.00", "to": "250000.00", "ceiling": None}


def test_audit_records_the_setters_ceiling(db, agent_client, admin_client, customer):
    set_ceiling(db, Role.COMMERCIAL_AGENT, "100000.00")
    agent_client.put(f"/api/customers/{customer.id}/credit-limit", json={"credit_limit": "5"})
    assert audited(admin_client)[0]["data"] == {"from": "0.00", "to": "5.00", "ceiling": "100000.00"}


@pytest.mark.parametrize("bad", ["-1", "1.001", "1000000000000.00", "abc"])
def test_limit_rejects_bad_amounts(admin_client, customer, bad):
    r = admin_client.put(f"/api/customers/{customer.id}/credit-limit", json={"credit_limit": bad})
    assert r.json() == {"detail": "invalid_request"}


def test_limit_on_unknown_customer_and_inactive_customer(admin_client, customer):
    r = admin_client.put("/api/customers/00000000-0000-0000-0000-000000000000/credit-limit", json={"credit_limit": "1"})
    assert (r.status_code, r.json()) == (404, {"detail": "customer_not_found"})
    customer.active = False
    r = admin_client.put(f"/api/customers/{customer.id}/credit-limit", json={"credit_limit": "1"})
    assert r.status_code == 200


@pytest.mark.parametrize("bad", ["150.000", "1.000", "150000.500", "0.001"])
def test_more_than_two_decimals_refused_even_with_trailing_zeros(admin_client, customer, bad):
    r = admin_client.put(f"/api/customers/{customer.id}/credit-limit", json={"credit_limit": bad})
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})


@pytest.mark.parametrize(
    ("good", "stored"), [("150000", "150000.00"), ("150000.5", "150000.50"), ("150000.50", "150000.50")]
)
def test_up_to_two_decimals_accepted(admin_client, customer, good, stored):
    r = admin_client.put(f"/api/customers/{customer.id}/credit-limit", json={"credit_limit": good})
    assert (r.status_code, r.json()["credit_limit"]) == (200, stored)
