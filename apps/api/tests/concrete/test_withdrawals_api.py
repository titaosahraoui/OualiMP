import threading
import uuid
from decimal import Decimal

from sqlalchemy.orm import Session

from concrete.helpers import (
    client_for_plant,
    confirmed_order,
    last_event,
    make_order,
    priced_plant,
)
from oualimp.modules.concrete import (
    ConcreteError,
    OrderStatus,
    OrderKind,
    Order,
    WithdrawalStatus,
    create_withdrawal,
)
from conftest import client_as
from oualimp.modules.customers import Customer, CustomerKind
from oualimp.modules.identity import CurrentUser, Plant, Role
from oualimp.modules.pricing import Product


def test_withdrawals_up_to_remaining_reserve_the_whole_order(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)  # 2.00 m³
    url = f"/api/orders/{o['id']}/withdrawals"
    w1 = agent_client.post(url, json={"quantity_m3": "1.50", "truck": "12345-120-16", "driver": "Karim"}).json()
    assert (w1["number"], w1["status"]) == ("BL-P1-2026-000001", "created")
    assert agent_client.get(f"/api/orders/{o['id']}").json()["status"] == "in_progress"
    r = agent_client.post(url, json={"quantity_m3": "0.51", "truck": "X1", "driver": "Ali"})
    assert (r.status_code, r.json()) == (409, {"detail": "quantity_exceeds_remaining"})
    w2 = agent_client.post(url, json={"quantity_m3": "0.50", "truck": "X1", "driver": "Ali"}).json()
    assert w2["number"] == "BL-P1-2026-000002"  # refusal left no gap
    o2 = agent_client.get(f"/api/orders/{o['id']}").json()
    # Nothing has left the Plant yet: completion waits for the Gate Exits.
    assert (o2["status"], o2["withdrawn_m3"], o2["remaining_m3"]) == ("in_progress", "2.00", "0.00")


def test_unconfirmed_order_cannot_be_withdrawn(agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    r = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "1.00", "truck": "12345-120-16", "driver": "Karim"},
    )
    assert (r.status_code, r.json()) == (409, {"detail": "order_not_withdrawable"})


def test_cancel_created_returns_quantity_and_audits(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "2.00", "truck": "12345-120-16", "driver": "Karim"},
    ).json()
    assert agent_client.get(f"/api/orders/{o['id']}").json()["status"] == "in_progress"

    r = agent_client.post(f"/api/withdrawals/{w['id']}/cancel", json={"reason": "Camion en panne"})
    assert r.status_code == 200
    w_canc = r.json()
    assert (w_canc["status"], w_canc["cancel_reason"]) == ("cancelled", "Camion en panne")

    o2 = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (o2["status"], o2["withdrawn_m3"], o2["remaining_m3"]) == ("open", "0.00", "2.00")

    ev = last_event(db)
    assert ev.action == "withdrawal.cancelled"
    assert ev.data == {
        "number": w["number"],
        "order_number": o["number"],
        "quantity_m3": "2.00",
        "reason": "Camion en panne",
    }

    r_again = agent_client.post(f"/api/withdrawals/{w['id']}/cancel", json={"reason": "Autre"})
    assert (r_again.status_code, r_again.json()) == (409, {"detail": "already_cancelled"})


def test_cancel_after_exit_refused(agent_client, cashier_client, db, customer):
    o = confirmed_order(agent_client, cashier_client, db, customer)
    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "1.00", "truck": "12345-120-16", "driver": "Karim"},
    ).json()
    guard = client_as(db, Role.GATE_GUARD)
    assert guard.post("/api/gate/exits", json={"number": w["number"]}).status_code == 200
    r = agent_client.post(f"/api/withdrawals/{w['id']}/cancel", json={"reason": "Retour"})
    assert (r.status_code, r.json()) == (409, {"detail": "already_exited"})


def test_other_plant_forbidden(agent_client, cashier_client, db, customer):
    p2, _, _ = priced_plant(db, "P2")
    c_p2 = client_for_plant(db, p2, "agent_p2", Role.COMMERCIAL_AGENT)
    o = confirmed_order(agent_client, cashier_client, db, customer)
    # P2 agent cannot withdraw on P1 order
    r = c_p2.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "1.00", "truck": "12345-120-16", "driver": "Karim"},
    )
    assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})

    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "1.00", "truck": "12345-120-16", "driver": "Karim"},
    ).json()

    # P2 agent cannot get or cancel P1 withdrawal
    assert c_p2.get(f"/api/orders/{o['id']}/withdrawals").status_code == 403
    assert c_p2.post(f"/api/withdrawals/{w['id']}/cancel", json={"reason": "test"}).status_code == 403


