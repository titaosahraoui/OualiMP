from concrete.helpers import client_for_plant
from conftest import client_as
from sqlalchemy import select

from oualimp.modules.audit import AuditEvent
from oualimp.modules.identity import Plant, Role

ZERO = "00000000-0000-0000-0000-000000000000"


def plant_of(db, code="P1"):
    p = db.scalar(select(Plant).where(Plant.code == code))
    if p is None:
        p = Plant(code=code, name=f"Centrale {code}")
        db.add(p)
        db.flush()
    return p


def truck(db, **kw):
    body = {
        "kind": "mixer_truck",
        "ownership": "owned",
        "plate": "12345-116-16",
        "label": "Toupie 1",
        "capacity_m3": "8.00",
        "home_plant_id": str(plant_of(db).id),
    }
    body.update(kw)
    return body


def lessor(client, name="Loueur SARL"):
    r = client.post("/api/fleet/lessors", json={"name": name, "phone": "0555123456"})
    assert r.status_code == 201, r.text
    return r.json()


def test_manager_creates_owned_truck(db, manager_client):
    r = manager_client.post("/api/fleet/vehicles", json=truck(db))
    assert r.status_code == 201, r.text
    v = r.json()
    assert v["ownership"] == "owned"
    assert v["lessor_name"] is None
    assert v["out_of_service"] is False
    assert v["home_plant_code"] == "P1"
    assert v["capacity_m3"] == "8.00"


def test_rented_truck_needs_lessor(db, manager_client):
    r = manager_client.post("/api/fleet/vehicles", json=truck(db, ownership="rented"))
    assert (r.status_code, r.json()) == (422, {"detail": "lessor_required"})


def test_rented_truck_with_lessor(db, manager_client):
    ls = lessor(manager_client)
    r = manager_client.post("/api/fleet/vehicles", json=truck(db, ownership="rented", lessor_id=ls["id"]))
    assert r.status_code == 201
    assert r.json()["lessor_name"] == "Loueur SARL"


def test_owned_truck_refuses_lessor(db, manager_client):
    ls = lessor(manager_client)
    r = manager_client.post("/api/fleet/vehicles", json=truck(db, lessor_id=ls["id"]))
    assert (r.status_code, r.json()) == (422, {"detail": "lessor_not_allowed"})


def test_patch_to_rented_without_lessor_refused(db, manager_client):
    v = manager_client.post("/api/fleet/vehicles", json=truck(db)).json()
    r = manager_client.patch(f"/api/fleet/vehicles/{v['id']}", json={"ownership": "rented"})
    assert (r.status_code, r.json()) == (422, {"detail": "lessor_required"})


def test_unknown_lessor_is_404(db, manager_client):
    r = manager_client.post("/api/fleet/vehicles", json=truck(db, ownership="rented", lessor_id=ZERO))
    assert (r.status_code, r.json()) == (404, {"detail": "lessor_not_found"})


def test_plate_spellings_collide(db, manager_client):
    assert manager_client.post("/api/fleet/vehicles", json=truck(db, plate="12345-116-16")).status_code == 201
    for spelling in ("12345 116 16", "12345116 16"):
        r = manager_client.post("/api/fleet/vehicles", json=truck(db, plate=spelling, label="Autre"))
        assert (r.status_code, r.json()) == (409, {"detail": "plate_taken"}), spelling


def test_plate_is_shown_as_typed(db, manager_client):
    r = manager_client.post("/api/fleet/vehicles", json=truck(db, plate="  12345 116 16 "))
    assert r.json()["plate"] == "12345 116 16"


def test_patch_plate_collision(db, manager_client):
    manager_client.post("/api/fleet/vehicles", json=truck(db, plate="111-1"))
    v = manager_client.post("/api/fleet/vehicles", json=truck(db, plate="222-2", label="B")).json()
    r = manager_client.patch(f"/api/fleet/vehicles/{v['id']}", json={"plate": "1111"})
    assert (r.status_code, r.json()) == (409, {"detail": "plate_taken"})
    assert manager_client.patch(f"/api/fleet/vehicles/{v['id']}", json={"plate": "222 2"}).status_code == 200


