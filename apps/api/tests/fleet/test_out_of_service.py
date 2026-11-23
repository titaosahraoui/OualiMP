import uuid
from decimal import Decimal

import pytest
from conftest import client_as
from fleet.helpers import audited, plant_of, truck

from oualimp.clock import now_utc
from oualimp.modules.fleet import (
    Driver,
    FleetError,
    Ownership,
    Vehicle,
    VehicleKind,
    pick_driver,
    pick_pump,
    pick_truck,
)
from oualimp.modules.identity import Role


def make_vehicle(db, kind=VehicleKind.MIXER_TRUCK, **kw) -> Vehicle:
    plate = uuid.uuid4().hex[:15]
    v = Vehicle(
        kind=kind,
        ownership=Ownership.OWNED,
        plate=plate,
        plate_key=plate,
        label="V",
        capacity_m3=Decimal("8.00") if kind is VehicleKind.MIXER_TRUCK else None,
        home_plant_id=plant_of(db).id,
        active=True,
    )
    for k, val in kw.items():
        setattr(v, k, val)
    db.add(v)
    db.flush()
    return v


def make_driver(db, **kw) -> Driver:
    d = Driver(full_name="Karim B", home_plant_id=plant_of(db).id, active=kw.pop("active", True))
    db.add(d)
    db.flush()
    return d


def code_of(fn, *a, **kw) -> str:
    with pytest.raises(FleetError) as e:
        fn(*a, **kw)
    return e.value.code


def test_out_of_service_needs_reason(db, manager_client):
    v = manager_client.post("/api/fleet/vehicles", json=truck(db)).json()
    r = manager_client.post(f"/api/fleet/vehicles/{v['id']}/out-of-service", json={"reason": "x"})
    assert r.status_code == 422
    r = manager_client.post(f"/api/fleet/vehicles/{v['id']}/out-of-service", json={})
    assert r.status_code == 422


def test_out_of_service_audited_with_reason(db, manager_client):
    v = manager_client.post("/api/fleet/vehicles", json=truck(db)).json()
    r = manager_client.post(f"/api/fleet/vehicles/{v['id']}/out-of-service", json={"reason": "Panne moteur"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["out_of_service"] is True
    assert body["out_of_service_reason"] == "Panne moteur"
    assert body["out_of_service_since"] is not None
    (ev,) = audited(db, "vehicle.out_of_service")
    assert ev.data["reason"] == "Panne moteur"
    assert (ev.data["plate"], ev.data["label"]) == (v["plate"], v["label"])


def test_back_in_service_audited(db, manager_client):
    v = manager_client.post("/api/fleet/vehicles", json=truck(db)).json()
    manager_client.post(f"/api/fleet/vehicles/{v['id']}/out-of-service", json={"reason": "Panne moteur"})
    r = manager_client.post(f"/api/fleet/vehicles/{v['id']}/back-in-service")
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["out_of_service"], body["out_of_service_since"], body["out_of_service_reason"]) == (False, None, None)
    (ev,) = audited(db, "vehicle.back_in_service")
    assert (ev.data["plate"], ev.data["label"]) == (v["plate"], v["label"])


def test_twice_out_of_service_409(db, manager_client):
    v = manager_client.post("/api/fleet/vehicles", json=truck(db)).json()
    url = f"/api/fleet/vehicles/{v['id']}"
    assert manager_client.post(f"{url}/out-of-service", json={"reason": "Panne moteur"}).status_code == 200
    r = manager_client.post(f"{url}/out-of-service", json={"reason": "Encore"})
    assert (r.status_code, r.json()) == (409, {"detail": "already_out_of_service"})


def test_back_in_service_when_not_out_409(db, manager_client):
    v = manager_client.post("/api/fleet/vehicles", json=truck(db)).json()
    r = manager_client.post(f"/api/fleet/vehicles/{v['id']}/back-in-service")
    assert (r.status_code, r.json()) == (409, {"detail": "not_out_of_service"})


def test_out_of_service_unknown_vehicle_404(db, manager_client):
    r = manager_client.post(f"/api/fleet/vehicles/{uuid.uuid4()}/out-of-service", json={"reason": "Panne"})
    assert (r.status_code, r.json()) == (404, {"detail": "vehicle_not_found"})


def test_out_of_service_permissions(db, manager_client, agent_client):
    v = manager_client.post("/api/fleet/vehicles", json=truck(db)).json()
    r = agent_client.post(f"/api/fleet/vehicles/{v['id']}/out-of-service", json={"reason": "Panne"})
    assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})
    other = plant_of(db, "P2")
    admin = client_as(db, Role.ADMIN)
    far = admin.post("/api/fleet/vehicles", json=truck(db, plate="999-9", home_plant_id=str(other.id))).json()
    r = manager_client.post(f"/api/fleet/vehicles/{far['id']}/out-of-service", json={"reason": "Panne"})
    assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})
    assert admin.post(f"/api/fleet/vehicles/{far['id']}/out-of-service", json={"reason": "Panne"}).status_code == 200
    r = manager_client.post(f"/api/fleet/vehicles/{far['id']}/back-in-service")
    assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})


