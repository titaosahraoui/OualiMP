import threading
import time
import uuid
from decimal import Decimal

import pytest
from helpers import deposit
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from concrete.helpers import client_for_plant, make_order, order_body, priced_plant
from oualimp.modules.audit import AuditEvent
from oualimp.modules.cashdesk import CashdeskError, Override, confirm_payment
from oualimp.modules.concrete import Order, OrderKind, OrderStatus
from oualimp.modules.customers import Customer, CustomerKind
from oualimp.modules.identity import CurrentUser, Plant, Role
from oualimp.modules.pricing import Product

TOTAL = "23324.00"  # make_order: collected 2 m3 B25 + Plastifiant, no pump


def funded(cashier_client, db, customer, credit_limit: str) -> None:
    """Balance 20000.00 and the given Credit Limit: confirming a 23324.00 Order ends at -3324.00."""
    assert deposit(cashier_client, customer, amount="20000.00").status_code == 201
    customer.credit_limit = Decimal(credit_limit)
    db.flush()


def account(c, customer) -> dict:
    return c.get(f"/api/customers/{customer.id}/account").json()


def events(db, action: str) -> list[AuditEvent]:
    return list(db.scalars(select(AuditEvent).where(AuditEvent.action == action).order_by(AuditEvent.seq)))


def test_confirm_within_limit_charges_account(cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    assert o["total_ttc"] == TOTAL
    funded(cashier_client, db, customer, "3324.00")
    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()["balance_after"], r.json()["status"]) == (200, "-3324.00", "open")  # exactly -limit
    assert r.json() == {
        "order_id": o["id"],
        "number": o["number"],
        "status": "open",
        "total_ttc": TOTAL,
        "balance_after": "-3324.00",
        "override_used": False,
    }
    e = account(cashier_client, customer)["entries"][0]
    assert (e["kind"], e["amount"], e["label"]) == ("order_charge", "-23324.00", o["number"])
    order = cashier_client.get(f"/api/orders/{o['id']}").json()
    assert (order["status"], order["confirmed_by_name"]) == ("open", "Cashier")


def test_one_cent_over_limit_is_refused_and_posts_nothing(cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    funded(cashier_client, db, customer, "3323.99")
    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()) == (409, {"detail": "credit_limit_exceeded"})
    acc = account(cashier_client, customer)
    assert (acc["balance"], [e["kind"] for e in acc["entries"]]) == ("20000.00", ["deposit"])
    assert cashier_client.get(f"/api/orders/{o['id']}").json()["status"] == "awaiting_payment"


def test_override_lets_it_pass_once(manager_client, cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    funded(cashier_client, db, customer, "3323.99")
    r = manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "  Client fidèle "})
    assert r.status_code == 201
    ov = r.json()
    assert (ov["order_id"], ov["approved_by_name"], ov["reason"], ov["used_at"], ov["debt_after"]) == (
        o["id"],
        "Manager",
        "Client fidèle",
        None,
        None,
    )
    r2 = manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Encore"})
    assert (r2.status_code, r2.json()) == (409, {"detail": "override_exists"})

    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()["balance_after"], r.json()["override_used"]) == (200, "-3324.00", True)
    row = db.get(Override, uuid.UUID(ov["id"]))
    db.refresh(row)
    assert row.used_at is not None and row.debt_after == Decimal("3324.00")

    granted, used = events(db, "override.granted"), events(db, "override.used")
    assert len(granted) == 1 and len(used) == 1 and granted[0].seq < used[0].seq
    assert granted[0].data == {
        "number": o["number"],
        "customer_id": str(customer.id),
        "total_ttc": TOTAL,
        "balance": "20000.00",
        "credit_limit": "3323.99",
        "reason": "Client fidèle",
    }
    assert used[0].data == {"number": o["number"], "debt_after": "3324.00", "needed": True}
    # Consumed: the Order is confirmed, so no further Override or confirmation is possible.
    r3 = manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Encore"})
    assert (r3.status_code, r3.json()) == (409, {"detail": "order_not_awaiting_payment"})


def test_unneeded_override_is_consumed_too(manager_client, cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    funded(cashier_client, db, customer, "10000.00")
    assert manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Au cas où"}).status_code == 201
    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()["override_used"]) == (200, True)
    assert events(db, "override.used")[0].data == {"number": o["number"], "debt_after": "3324.00", "needed": False}


def test_debt_after_is_zero_when_balance_stays_positive(manager_client, cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    assert deposit(cashier_client, customer, amount="30000.00").status_code == 201
    assert manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Au cas où"}).status_code == 201
    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()["balance_after"]) == (200, "6676.00")
    assert events(db, "override.used")[0].data["debt_after"] == "0.00"


