from decimal import Decimal

from concrete.helpers import fleet_pair, make_order
from sqlalchemy import select

from oualimp.modules.concrete.models import Order, OrderStatus
from oualimp.modules.fleet import Ownership, Vehicle, VehicleKind, plate_key
from oualimp.modules.identity import Plant


def plant(db):
    return db.scalar(select(Plant).where(Plant.code == "P1"))


def pump(db, plate="99999-120-16"):
    v = Vehicle(
        kind=VehicleKind.PUMP,
        ownership=Ownership.OWNED,
        plate=plate,
        plate_key=plate_key(plate),
        label="Pompe 1",
        home_plant_id=plant(db).id,
    )
    db.add(v)
    db.flush()
    return v


def pump_order(client, db, customer, **kw) -> dict:
    return make_order(client, db, customer, with_pump=True, collected=False, km=12, **kw)


def put(client, order, vehicle_id):
    return client.put(f"/api/orders/{order['id']}/pump", json={"pump_vehicle_id": vehicle_id})


def test_create_order_with_pump(agent_client, db, customer):
    make_order(agent_client, db, customer)  # prices the Plant
    v = pump(db)
    o = pump_order(agent_client, db, customer, pump_vehicle_id=str(v.id))
    assert o["pump_vehicle_id"] == str(v.id)
    assert o["pump_label"] == "Pompe 1 (99999-120-16)"


def test_set_and_clear_pump(agent_client, db, customer):
    o = pump_order(agent_client, db, customer)
    assert o["pump_vehicle_id"] is None and o["pump_label"] is None
    v = pump(db)
    r = put(agent_client, o, str(v.id))
    assert r.status_code == 200, r.text
    assert r.json()["pump_label"] == "Pompe 1 (99999-120-16)"
    r = put(agent_client, o, None)
    assert r.status_code == 200, r.text
    assert r.json()["pump_vehicle_id"] is None and r.json()["pump_label"] is None
    assert agent_client.get(f"/api/orders/{o['id']}").json()["pump_vehicle_id"] is None


def test_pump_on_order_without_pump_refused(agent_client, db, customer):
    o = make_order(agent_client, db, customer)
    v = pump(db)
    r = put(agent_client, o, str(v.id))
    assert (r.status_code, r.json()["detail"]) == (409, "pump_not_allowed")
    body = dict(
        plant_id=o["plant"]["id"],
        kind="sale",
        customer_id=str(customer.id),
        destination="X",
        km=0,
        product_id=o["product"]["id"],
        with_pump=False,
        collected=True,
        quantity_m3="2.00",
        pump_vehicle_id=str(v.id),
    )
    r = agent_client.post("/api/orders", json=body)
    assert (r.status_code, r.json()["detail"]) == (409, "pump_not_allowed")


def test_pump_on_completed_order_refused(agent_client, db, customer):
    o = pump_order(agent_client, db, customer)
    v = pump(db)
    db.get(Order, o["id"]).status = OrderStatus.COMPLETED
    db.flush()
    r = put(agent_client, o, str(v.id))
    assert (r.status_code, r.json()["detail"]) == (409, "pump_not_allowed")


def test_truck_as_pump_refused(agent_client, db, customer):
    o = pump_order(agent_client, db, customer)
    v, _ = fleet_pair(db, plant(db))
    r = put(agent_client, o, str(v.id))
    assert (r.status_code, r.json()["detail"]) == (422, "vehicle_wrong_kind")


def test_out_of_service_pump_refused(agent_client, db, customer):
    from oualimp.clock import now_utc

    o = pump_order(agent_client, db, customer)
    v = pump(db)
    v.out_of_service_since = now_utc()
    v.out_of_service_reason = "panne"
    db.flush()
    r = put(agent_client, o, str(v.id))
    assert (r.status_code, r.json()["detail"]) == (409, "vehicle_not_pickable")


def test_unknown_pump_refused(agent_client, db, customer):
    o = pump_order(agent_client, db, customer)
    r = put(agent_client, o, "00000000-0000-0000-0000-000000000000")
    assert (r.status_code, r.json()["detail"]) == (404, "vehicle_not_found")


def test_pump_does_not_change_price(agent_client, db, customer):
    o = pump_order(agent_client, db, customer)
    v = pump(db)
    r = put(agent_client, o, str(v.id))
    assert r.status_code == 200
    assert Decimal(r.json()["total_ttc"]) == Decimal(o["total_ttc"])
    assert r.json()["pump_travel_ht"] == o["pump_travel_ht"]