def test_pickable_filter_hides_out_of_service(db, manager_client):
    a = manager_client.post("/api/fleet/vehicles", json=truck(db, plate="111-1", label="A")).json()
    b = manager_client.post("/api/fleet/vehicles", json=truck(db, plate="222-2", label="B")).json()
    manager_client.post(f"/api/fleet/vehicles/{b['id']}/out-of-service", json={"reason": "Panne"})
    rows = manager_client.get("/api/fleet/vehicles?pickable=true").json()
    assert [r["id"] for r in rows] == [a["id"]]
    assert len(manager_client.get("/api/fleet/vehicles").json()) == 2


# --- pick checks --------------------------------------------------------------------------------


def test_pick_truck_ok(db):
    v = make_vehicle(db)
    assert pick_truck(db, v.id, Decimal("5")) is v


def test_pick_truck_unknown(db):
    assert code_of(pick_truck, db, uuid.uuid4(), Decimal("5")) == "vehicle_not_found"


def test_pick_truck_out_of_service(db):
    v = make_vehicle(db, out_of_service_since=now_utc(), out_of_service_reason="Panne")
    assert code_of(pick_truck, db, v.id, Decimal("5")) == "vehicle_not_pickable"
    assert pick_truck(db, v.id, Decimal("5"), paper=True) is v


def test_pick_truck_inactive(db):
    v = make_vehicle(db, active=False)
    assert code_of(pick_truck, db, v.id, Decimal("5")) == "vehicle_not_pickable"
    assert pick_truck(db, v.id, Decimal("5"), paper=True) is v


def test_pick_truck_pump_is_wrong_kind(db):
    p = make_vehicle(db, VehicleKind.PUMP)
    assert code_of(pick_truck, db, p.id, Decimal("5")) == "vehicle_wrong_kind"
    assert code_of(pick_truck, db, p.id, Decimal("5"), paper=True) == "vehicle_wrong_kind"


def test_pick_truck_capacity(db):
    v = make_vehicle(db)
    assert code_of(pick_truck, db, v.id, Decimal("8.01")) == "load_over_capacity"
    assert code_of(pick_truck, db, v.id, Decimal("8.01"), paper=True) == "load_over_capacity"
    assert pick_truck(db, v.id, Decimal("8.00")) is v


def test_pick_driver(db):
    d = make_driver(db)
    assert pick_driver(db, d.id) is d
    assert code_of(pick_driver, db, uuid.uuid4()) == "driver_not_found"
    off = make_driver(db, active=False)
    assert code_of(pick_driver, db, off.id) == "driver_inactive"
    assert pick_driver(db, off.id, paper=True) is off


def test_pick_pump(db):
    p = make_vehicle(db, VehicleKind.PUMP)
    assert pick_pump(db, p.id) is p
    t = make_vehicle(db)
    assert code_of(pick_pump, db, t.id) == "vehicle_wrong_kind"
    assert code_of(pick_pump, db, uuid.uuid4()) == "vehicle_not_found"
    p.active = False
    assert code_of(pick_pump, db, p.id) == "vehicle_not_pickable"