def test_preview(cashier_client, manager_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    funded(cashier_client, db, customer, "3323.99")
    r = cashier_client.get(f"/api/orders/{o['id']}/payment")
    assert r.status_code == 200
    assert r.json() == {
        "order_id": o["id"],
        "number": o["number"],
        "customer_id": str(customer.id),
        "customer_name": "Ali Benali",
        "total_ttc": TOTAL,
        "paid": "0.00",
        "left_to_pay": TOTAL,
        "balance": "20000.00",
        "available_balance": "20000.00",
        "credit_limit": "3323.99",
        "balance_after": "-3324.00",
        "within_limit": False,
        "override": None,
    }
    ov = manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Client fidèle"}).json()
    p = manager_client.get(f"/api/orders/{o['id']}/payment").json()
    assert p["override"]["id"] == ov["id"] and p["within_limit"] is False
    assert agent_client.get(f"/api/orders/{o['id']}/payment").status_code == 403


def test_double_confirmation_refused(cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    funded(cashier_client, db, customer, "5000.00")
    assert cashier_client.post(f"/api/orders/{o['id']}/confirm-payment").status_code == 200
    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()) == (409, {"detail": "order_not_awaiting_payment"})
    kinds = [e["kind"] for e in account(cashier_client, customer)["entries"]]
    assert kinds.count("order_charge") == 1


def test_cancelled_order_cannot_be_paid(cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    assert agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Annulée"}).status_code == 200
    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()) == (409, {"detail": "order_not_awaiting_payment"})


def test_internal_order_is_not_confirmed_on_account(cashier_client, manager_client, agent_client, db):
    """An Internal Order has no Customer Account: only an Internal Order Payment confirms it."""
    plant, b25, _ = priced_plant(db)
    body = order_body(plant, b25, None, kind="internal", internal_recipient="Sarl Ouali")
    o = agent_client.post("/api/orders", json=body).json()
    r = cashier_client.get(f"/api/orders/{o['id']}/payment")
    assert (r.status_code, r.json()) == (422, {"detail": "not_sale"})
    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()) == (422, {"detail": "method_not_allowed"})
    r = manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Interne"})
    assert (r.status_code, r.json()) == (422, {"detail": "not_sale"})


def test_inactive_customer_cannot_be_confirmed(cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    customer.active = False
    db.flush()
    r = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert (r.status_code, r.json()) == (422, {"detail": "customer_inactive"})


def test_unknown_order(cashier_client, manager_client):
    missing = uuid.uuid4()
    for r in (
        cashier_client.post(f"/api/orders/{missing}/confirm-payment"),
        cashier_client.get(f"/api/orders/{missing}/payment"),
        manager_client.post(f"/api/orders/{missing}/override", json={"reason": "Client fidèle"}),
    ):
        assert (r.status_code, r.json()) == (404, {"detail": "order_not_found"})


def test_cashier_of_other_plant_forbidden(db, cashier_client, manager_client, customer):
    p2, b25, _ = priced_plant(db, "P2")
    agent2 = client_for_plant(db, p2, "agent2")
    r = agent2.post("/api/orders", json=order_body(p2, b25, customer, collected=True, km=0))
    o = r.json()
    for r in (
        cashier_client.post(f"/api/orders/{o['id']}/confirm-payment"),
        cashier_client.get(f"/api/orders/{o['id']}/payment"),
        manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": "Client fidèle"}),
    ):
        assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})


def test_agent_cannot_confirm(agent_client, manager_client, db, customer):
    o = make_order(agent_client, db, customer)
    for c in (agent_client, manager_client):
        r = c.post(f"/api/orders/{o['id']}/confirm-payment")
        assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})


def test_only_managers_grant_overrides(cashier_client, agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    for c in (cashier_client, agent_client):
        r = c.post(f"/api/orders/{o['id']}/override", json={"reason": "Client fidèle"})
        assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})


@pytest.mark.parametrize("reason", ["ab", "x" * 501, "a\x00bc"])
def test_override_reason_validated(manager_client, agent_client, db, customer, reason):
    o = make_order(agent_client, db, customer)
    assert manager_client.post(f"/api/orders/{o['id']}/override", json={"reason": reason}).status_code == 422


# --- concurrency: real committed rows on separate connections -----------------------------------


