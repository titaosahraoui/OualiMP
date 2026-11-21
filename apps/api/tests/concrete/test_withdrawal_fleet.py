from datetime import UTC, datetime
from decimal import Decimal

from concrete.helpers import confirmed_order, fleet_pair
from sqlalchemy import select

from oualimp.modules.fleet import Ownership, Vehicle, VehicleKind, plate_key
from oualimp.modules.identity import Plant

NOW = "2026-11-18T10:00:00Z"


def delivered(agent_client, cashier_client, db, customer, freezer, **kw) -> dict:
    freezer.move_to(NOW)
    return confirmed_order(agent_client, cashier_client, db, customer, collected=False, km=12, **kw)


def plant(db):
    return db.scalar(select(Plant).where(Plant.code == "P1"))


def post(client, order, **body):
    return client.post(f"/api/orders/{order['id']}/withdrawals", json={"quantity_m3": "1.00"} | body)


def ids(v, d):
    return {"vehicle_id": str(v.id), "driver_id": str(d.id)}


def test_delivered_withdrawal_snapshots_plate_and_name(agent_client, cashier_client, db, customer, freezer):
    o = delivered(agent_client, cashier_client, db, customer, freezer)
    v, d = fleet_pair(db, plant(db))
    r = post(agent_client, o, **ids(v, d))
    assert r.status_code == 201, r.text
    w = r.json()
    assert (w["truck"], w["driver"]) == (v.plate, d.full_name)
    assert (w["vehicle_id"], w["driver_id"]) == (str(v.id), str(d.id))
    note = agent_client.get(f"/api/withdrawals/{w['id']}/note").json()
    assert (note["truck"], note["driver"]) == (v.plate, d.full_name)


def test_delivered_snapshot_uppercases_plate(agent_client, cashier_client, db, customer, freezer):
    o = delivered(agent_client, cashier_client, db, customer, freezer)
    v, d = fleet_pair(db, plant(db), plate="ab 123 cd")
    r = post(agent_client, o, **ids(v, d))
    assert r.status_code == 201, r.text
    assert r.json()["truck"] == "AB 123 CD"


def test_delivered_requires_vehicle(agent_client, cashier_client, db, customer, freezer):
    o = delivered(agent_client, cashier_client, db, customer, freezer)
    _, d = fleet_pair(db, plant(db))
    r = post(agent_client, o, driver_id=str(d.id))
    assert (r.status_code, r.json()["detail"]) == (422, "vehicle_required")


def test_delivered_requires_driver(agent_client, cashier_client, db, customer, freezer):
    o = delivered(agent_client, cashier_client, db, customer, freezer)
    v, _ = fleet_pair(db, plant(db))
    r = post(agent_client, o, vehicle_id=str(v.id))
    assert (r.status_code, r.json()["detail"]) == (422, "driver_required")


def test_delivered_refuses_free_text(agent_client, cashier_client, db, customer, freezer):
    o = delivered(agent_client, cashier_client, db, customer, freezer)
    v, d = fleet_pair(db, plant(db))
    r = post(agent_client, o, **ids(v, d), truck="T1")
    assert (r.status_code, r.json()["detail"]) == (422, "fleet_text_not_allowed")
    r = post(agent_client, o, truck="T1", driver="D1")
    assert (r.status_code, r.json()["detail"]) == (422, "fleet_text_not_allowed")