def test_truck_needs_capacity(db, manager_client):
    r = manager_client.post("/api/fleet/vehicles", json=truck(db, capacity_m3=None))
    assert (r.status_code, r.json()) == (422, {"detail": "capacity_required"})


def test_pump_refuses_capacity(db, manager_client):
    r = manager_client.post("/api/fleet/vehicles", json=truck(db, kind="pump"))
    assert (r.status_code, r.json()) == (422, {"detail": "capacity_not_allowed"})
    ok = manager_client.post("/api/fleet/vehicles", json=truck(db, kind="pump", capacity_m3=None))
    assert ok.status_code == 201
    assert ok.json()["capacity_m3"] is None


def test_manager_other_plant_forbidden(db, manager_client):
    other = plant_of(db, "P2")
    r = manager_client.post("/api/fleet/vehicles", json=truck(db, home_plant_id=str(other.id)))
    assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})
    admin = client_as(db, Role.ADMIN)
    v = admin.post("/api/fleet/vehicles", json=truck(db, home_plant_id=str(other.id))).json()
    r = manager_client.patch(f"/api/fleet/vehicles/{v['id']}", json={"label": "X"})
    assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})
    own = manager_client.post("/api/fleet/vehicles", json=truck(db, plate="999-9")).json()
    r = manager_client.patch(f"/api/fleet/vehicles/{own['id']}", json={"home_plant_id": str(other.id)})
    assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})
    r = manager_client.post("/api/fleet/drivers", json={"full_name": "Karim B", "home_plant_id": str(other.id)})
    assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})


def test_agent_can_list_not_create(db, manager_client, agent_client):
    assert agent_client.get("/api/fleet/vehicles").status_code == 200
    assert agent_client.get("/api/fleet/drivers").status_code == 200
    assert agent_client.get("/api/fleet/lessors").status_code == 200
    r = agent_client.post("/api/fleet/vehicles", json=truck(db))
    assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})
    r = agent_client.post("/api/fleet/lessors", json={"name": "Zed"})
    assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})


def test_guard_cannot_list(guard_client):
    for kind in ("vehicles", "drivers", "lessors"):
        r = guard_client.get(f"/api/fleet/{kind}")
        assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})


def test_lessor_name_unique_case_insensitive(manager_client):
    lessor(manager_client, "Loueur SARL")
    r = manager_client.post("/api/fleet/lessors", json={"name": "loueur sarl"})
    assert (r.status_code, r.json()) == (409, {"detail": "lessor_name_taken"})
    other = lessor(manager_client, "Autre")
    r = manager_client.patch(f"/api/fleet/lessors/{other['id']}", json={"name": "LOUEUR SARL"})
    assert (r.status_code, r.json()) == (409, {"detail": "lessor_name_taken"})


def audited(db, action):
    return db.scalars(select(AuditEvent).where(AuditEvent.action == action)).all()


def test_deactivate_vehicle_audited(db, manager_client):
    v = manager_client.post("/api/fleet/vehicles", json=truck(db)).json()
    manager_client.patch(f"/api/fleet/vehicles/{v['id']}", json={"label": "Renamed"})
    assert audited(db, "vehicle.deactivated") == []
    r = manager_client.patch(f"/api/fleet/vehicles/{v['id']}", json={"active": False})
    assert r.status_code == 200 and r.json()["active"] is False
    events = audited(db, "vehicle.deactivated")
    assert len(events) == 1 and str(events[0].entity_id) == v["id"]
    # already inactive: no second event
    manager_client.patch(f"/api/fleet/vehicles/{v['id']}", json={"active": False})
    assert len(audited(db, "vehicle.deactivated")) == 1


