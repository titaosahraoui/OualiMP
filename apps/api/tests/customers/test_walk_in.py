import uuid
from decimal import Decimal

import pytest
from conftest import client_as
from sqlalchemy import select

from oualimp.modules.audit import AuditEvent
from oualimp.modules.customers import Customer, CustomerError, CustomerKind, WalkInIn, find_or_create_walk_in
from oualimp.modules.identity import CurrentUser, Role

ACTOR = CurrentUser(
    id=uuid.uuid4(), username="agent", full_name="Agent", role=Role.COMMERCIAL_AGENT, plant_ids=frozenset()
)


def walk_in(db, **kw):
    data = {"kind": "individual", "name": "Karim", "phone": "0555123456"} | kw
    return find_or_create_walk_in(db, WalkInIn(**data), ACTOR)


def last_event(db) -> AuditEvent:
    return db.scalars(select(AuditEvent).order_by(AuditEvent.seq.desc())).first()


def test_walk_in_created_occasional_with_zero_credit(db):
    c = walk_in(db)
    assert (c.occasional, c.credit_limit, c.phone, c.display_name) == (True, Decimal("0.00"), "0555123456", "Karim")
    ev = last_event(db)
    assert (ev.action, ev.entity_id, ev.data["occasional"]) == ("customer.created", c.id, True)


def test_walk_in_reused_by_normalised_phone(db):
    first = walk_in(db)
    again = walk_in(db, phone="0555 12.34.56", name="K. Autre")
    assert again.id == first.id
    assert again.name == "Karim"


def test_walk_in_without_phone_always_new(db):
    assert walk_in(db, phone=None).id != walk_in(db, phone=None).id


def test_walk_in_inactive_not_reused(db):
    first = walk_in(db)
    first.active = False
    db.flush()
    assert walk_in(db).id != first.id


def test_walk_in_business_needs_company_name(db):
    with pytest.raises(CustomerError) as e:
        walk_in(db, kind="business", name=None)
    assert e.value.code == "company_name_required"
    assert walk_in(db, kind="business", name=None, company_name="Sarl X", phone=None).display_name == "Sarl X"


def test_walk_in_phone_of_regular_customer_refused(db):
    db.add(Customer(kind=CustomerKind.INDIVIDUAL, name="Ali", phone="0555123456"))
    db.flush()
    with pytest.raises(CustomerError) as e:
        walk_in(db)
    assert e.value.code == "walk_in_phone_is_customer"


def test_search_excludes_occasional_by_default(db, agent_client):
    walk_in(db)
    db.add(Customer(kind=CustomerKind.INDIVIDUAL, name="Karima"))
    db.flush()
    names = lambda q: [c["display_name"] for c in agent_client.get(f"/api/customers?q=Karim{q}").json()]  # noqa: E731
    assert names("") == ["Karima"]
    assert names("&occasional=include") == ["Karim", "Karima"]
    assert names("&occasional=only") == ["Karim"]
    found = agent_client.get("/api/customers?q=Karim&occasional=only").json()[0]
    assert found["occasional"] is True


def test_credit_limit_refused_while_occasional(db):
    c = walk_in(db)
    manager = client_as(db, Role.MANAGER)
    r = manager.put(f"/api/customers/{c.id}/credit-limit", json={"credit_limit": "1000.00"})
    assert (r.status_code, r.json()) == (403, {"detail": "occasional_credit_forbidden"})
    assert manager.put(f"/api/customers/{c.id}/credit-limit", json={"credit_limit": "0.00"}).status_code == 200


def test_promote_keeps_id_and_audits(db, agent_client):
    c = walk_in(db)
    r = agent_client.patch(f"/api/customers/{c.id}", json={"occasional": False, "nif": "000116001234567"})
    assert r.status_code == 200
    assert (r.json()["id"], r.json()["occasional"], r.json()["nif"]) == (str(c.id), False, "000116001234567")
    assert "customer.promoted" in [e.action for e in db.scalars(select(AuditEvent))]
    assert agent_client.patch(f"/api/customers/{c.id}", json={"occasional": True}).status_code == 422
