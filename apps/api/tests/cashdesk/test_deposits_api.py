from decimal import Decimal

import pytest
from conftest import client_as, make_user
from helpers import deposit

from oualimp.modules.cashdesk import deposits as deposits_service
from oualimp.modules.cashdesk.models import DepositMethod
from oualimp.modules.identity import CurrentUser, Role


def test_deposit_credits_account_and_numbers_receipt(db, customer, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    cashier_client = client_as(db, Role.CASHIER)  # sessions are time-bound: log in after moving the clock
    r = deposit(cashier_client, customer)
    assert r.status_code == 201
    d = r.json()
    assert (d["number"], d["balance_after"], d["customer_name"]) == (
        "RC-2026-000001",
        "15000.00",
        customer.display_name,
    )
    assert (d["amount"], d["method"], d["cashier_name"], d["cancelled_at"]) == ("15000.00", "cash", "Cashier", None)
    entry = cashier_client.get(f"/api/customers/{customer.id}/account").json()["entries"][0]
    assert (entry["kind"], entry["label"], entry["amount"]) == ("deposit", "RC-2026-000001", "15000.00")
    assert (entry["ref_type"], entry["ref_id"]) == ("deposit", d["id"])  # the statement links to the receipt
    assert deposit(cashier_client, customer).json()["number"] == "RC-2026-000002"


@pytest.mark.parametrize(
    "extra,code",
    [
        ({"method": "cheque", "bank": "BNA"}, "reference_required"),
        ({"method": "cheque", "reference": "123"}, "bank_required"),
    ],
)
def test_method_details_required(cashier_client, customer, extra, code):
    assert deposit(cashier_client, customer, **extra).json() == {"detail": code}


def test_blank_reference_counts_as_missing(cashier_client, customer):
    r = deposit(cashier_client, customer, method="cheque", reference="   ", bank="BNA")
    assert r.json() == {"detail": "reference_required"}


@pytest.mark.parametrize("method", ["transfer", "card", "bank_deposit"])
def test_a_top_up_is_cash_or_cheque_only(cashier_client, customer, method):
    """ADR 0004: past transfer/card/bank Deposits stay in history, but no new Top-up takes them."""
    r = deposit(cashier_client, customer, method=method, reference="VIR-1", bank="BNA")
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})


def test_control_characters_refused(cashier_client, customer):
    assert deposit(cashier_client, customer, note="a\x00b").json() == {"detail": "invalid_request"}


def test_failed_deposit_leaves_no_gap(cashier_client, customer):
    deposit(cashier_client, customer, method="cheque")  # refused
    assert deposit(cashier_client, customer).json()["number"].endswith("000001")


@pytest.mark.parametrize("amount", ["0", "-5", "1.001", "1000000000000.00"])
def test_bad_amounts(cashier_client, customer, amount):
    assert deposit(cashier_client, customer, amount=amount).json() == {"detail": "invalid_request"}


def test_inactive_customer_refused(cashier_client, db, customer):
    customer.active = False
    db.flush()
    assert deposit(cashier_client, customer).json() == {"detail": "customer_inactive"}


def test_unknown_customer(cashier_client, customer):
    r = cashier_client.post(
        "/api/deposits",
        json={"customer_id": "00000000-0000-4000-8000-000000000000", "method": "cash", "amount": "1.00"},
    )
    assert (r.status_code, r.json()) == (404, {"detail": "customer_not_found"})


def test_agent_cannot_record_deposit(agent_client, customer):
    assert deposit(agent_client, customer).json() == {"detail": "forbidden_role"}


def test_manager_cannot_record_deposit(manager_client, customer):
    assert deposit(manager_client, customer).json() == {"detail": "forbidden_role"}


def test_receipt(cashier_client, customer):
    d = deposit(cashier_client, customer, method="cheque", reference="0012", bank="BNA").json()
    rc = cashier_client.get(f"/api/deposits/{d['id']}/receipt").json()
    assert rc["company_name"] == "OualiMP" and rc["customer"]["display_name"] == customer.display_name
    assert (rc["reference"], rc["bank"], rc["amount"], rc["number"]) == ("0012", "BNA", "15000.00", d["number"])
    assert rc["cancelled_at"] is None and rc["cashier_name"] == "Cashier"


