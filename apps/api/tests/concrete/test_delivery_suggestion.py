from datetime import UTC, datetime
from decimal import Decimal

from conftest import client_as
from sqlalchemy import select

from concrete.helpers import confirmed_order, fleet_pair, make_order, priced_plant
from oualimp.modules.fleet import Ownership, Vehicle, VehicleKind, plate_key
from oualimp.modules.identity import Plant, Role


def vehicle(db, plant, kind=VehicleKind.MIXER_TRUCK, plate="11111-120-16", capacity="8.00", **kw) -> Vehicle:
    v = Vehicle(
        kind=kind,
        ownership=Ownership.OWNED,
        plate=plate,
        plate_key=plate_key(plate),
        label=kw.pop("label", "Toupie"),
        capacity_m3=None if capacity is None else Decimal(capacity),
        home_plant_id=plant.id,
        **kw,
    )
    db.add(v)
    db.flush()
    return v


def suggest(client, plant, quantity="30.00"):
    r = client.get("/api/delivery-suggestion", params={"plant_id": str(plant.id), "quantity_m3": quantity})
    assert r.status_code == 200, r.text
    return r.json()


def test_available_trucks_and_rotations_with_the_largest_load(agent_client, db):
    plant, _, _ = priced_plant(db)
    small = vehicle(db, plant, plate="11111-120-16", capacity="8.00", label="Toupie A")
    big = vehicle(db, plant, plate="22222-120-16", capacity="12.00", label="Toupie B")
    s = suggest(agent_client, plant, "30.00")
    assert [t["id"] for t in s["trucks"]] == [str(small.id), str(big.id)]
    assert (s["load_m3"], s["rotations"], s["busy_trucks"]) == ("12.00", 3, 0)
    assert s["trucks"][1] == {
        "id": str(big.id),
        "label": "Toupie B",
        "plate": "22222-120-16",
        "capacity_m3": "12.00",
        "rented": False,
    }


def test_unavailable_trucks_are_left_out(agent_client, db):
    plant, _, _ = priced_plant(db)
    other = Plant(code="P2", name="Centrale 2")
    db.add(other)
    db.flush()
    vehicle(db, plant, plate="11111-120-16", active=False)
    vehicle(db, plant, plate="22222-120-16", out_of_service_since=datetime(2026, 1, 1, tzinfo=UTC))
    vehicle(db, other, plate="33333-120-16")
    s = suggest(agent_client, plant)
    assert (s["trucks"], s["rotations"], s["load_m3"]) == ([], None, None)


def test_a_truck_being_loaded_is_busy(agent_client, cashier_client, db, customer):
    o = confirmed_order(agent_client, cashier_client, db, customer, collected=False, km=12)
    plant = db.scalar(select(Plant).where(Plant.code == "P1"))
    truck, driver = fleet_pair(db, plant)
    w = agent_client.post(
        f"/api/orders/{o['id']}/withdrawals",
        json={"quantity_m3": "1.00", "vehicle_id": str(truck.id), "driver_id": str(driver.id)},
    )
    assert w.status_code == 201, w.text
    s = suggest(agent_client, plant)
    assert (s["trucks"], s["busy_trucks"]) == ([], 1)


def test_a_pump_on_an_unfinished_order_is_busy(agent_client, db, customer):
    plant, _, _ = priced_plant(db)
    free = vehicle(db, plant, kind=VehicleKind.PUMP, plate="44444-120-16", capacity=None, label="Pompe A")
    taken = vehicle(db, plant, kind=VehicleKind.PUMP, plate="55555-120-16", capacity=None, label="Pompe B")
    make_order(agent_client, db, customer, with_pump=True, collected=False, km=12, pump_vehicle_id=str(taken.id))
    s = suggest(agent_client, plant)
    assert ([p["id"] for p in s["pumps"]], s["busy_pumps"]) == ([str(free.id)], 1)
    assert set(s["pumps"][0]) == {"id", "label", "plate", "rented"}


def test_other_plant_is_forbidden(db):
    plant, _, _ = priced_plant(db, "P9")
    agent = client_as(db, Role.COMMERCIAL_AGENT)  # only Plant P1
    r = agent.get("/api/delivery-suggestion", params={"plant_id": str(plant.id), "quantity_m3": "5.00"})
    assert r.status_code == 403
