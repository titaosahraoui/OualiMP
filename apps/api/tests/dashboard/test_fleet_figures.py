import pytest
from concrete.helpers import client_for_plant, confirmed_order, fleet_pair, make_order, priced_plant
from fleet.helpers import lessor as make_lessor
from sqlalchemy import select

from oualimp.config import get_settings
from oualimp.modules.concrete import Withdrawal
from oualimp.modules.fleet import Ownership, Vehicle, VehicleKind, plate_key
from oualimp.modules.identity import Plant, Role


@pytest.fixture(autouse=True)
def long_sessions(monkeypatch):
    monkeypatch.setattr(get_settings(), "session_idle_minutes", 10_000)


def p1(db):
    return db.scalar(select(Plant).where(Plant.code == "P1"))


def load(agent, guard, order, vehicle, driver, qty="1.00", exit_=True) -> dict:
    r = agent.post(
        f"/api/orders/{order['id']}/withdrawals",
        json={"quantity_m3": qty, "vehicle_id": str(vehicle.id), "driver_id": str(driver.id)},
    )
    assert r.status_code == 201, r.text
    w = r.json()
    if exit_:
        assert guard.post("/api/gate/exits", json={"number": w["number"]}).status_code == 200
    return w


def figures(client, **params):
    r = client.get("/api/dashboard/fleet", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_figures_count_exited_in_period_only(
    admin_client, agent_client, cashier_client, guard_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer, quantity_m3="8.00", collected=False, km=10)
    v, d = fleet_pair(db, p1(db))
    load(agent_client, guard_client, o, v, d, "1.00")  # counts on 2026-11-18
    load(agent_client, guard_client, o, v, d, "0.50", exit_=False)  # created: excluded
    w = load(agent_client, guard_client, o, v, d, "0.70", exit_=False)
    r = agent_client.post(f"/api/withdrawals/{w['id']}/cancel", json={"reason": "Erreur de saisie"})
    assert r.status_code == 200, r.text  # cancelled: excluded
    freezer.move_to("2026-11-18T23:30:00Z")  # Algiers 2026-11-19 00:30
    load(agent_client, guard_client, o, v, d, "2.00")
    freezer.move_to("2026-11-21T10:00:00Z")
    load(agent_client, guard_client, o, v, d, "3.00")  # outside the period
    f = figures(admin_client, **{"from": "2026-11-18", "to": "2026-11-19"})
    [t] = f["trucks"]
    assert (t["loads"], t["m3"], t["days_used"]) == (2, "3.00", 2)
    assert f["totals"]["owned_loads"] == 2
    only19 = figures(admin_client, **{"from": "2026-11-19", "to": "2026-11-19"})
    assert (only19["trucks"][0]["loads"], only19["trucks"][0]["m3"]) == (1, "2.00")


def test_est_km_is_round_trip(admin_client, agent_client, cashier_client, guard_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer, collected=False, km=15)
    v, d = fleet_pair(db, p1(db))
    load(agent_client, guard_client, o, v, d, "1.00")
    load(agent_client, guard_client, o, v, d, "0.50")
    f = figures(admin_client)
    assert f["trucks"][0]["est_km"] == "60.00"
    assert f["drivers"][0]["est_km"] == "60.00"
    assert (f["drivers"][0]["loads"], f["drivers"][0]["m3"]) == (2, "1.50")


def test_rented_truck_counted_under_lessor(
    admin_client, agent_client, cashier_client, guard_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    lz = make_lessor(admin_client)
    o = confirmed_order(agent_client, cashier_client, db, customer, collected=False, km=10)
    v, d = fleet_pair(db, p1(db))
    v.ownership = Ownership.RENTED
    v.lessor_id = lz["id"]
    db.flush()
    load(agent_client, guard_client, o, v, d, "1.25")
    f = figures(admin_client)
    assert f["trucks"][0]["lessor_name"] == "Loueur SARL"
    assert f["trucks"][0]["ownership"] == "rented"
    [row] = f["lessors"]
    assert row["name"] == "Loueur SARL"
    assert (row["truck_loads"], row["truck_m3"], row["truck_est_km"]) == (1, "1.25", "20.00")
    assert (row["pump_orders"], row["pump_m3"]) == (0, "0.00")
    assert (f["totals"]["rented_loads"], f["totals"]["rented_m3"]) == (1, "1.25")
    assert (f["totals"]["owned_loads"], f["totals"]["owned_m3"]) == (0, "0.00")


def test_pump_figures(admin_client, agent_client, cashier_client, guard_client, db, customer, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    make_order(agent_client, db, customer)  # prices the Plant
    lz = make_lessor(admin_client)
    pump = Vehicle(
        kind=VehicleKind.PUMP,
        ownership=Ownership.RENTED,
        lessor_id=lz["id"],
        plate="99999-120-16",
        plate_key=plate_key("99999-120-16"),
        label="Pompe 1",
        home_plant_id=p1(db).id,
    )
    db.add(pump)
    db.flush()
    o = confirmed_order(
        agent_client, cashier_client, db, customer, collected=False, with_pump=True, km=5, pump_vehicle_id=str(pump.id)
    )
    v, d = fleet_pair(db, p1(db))
    load(agent_client, guard_client, o, v, d, "1.00")
    load(agent_client, guard_client, o, v, d, "0.50")
    f = figures(admin_client)
    [pf] = f["pumps"]
    assert (pf["label"], pf["orders"], pf["m3"], pf["ownership"], pf["lessor_name"]) == (
        "Pompe 1",
        1,
        "1.50",
        "rented",
        "Loueur SARL",
    )
    [row] = f["lessors"]
    assert (row["pump_orders"], row["pump_m3"], row["truck_loads"]) == (1, "1.50", 0)
    assert [t["label"] for t in f["trucks"]] == ["Toupie"]


def test_pump_figures_include_collected_orders(
    admin_client, agent_client, cashier_client, guard_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    make_order(agent_client, db, customer)  # prices the Plant
    lz = make_lessor(admin_client)
    pump = Vehicle(
        kind=VehicleKind.PUMP,
        ownership=Ownership.RENTED,
        lessor_id=lz["id"],
        plate="99999-120-16",
        plate_key=plate_key("99999-120-16"),
        label="Pompe 1",
        home_plant_id=p1(db).id,
    )
    db.add(pump)
    db.flush()
    o = confirmed_order(
        agent_client, cashier_client, db, customer, collected=True, with_pump=True, km=5, pump_vehicle_id=str(pump.id)
    )
    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals", json={"quantity_m3": "1.00", "truck": "T1", "driver": "D1"}
    ).json()
    assert guard_client.post("/api/gate/exits", json={"number": w["number"]}).status_code == 200
    f = figures(admin_client)
    assert f["trucks"] == [] and f["drivers"] == []  # a Collected load names no Vehicle
    [pf] = f["pumps"]
    assert (pf["orders"], pf["m3"]) == (1, "1.00")
    [row] = f["lessors"]
    assert (row["pump_orders"], row["pump_m3"], row["truck_loads"]) == (1, "1.00", 0)


def test_old_withdrawals_without_vehicle_skipped(
    admin_client, agent_client, cashier_client, guard_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    r = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals", json={"quantity_m3": "1.00", "truck": "T1", "driver": "D1"}
    )
    w = r.json()
    assert guard_client.post("/api/gate/exits", json={"number": w["number"]}).status_code == 200
    wd = db.scalar(select(Withdrawal).where(Withdrawal.number == w["number"]))
    wd.vehicle_id = None
    wd.driver_id = None
    db.flush()
    f = figures(admin_client)
    assert f["trucks"] == [] and f["drivers"] == [] and f["totals"]["owned_loads"] == 0


def test_empty_period_zeros(admin_client, freezer):
    freezer.move_to("2026-11-18T10:00:00Z")
    f = figures(admin_client)
    assert f["trucks"] == [] and f["drivers"] == [] and f["pumps"] == [] and f["lessors"] == []
    assert f["totals"] == {"owned_loads": 0, "rented_loads": 0, "owned_m3": "0.00", "rented_m3": "0.00"}


def test_period_rules(admin_client):
    r = admin_client.get("/api/dashboard/fleet", params={"from": "2026-11-19", "to": "2026-11-18"})
    assert (r.status_code, r.json()["detail"]) == (422, "range_invalid")
    r = admin_client.get("/api/dashboard/fleet", params={"from": "2025-01-01", "to": "2026-11-18"})
    assert (r.status_code, r.json()["detail"]) == (422, "range_too_long")


def test_manager_limited_to_own_plants(
    admin_client, manager_client, agent_client, cashier_client, guard_client, db, customer, freezer
):
    freezer.move_to("2026-11-18T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer, collected=False, km=10)
    v, d = fleet_pair(db, p1(db))
    load(agent_client, guard_client, o, v, d, "1.00")
    other = Plant(code="P2", name="Centrale 2")
    db.add(other)
    db.flush()
    # a load at P2, which the Manager (P1 only) must never see
    p2, _, _ = priced_plant(db, "P2")
    agent2 = client_for_plant(db, p2, "agent2")
    cashier2 = client_for_plant(db, p2, "cashier2", Role.CASHIER)
    guard2 = client_for_plant(db, p2, "guard2", Role.GATE_GUARD)
    o2 = confirmed_order(agent2, cashier2, db, customer, plant_id=str(p2.id), collected=False, km=10)
    v2, d2 = fleet_pair(db, p2, plate="54321-120-16", name="Autre Chauffeur")
    load(agent2, guard2, o2, v2, d2, "1.00")
    assert len(figures(admin_client)["trucks"]) == 2
    assert len(figures(admin_client, plant_id=str(p1(db).id))["trucks"]) == 1
    assert [t["vehicle_id"] for t in figures(manager_client)["trucks"]] == [str(v.id)]
    assert len(figures(manager_client, plant_id=str(p1(db).id))["trucks"]) == 1
    r = manager_client.get("/api/dashboard/fleet", params={"plant_id": str(other.id)})
    assert (r.status_code, r.json()["detail"]) == (403, "plant_forbidden")


def test_agent_forbidden(agent_client, guard_client):
    for c in (agent_client, guard_client):
        r = c.get("/api/dashboard/fleet")
        assert (r.status_code, r.json()["detail"]) == (403, "forbidden_role")