def wait_until_blocked_on_advisory_lock(engine, pid: int, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    with engine.connect() as probe:
        while time.monotonic() < deadline:
            row = probe.execute(
                text("select wait_event_type, wait_event from pg_stat_activity where pid = :pid"), {"pid": pid}
            ).one_or_none()
            if row is not None and tuple(row) == ("Lock", "advisory"):
                return True
            probe.rollback()
            time.sleep(0.02)
    return False


def cleanup(engine, *, customer_id, plant_id, product_id) -> None:
    """Remove every row the test committed. account_entry is append-only: as the owner, the trigger is
    switched off inside this one transaction only (DDL is transactional in PostgreSQL)."""
    with engine.begin() as c:
        c.execute(text("alter table account_entry disable trigger account_entry_no_update_delete"))
        c.execute(text("delete from account_entry where customer_id = :id"), {"id": customer_id})
        c.execute(text("alter table account_entry enable trigger account_entry_no_update_delete"))
        c.execute(text("delete from override where customer_id = :id"), {"id": customer_id})
        c.execute(text("delete from concrete_order where plant_id = :id"), {"id": plant_id})
        c.execute(text("delete from customer where id = :id"), {"id": customer_id})
        c.execute(text("delete from product where id = :id"), {"id": product_id})
        c.execute(text("delete from plant where id = :id"), {"id": plant_id})


def test_concurrent_confirmations_respect_limit(engine):
    tag = uuid.uuid4().hex[:5].upper()
    plant = Plant(code=f"Z{tag}", name="Centrale concurrence")
    product = Product(code=f"Z-{tag}", name="Béton test")
    # The limit fits one 23324.00 Order (-23324 >= -30000) but not two (-46648).
    customer = Customer(kind=CustomerKind.INDIVIDUAL, name="Client concurrent", credit_limit=Decimal("30000.00"))
    with Session(engine, expire_on_commit=False) as s:
        s.add_all([plant, product, customer])
        s.flush()
        orders = [
            Order(
                number=f"CMD-Z{tag}-T{i}",
                plant_id=plant.id,
                kind=OrderKind.SALE,
                customer_id=customer.id,
                destination="Chantier",
                km=0,
                product_id=product.id,
                with_pump=False,
                collected=True,
                quantity_m3=Decimal("2.00"),
                total_ttc=Decimal(TOTAL),
                status=OrderStatus.AWAITING_PAYMENT,
                created_by=uuid.uuid4(),
                created_by_name="Seed",
            )
            for i in (1, 2)
        ]
        s.add_all(orders)
        s.commit()
    ids = {"customer_id": customer.id, "plant_id": plant.id, "product_id": product.id}
    cashier = CurrentUser(
        id=uuid.uuid4(), username="caisse-z", full_name="Caisse Z", role=Role.CASHIER, plant_ids=frozenset({plant.id})
    )
    outcome: dict[str, object] = {}
    a_posted, b_started = threading.Event(), threading.Event()
    b_pid: list[int] = []

    def run_a():
        with Session(engine) as s:
            try:
                outcome["A"] = confirm_payment(s, orders[0].id, cashier).balance_after
                a_posted.set()
                # Hold the transaction (and the account lock) until B is waiting on that lock.
                b_started.wait(10)
                outcome["B_blocked"] = bool(b_pid) and wait_until_blocked_on_advisory_lock(engine, b_pid[0])
                s.commit()
            except Exception as e:  # noqa: BLE001 - reported through the assertions below
                outcome["A"] = e
                a_posted.set()

    def run_b():
        a_posted.wait(10)
        with Session(engine) as s:
            try:
                b_pid.append(s.execute(text("select pg_backend_pid()")).scalar_one())
                b_started.set()
                outcome["B"] = confirm_payment(s, orders[1].id, cashier).balance_after
                s.commit()
            except Exception as e:  # noqa: BLE001
                outcome["B"] = e
                b_started.set()

    try:
        threads = [threading.Thread(target=run_a), threading.Thread(target=run_b)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        assert not any(t.is_alive() for t in threads)
        assert outcome["A"] == Decimal("-23324.00")
        assert outcome["B_blocked"] is True  # B really waited on the account lock held by A
        assert isinstance(outcome["B"], CashdeskError) and outcome["B"].code == "credit_limit_exceeded"
        with Session(engine) as s:
            statuses = {o.number: o.status for o in s.scalars(select(Order).where(Order.plant_id == plant.id))}
            charges = s.execute(
                text("select count(*), sum(amount) from account_entry where customer_id = :id"), {"id": customer.id}
            ).one()
        assert statuses == {orders[0].number: OrderStatus.OPEN, orders[1].number: OrderStatus.AWAITING_PAYMENT}
        assert tuple(charges) == (1, Decimal("-23324.00"))
    finally:
        cleanup(engine, **ids)