def test_deactivate_driver_and_lessor_audited(db, manager_client):
    d = manager_client.post(
        "/api/fleet/drivers", json={"full_name": "Karim B", "home_plant_id": str(plant_of(db).id)}
    ).json()
    assert manager_client.patch(f"/api/fleet/drivers/{d['id']}", json={"active": False}).status_code == 200
    assert len(audited(db, "driver.deactivated")) == 1
    ls = lessor(manager_client)
    assert manager_client.patch(f"/api/fleet/lessors/{ls['id']}", json={"active": False}).status_code == 200
    assert len(audited(db, "lessor.deactivated")) == 1


def test_list_plant_first(db, manager_client):
    p1, p2 = plant_of(db, "P1"), plant_of(db, "P2")
    admin = client_as(db, Role.ADMIN)
    admin.post("/api/fleet/vehicles", json=truck(db, plate="111-1", label="A truck", home_plant_id=str(p1.id)))
    admin.post("/api/fleet/vehicles", json=truck(db, plate="222-2", label="B truck", home_plant_id=str(p2.id)))
    rows = manager_client.get(f"/api/fleet/vehicles?plant_id={p2.id}").json()
    assert [r["label"] for r in rows] == ["B truck", "A truck"]
    rows = manager_client.get("/api/fleet/vehicles").json()
    assert [r["label"] for r in rows] == ["A truck", "B truck"]
    assert manager_client.get("/api/fleet/vehicles?kind=pump").json() == []


def test_pickable_excludes_inactive(db, manager_client):
    a = manager_client.post("/api/fleet/vehicles", json=truck(db, plate="111-1", label="A")).json()
    manager_client.post("/api/fleet/vehicles", json=truck(db, plate="222-2", label="B"))
    manager_client.patch(f"/api/fleet/vehicles/{a['id']}", json={"active": False})
    assert len(manager_client.get("/api/fleet/vehicles").json()) == 2
    rows = manager_client.get("/api/fleet/vehicles?pickable=true").json()
    assert [r["label"] for r in rows] == ["B"]


def test_driver_from_lessor(db, manager_client):
    ls = lessor(manager_client)
    plant = plant_of(db)
    r = manager_client.post(
        "/api/fleet/drivers", json={"full_name": "Karim B", "home_plant_id": str(plant.id), "lessor_id": ls["id"]}
    )
    assert r.status_code == 201
    assert r.json()["lessor_name"] == "Loueur SARL"
    r = manager_client.post(
        "/api/fleet/drivers", json={"full_name": "Ali C", "home_plant_id": str(plant.id), "lessor_id": ZERO}
    )
    assert (r.status_code, r.json()) == (404, {"detail": "lessor_not_found"})
    employee = manager_client.post("/api/fleet/drivers", json={"full_name": "Ali C", "home_plant_id": str(plant.id)})
    assert employee.json()["lessor_name"] is None


def test_driver_list_filters(db, manager_client):
    plant = plant_of(db)
    body = {"home_plant_id": str(plant.id)}
    manager_client.post("/api/fleet/drivers", json={"full_name": "Zed", **body})
    a = manager_client.post("/api/fleet/drivers", json={"full_name": "Amine", **body}).json()
    manager_client.patch(f"/api/fleet/drivers/{a['id']}", json={"active": False})
    assert [d["full_name"] for d in manager_client.get("/api/fleet/drivers").json()] == ["Amine", "Zed"]
    assert [d["full_name"] for d in manager_client.get("/api/fleet/drivers?active=true").json()] == ["Zed"]


def test_get_one_and_404(db, manager_client):
    v = manager_client.post("/api/fleet/vehicles", json=truck(db)).json()
    assert manager_client.get(f"/api/fleet/vehicles/{v['id']}").json()["id"] == v["id"]
    for kind, code in (("vehicles", "vehicle_not_found"), ("drivers", "driver_not_found")):
        r = manager_client.get(f"/api/fleet/{kind}/{ZERO}")
        assert (r.status_code, r.json()) == (404, {"detail": code})


def test_manager_of_p2_manages_p2(db):
    p2 = plant_of(db, "P2")
    m = client_for_plant(db, p2, "mgr2", Role.MANAGER)
    r = m.post("/api/fleet/vehicles", json=truck(db, home_plant_id=str(p2.id)))
    assert r.status_code == 201