def test_delivery_note(agent_client, cashier_client, db, customer):
    o = confirmed_order(agent_client, cashier_client, db, customer)
    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "1.50", "truck": "12345-120-16", "driver": "Karim"},
    ).json()
    note = agent_client.get(f"/api/withdrawals/{w['id']}/note").json()
    assert note["company_name"] == "OualiMP"
    assert note["number"] == w["number"]
    assert (note["order_number"], note["order_id"]) == (o["number"], o["id"])  # the note links back to its Order
    assert note["plant"]["code"] == "P1"
    assert note["product"]["code"] == "B25"
    assert note["truck"] == "12345-120-16"
    assert note["driver"] == "Karim"
    assert note["customer"]["display_name"] == customer.display_name
    assert note["quantity_m3"] == "1.50"
    assert note["status"] == "created"


def test_cashier_cannot_withdraw(cashier_client, agent_client, db, customer):
    o = confirmed_order(agent_client, cashier_client, db, customer)
    r = cashier_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "1.00", "truck": "12345-120-16", "driver": "Karim"},
    )
    assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})


def test_concurrent_withdrawals_for_last_quantity(engine):
    """Two agents racing for the remaining quantity cannot both succeed."""
    tag = uuid.uuid4().hex[:5].upper()
    plant = Plant(code=f"W{tag}", name="Centrale Concurrence")
    product = Product(code=f"W-{tag}", name="Béton Concurrence")
    customer = Customer(kind=CustomerKind.INDIVIDUAL, name="Client Concurrence")
    with Session(engine, expire_on_commit=False) as s:
        s.add_all([plant, product, customer])
        s.flush()
        order = Order(
            number=f"CMD-W{tag}-000001",
            plant_id=plant.id,
            kind=OrderKind.SALE,
            customer_id=customer.id,
            destination="Chantier",
            km=0,
            product_id=product.id,
            with_pump=False,
            collected=True,
            quantity_m3=Decimal("3.00"),
            total_ttc=Decimal("23324.00"),
            status=OrderStatus.OPEN,
            created_by=uuid.uuid4(),
            created_by_name="Seed",
        )
        s.add(order)
        s.commit()

    agent = CurrentUser(
        id=uuid.uuid4(),
        username=f"agent-{tag.lower()}",
        full_name="Agent W",
        role=Role.COMMERCIAL_AGENT,
        plant_ids=frozenset({plant.id}),
    )
    outcome: dict[str, object] = {}

    def run_agent(name):
        with Session(engine) as s:
            try:
                w = create_withdrawal(s, order.id, quantity_m3=Decimal("2.00"), truck="T1", driver="D1", actor=agent)
                s.commit()
                outcome[name] = w.status
            except Exception as e:
                outcome[name] = e

    try:
        t1 = threading.Thread(target=run_agent, args=("A",))
        t2 = threading.Thread(target=run_agent, args=("B",))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        results = [outcome["A"], outcome["B"]]
        assert any(r == WithdrawalStatus.CREATED for r in results)
        assert any(isinstance(r, ConcreteError) and r.code == "quantity_exceeds_remaining" for r in results)
    finally:
        from sqlalchemy import text

        with engine.begin() as c:
            c.execute(text("delete from withdrawal where order_id = :id"), {"id": order.id})
            c.execute(text("delete from concrete_order where id = :id"), {"id": order.id})
            c.execute(text("delete from customer where id = :id"), {"id": customer.id})
            c.execute(text("delete from product where id = :id"), {"id": product.id})
            c.execute(text("delete from plant where id = :id"), {"id": plant.id})


def test_order_completes_only_when_every_load_has_exited(
    agent_client, cashier_client, guard_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)  # 2.00 m³
    url = f"/api/orders/{o['id']}/withdrawals"
    w1 = agent_client.post(url, json={"quantity_m3": "1.50", "truck": "T1", "driver": "D1"}).json()
    w2 = agent_client.post(url, json={"quantity_m3": "0.50", "truck": "T2", "driver": "D2"}).json()
    o1 = agent_client.get(f"/api/orders/{o['id']}").json()
    # All quantity is reserved by printed Delivery Notes, but nothing has left the Plant.
    assert (o1["status"], o1["withdrawn_m3"], o1["exited_m3"], o1["remaining_m3"]) == (
        "in_progress",
        "2.00",
        "0.00",
        "0.00",
    )
    assert guard_client.post("/api/gate/exits", json={"number": w1["number"]}).status_code == 200
    o2 = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (o2["status"], o2["exited_m3"]) == ("in_progress", "1.50")
    assert guard_client.post("/api/gate/exits", json={"number": w2["number"]}).status_code == 200
    o3 = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (o3["status"], o3["exited_m3"]) == ("completed", "2.00")
