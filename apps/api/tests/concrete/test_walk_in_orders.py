from sqlalchemy import func, select

from concrete.helpers import make_order, order_body, priced_plant, set_discount_ceiling
from oualimp.modules.customers import Customer, CustomerKind
from oualimp.modules.identity import Role

KARIM = {"kind": "individual", "name": "Karim", "phone": "0555123456"}


def occasional_count(db) -> int:
    return db.scalar(select(func.count()).select_from(Customer).where(Customer.occasional))


def test_sale_on_walk_in_creates_occasional_customer(agent_client, db):
    o = make_order(agent_client, db, None, walk_in=KARIM)
    assert (o["customer_name"], o["customer_occasional"], o["customer_returning"]) == ("Karim", True, False)
    assert agent_client.get(f"/api/customers/{o['customer_id']}/account").json()["balance"] == "0.00"


def test_regular_customer_order_is_not_occasional(agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    assert (o["customer_occasional"], o["customer_returning"]) == (False, False)


def test_second_order_same_phone_is_returning(agent_client, db):
    first = make_order(agent_client, db, None, walk_in=KARIM)
    second = make_order(agent_client, db, None, walk_in=KARIM | {"phone": "0555 12 34 56"})
    assert second["customer_id"] == first["customer_id"]
    assert second["customer_returning"] is True
    assert agent_client.get(f"/api/orders/{first['id']}").json()["customer_returning"] is True


def test_walk_in_and_customer_id_conflict(agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    r = agent_client.post("/api/orders", json=order_body(plant, b25, customer, walk_in=KARIM))
    assert (r.status_code, r.json()) == (422, {"detail": "walk_in_conflict"})


def test_walk_in_on_internal_order_refused(agent_client, db):
    plant, b25, _ = priced_plant(db)
    body = order_body(plant, b25, None, kind="internal", internal_recipient="Chantier interne", walk_in=KARIM)
    r = agent_client.post("/api/orders", json=body)
    assert (r.status_code, r.json()) == (422, {"detail": "walk_in_not_allowed"})


def test_refused_walk_in_order_leaves_no_customer(agent_client, db):
    set_discount_ceiling(db, Role.COMMERCIAL_AGENT, "5.00")
    plant, b25, _ = priced_plant(db)
    r = agent_client.post("/api/orders", json=order_body(plant, b25, None, walk_in=KARIM, discount_pct="10.00"))
    assert (r.status_code, r.json()) == (403, {"detail": "discount_above_ceiling"})
    assert occasional_count(db) == 0


def test_walk_in_phone_of_regular_customer_returns_409(agent_client, db):
    db.add(Customer(kind=CustomerKind.INDIVIDUAL, name="Ali", phone="0555123456"))
    db.flush()
    plant, b25, _ = priced_plant(db)
    r = agent_client.post("/api/orders", json=order_body(plant, b25, None, walk_in=KARIM))
    assert (r.status_code, r.json()) == (409, {"detail": "walk_in_phone_is_customer"})


def test_walk_in_order_needs_full_payment(agent_client, cashier_client, manager_client, db):
    o = make_order(agent_client, db, None, walk_in=KARIM)
    # Nothing paid: the cash desk refuses, and no Override can let a Walk-in leave owing money.
    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()) == (409, {"detail": "credit_limit_exceeded"})
    r = manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Client pressé"})
    assert (r.status_code, r.json()) == (409, {"detail": "occasional_override_forbidden"})
    dep = {"customer_id": o["customer_id"], "method": "cash", "amount": o["total_ttc"]}
    assert cashier_client.post("/api/deposits", json=dep).status_code == 201
    assert cashier_client.post(f"/api/orders/{o['id']}/confirm-payment").status_code == 200
    assert agent_client.get(f"/api/orders/{o['id']}").json()["status"] == "open"