def test_collected_keeps_free_text(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to(NOW)
    o = confirmed_order(agent_client, cashier_client, db, customer)
    r = post(agent_client, o, truck="12345-120-16", driver="Karim")
    assert r.status_code == 201, r.text
    assert (r.json()["truck"], r.json()["vehicle_id"]) == ("12345-120-16", None)


def test_collected_refuses_ids(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to(NOW)
    o = confirmed_order(agent_client, cashier_client, db, customer)
    v, d = fleet_pair(db, plant(db))
    r = post(agent_client, o, **ids(v, d))
    assert (r.status_code, r.json()["detail"]) == (422, "fleet_not_allowed_collected")


def test_collected_requires_text(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to(NOW)
    o = confirmed_order(agent_client, cashier_client, db, customer)
    for body in ({}, {"truck": "T1"}, {"truck": "T1", "driver": " x "}):
        r = post(agent_client, o, **body)
        assert (r.status_code, r.json()["detail"]) == (422, "fleet_text_required")


def test_out_of_service_truck_refused_and_no_number_consumed(agent_client, cashier_client, db, customer, freezer):
    o = delivered(agent_client, cashier_client, db, customer, freezer)
    v, d = fleet_pair(db, plant(db))
    v.out_of_service_since = datetime(2026, 11, 1, tzinfo=UTC)
    db.flush()
    r = post(agent_client, o, **ids(v, d))
    assert (r.status_code, r.json()["detail"]) == (409, "vehicle_not_pickable")
    v.out_of_service_since = None
    db.flush()
    r = post(agent_client, o, **ids(v, d))
    assert r.status_code == 201 and r.json()["number"].endswith("-000001")


def test_inactive_driver_refused(agent_client, cashier_client, db, customer, freezer):
    o = delivered(agent_client, cashier_client, db, customer, freezer)
    v, d = fleet_pair(db, plant(db))
    d.active = False
    db.flush()
    r = post(agent_client, o, **ids(v, d))
    assert (r.status_code, r.json()["detail"]) == (409, "driver_inactive")


def test_unknown_ids_are_404(agent_client, cashier_client, db, customer, freezer):
    o = delivered(agent_client, cashier_client, db, customer, freezer)
    v, d = fleet_pair(db, plant(db))
    zero = "00000000-0000-0000-0000-000000000000"
    r = post(agent_client, o, vehicle_id=zero, driver_id=str(d.id))
    assert (r.status_code, r.json()["detail"]) == (404, "vehicle_not_found")
    r = post(agent_client, o, vehicle_id=str(v.id), driver_id=zero)
    assert (r.status_code, r.json()["detail"]) == (404, "driver_not_found")


def test_over_capacity_refused(agent_client, cashier_client, db, customer, freezer):
    o = delivered(agent_client, cashier_client, db, customer, freezer)
    v, d = fleet_pair(db, plant(db))
    v.capacity_m3 = Decimal("1.50")
    db.flush()
    r = post(agent_client, o, **ids(v, d), quantity_m3="2.00")
    assert (r.status_code, r.json()["detail"]) == (409, "load_over_capacity")


def test_out_of_service_after_creation_still_exits(agent_client, cashier_client, guard_client, db, customer, freezer):
    o = delivered(agent_client, cashier_client, db, customer, freezer)
    v, d = fleet_pair(db, plant(db))
    w = post(agent_client, o, **ids(v, d)).json()
    v.out_of_service_since = datetime(2026, 11, 18, tzinfo=UTC)
    db.flush()
    r = guard_client.post("/api/gate/exits", json={"number": w["number"]})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "exited"


def test_pump_as_truck_refused(agent_client, cashier_client, db, customer, freezer):
    o = delivered(agent_client, cashier_client, db, customer, freezer)
    _, d = fleet_pair(db, plant(db))
    pump = Vehicle(
        kind=VehicleKind.PUMP,
        ownership=Ownership.OWNED,
        plate="99999-120-16",
        plate_key=plate_key("99999-120-16"),
        label="Pompe",
        home_plant_id=plant(db).id,
    )
    db.add(pump)
    db.flush()
    r = post(agent_client, o, vehicle_id=str(pump.id), driver_id=str(d.id))
    assert (r.status_code, r.json()["detail"]) == (422, "vehicle_wrong_kind")


def paper(client, order, **kw):
    body = {
        "paper_number": "BLP-P1-000123",
        "quantity_m3": "1.00",
        "exited_at": "2026-11-18T10:05:00Z",
    } | kw
    return client.post(f"/api/orders/{order['id']}/paper-withdrawals", json=body)


def test_paper_accepts_out_of_service_truck_and_inactive_driver(agent_client, cashier_client, db, customer, freezer):
    o = delivered(agent_client, cashier_client, db, customer, freezer)
    freezer.move_to("2026-11-18T10:20:00Z")
    v, d = fleet_pair(db, plant(db))
    v.out_of_service_since = datetime(2026, 11, 18, 10, 10, tzinfo=UTC)
    d.active = False
    db.flush()
    r = paper(agent_client, o, **ids(v, d))
    assert r.status_code == 201, r.text
    assert (r.json()["truck"], r.json()["driver"], r.json()["vehicle_id"]) == (v.plate, d.full_name, str(v.id))


def test_paper_delivered_requires_ids(agent_client, cashier_client, db, customer, freezer):
    o = delivered(agent_client, cashier_client, db, customer, freezer)
    freezer.move_to("2026-11-18T10:20:00Z")
    r = paper(agent_client, o, truck="T1", driver="D1")
    assert (r.status_code, r.json()["detail"]) == (422, "fleet_text_not_allowed")
    r = paper(agent_client, o)
    assert (r.status_code, r.json()["detail"]) == (422, "vehicle_required")
