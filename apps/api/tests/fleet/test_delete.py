"""Hard delete of fleet rows: Admin only, only while nothing refers to the row; deactivation stays the usual way."""

from concrete.helpers import confirmed_order, fleet_pair, make_order
from fleet.helpers import ZERO, audited, lessor, plant_of, truck


def test_admin_deletes_an_unreferenced_vehicle_and_the_journal_keeps_a_snapshot(db, admin_client):
    v = admin_client.post("/api/fleet/vehicles", json=truck(db)).json()
    assert v["deletable"] is True

    r = admin_client.delete(f"/api/fleet/vehicles/{v['id']}")

    assert r.status_code == 204, r.text
    assert admin_client.get(f"/api/fleet/vehicles/{v['id']}").status_code == 404
    [event] = audited(db, "vehicle.deleted")
    assert str(event.entity_id) == v["id"]
    assert event.data["plate"] == "12345-116-16"
    assert event.data["label"] == "Toupie 1"
    assert event.data["capacity_m3"] == "8.00"
    assert event.data["home_plant"] == "P1"


def pump_on_an_order(db, admin_client, agent_client, customer) -> dict:
    order = make_order(agent_client, db, customer, with_pump=True, collected=False, km=12)
    pump = admin_client.post("/api/fleet/vehicles", json=truck(db, kind="pump", capacity_m3=None, label="Pompe")).json()
    r = agent_client.put(f"/api/orders/{order['id']}/pump", json={"pump_vehicle_id": pump["id"]})
    assert r.status_code == 200, r.text
    return pump


def test_a_vehicle_an_order_uses_cannot_be_deleted(db, admin_client, agent_client, customer):
    pump = pump_on_an_order(db, admin_client, agent_client, customer)
    spare = admin_client.post("/api/fleet/vehicles", json=truck(db, plate="222-2", label="Toupie 2")).json()

    listed = {v["id"]: v["deletable"] for v in admin_client.get("/api/fleet/vehicles").json()}
    assert listed == {pump["id"]: False, spare["id"]: True}
    assert admin_client.get(f"/api/fleet/vehicles/{pump['id']}").json()["deletable"] is False

    r = admin_client.delete(f"/api/fleet/vehicles/{pump['id']}")
    assert (r.status_code, r.json()) == (409, {"detail": "in_use"})
    assert admin_client.get(f"/api/fleet/vehicles/{pump['id']}").status_code == 200
    assert audited(db, "vehicle.deleted") == []


def test_only_an_admin_deletes(db, manager_client):
    v = manager_client.post("/api/fleet/vehicles", json=truck(db)).json()
    r = manager_client.delete(f"/api/fleet/vehicles/{v['id']}")
    assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})


def test_deleting_an_unknown_vehicle_is_404(admin_client):
    r = admin_client.delete(f"/api/fleet/vehicles/{ZERO}")
    assert (r.status_code, r.json()) == (404, {"detail": "vehicle_not_found"})


def driver(client, db, **kw) -> dict:
    body = {"full_name": "Karim Benali", "phone": "0555000000", "home_plant_id": str(plant_of(db).id)} | kw
    r = client.post("/api/fleet/drivers", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_admin_deletes_an_unreferenced_driver(db, admin_client):
    d = driver(admin_client, db)
    assert d["deletable"] is True

    assert admin_client.delete(f"/api/fleet/drivers/{d['id']}").status_code == 204

    assert admin_client.get(f"/api/fleet/drivers/{d['id']}").status_code == 404
    [event] = audited(db, "driver.deleted")
    assert (str(event.entity_id), event.data["full_name"], event.data["home_plant"]) == (d["id"], "Karim Benali", "P1")


def test_a_driver_on_a_delivery_note_cannot_be_deleted(db, admin_client, agent_client, cashier_client, customer):
    order = confirmed_order(agent_client, cashier_client, db, customer, collected=False, km=12)
    v, d = fleet_pair(db, plant_of(db))
    r = agent_client.post(
        f"/api/orders/{order['id']}/withdrawals",
        json={"quantity_m3": "1.00", "vehicle_id": str(v.id), "driver_id": str(d.id)},
    )
    assert r.status_code == 201, r.text

    assert admin_client.get(f"/api/fleet/drivers/{d.id}").json()["deletable"] is False
    r = admin_client.delete(f"/api/fleet/drivers/{d.id}")
    assert (r.status_code, r.json()) == (409, {"detail": "in_use"})
    r = admin_client.delete(f"/api/fleet/vehicles/{v.id}")
    assert (r.status_code, r.json()) == (409, {"detail": "in_use"})


def test_admin_deletes_an_unreferenced_lessor(db, admin_client):
    ls = lessor(admin_client)
    assert ls["deletable"] is True

    assert admin_client.delete(f"/api/fleet/lessors/{ls['id']}").status_code == 204

    assert admin_client.get("/api/fleet/lessors").json() == []
    [event] = audited(db, "lessor.deleted")
    assert (str(event.entity_id), event.data["name"], event.data["phone"]) == (ls["id"], "Loueur SARL", "0555123456")


def test_a_lessor_with_a_driver_or_vehicle_cannot_be_deleted(db, admin_client):
    with_driver, with_vehicle = lessor(admin_client, "Avec chauffeur"), lessor(admin_client, "Avec camion")
    driver(admin_client, db, lessor_id=with_driver["id"])
    admin_client.post("/api/fleet/vehicles", json=truck(db, ownership="rented", lessor_id=with_vehicle["id"]))

    assert [x["deletable"] for x in admin_client.get("/api/fleet/lessors").json()] == [False, False]
    for ls in (with_driver, with_vehicle):
        r = admin_client.delete(f"/api/fleet/lessors/{ls['id']}")
        assert (r.status_code, r.json()) == (409, {"detail": "in_use"})


def test_only_an_admin_deletes_drivers_and_lessors(db, manager_client):
    d = driver(manager_client, db)
    ls = lessor(manager_client)
    for url in (f"/api/fleet/drivers/{d['id']}", f"/api/fleet/lessors/{ls['id']}"):
        r = manager_client.delete(url)
        assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})