def test_receipt_unknown_deposit(cashier_client):
    r = cashier_client.get("/api/deposits/00000000-0000-4000-8000-000000000000/receipt")
    assert (r.status_code, r.json()) == (404, {"detail": "deposit_not_found"})


def test_cashier_lists_only_own_deposits(cashier_client, cashier2_client, manager_client, agent_client, customer):
    mine = deposit(cashier_client, customer, amount="1.00").json()
    theirs = deposit(cashier2_client, customer, amount="2.00").json()
    assert [d["id"] for d in cashier_client.get("/api/deposits").json()] == [mine["id"]]
    assert [d["id"] for d in cashier2_client.get("/api/deposits").json()] == [theirs["id"]]
    assert [d["id"] for d in manager_client.get("/api/deposits").json()] == [mine["id"], theirs["id"]]
    r = cashier2_client.get(f"/api/deposits/{mine['id']}/receipt")
    assert (r.status_code, r.json()) == (404, {"detail": "deposit_not_found"})
    assert manager_client.get(f"/api/deposits/{mine['id']}/receipt").status_code == 200
    assert agent_client.get("/api/deposits").json() == {"detail": "forbidden_role"}


def test_list_filters_by_customer(cashier_client, db, customer):
    from oualimp.modules.customers import Customer, CustomerKind

    other = Customer(kind=CustomerKind.INDIVIDUAL, name="Autre Client")
    db.add(other)
    db.flush()
    a = deposit(cashier_client, customer).json()
    deposit(cashier_client, other)
    rows = cashier_client.get(f"/api/deposits?customer_id={customer.id}").json()
    assert [d["id"] for d in rows] == [a["id"]]


def test_list_defaults_to_today_and_is_oldest_first(db, customer, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    cashier_client = client_as(db, Role.CASHIER)
    first = deposit(cashier_client, customer).json()
    freezer.tick(60)
    second = deposit(cashier_client, customer).json()
    assert [d["id"] for d in cashier_client.get("/api/deposits").json()] == [first["id"], second["id"]]
    assert cashier_client.get("/api/deposits?day=2026-11-17").json() == []


def test_deposit_just_after_algiers_midnight(db, customer, freezer):
    freezer.move_to("2026-12-31T23:30:00Z")
    cashier_client = client_as(db, Role.CASHIER)
    assert deposit(cashier_client, customer).json()["number"] == "RC-2027-000001"
    assert len(cashier_client.get("/api/deposits?day=2027-01-01").json()) == 1
    assert cashier_client.get("/api/deposits?day=2026-12-31").json() == []


def test_cash_needs_no_reference_or_bank(cashier_client, customer):
    r = deposit(cashier_client, customer, method="cash")
    assert (r.status_code, r.json()["reference"], r.json()["bank"]) == (201, None, None)


def test_guard_cannot_list_deposits(guard_client):
    assert guard_client.get("/api/deposits").json() == {"detail": "forbidden_role"}


@pytest.mark.parametrize("amount", ["150.000", "1.000"])
def test_deposit_amount_with_three_decimals_refused(cashier_client, customer, amount):
    r = deposit(cashier_client, customer, amount=amount)
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})


def test_deposit_and_cancel_take_cashier_then_account_then_number(db, customer, monkeypatch):
    """Lock order cashier -> account -> number counter -> audit, so Plan 3 cannot deadlock with it."""
    calls: list[str] = []
    for name in ("lock_cashier", "lock_account", "next_number"):
        real = getattr(deposits_service, name)

        def spy(*a, _real=real, _name=name, **kw):
            calls.append(_name)
            return _real(*a, **kw)

        monkeypatch.setattr(deposits_service, name, spy)
    user = make_user(db, username="lockorder", role=Role.CASHIER)
    actor = CurrentUser(
        id=user.id, username=user.username, full_name=user.full_name, role=user.role, plant_ids=frozenset()
    )
    d = deposits_service.record_deposit(
        db,
        customer_id=customer.id,
        method=DepositMethod.CASH,
        amount=Decimal("5"),
        reference=None,
        bank=None,
        note=None,
        actor=actor,
    )
    assert calls[:3] == ["lock_cashier", "lock_account", "next_number"]
    calls.clear()
    deposits_service.cancel_deposit(db, d.id, reason="erreur", actor=actor)
    assert calls == ["lock_cashier", "lock_account"]
