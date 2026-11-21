"""Shared helpers for concrete tests. Imported as `concrete.helpers` (cashdesk already has a top-level
`helpers` module, so this folder is a package to keep the two apart)."""

import uuid
from datetime import date
from decimal import Decimal

from conftest import login, make_test_client, make_user
from sqlalchemy import select
from sqlalchemy.orm import Session

from oualimp.modules.audit import AuditEvent
from oualimp.modules.identity import Plant, Role, RoleCeiling
from oualimp.modules.pricing import Admixture, PriceItem, PriceKind, PriceList, Product


def priced_plant(db: Session, code: str = "P1") -> tuple[Plant, Product, Admixture]:
    """Plant `code` (reused if it exists) with a Price List valid since 2020-01-01:
    B25 9000.00/m3, Plastifiant 800.00/m3, transport 50.00/km, pump 1500.00/m3 and 100.00/km."""
    plant = db.scalar(select(Plant).where(Plant.code == code))
    if plant is None:
        plant = Plant(code=code, name=f"Centrale {code}")
        db.add(plant)
    b25 = db.scalar(select(Product).where(Product.code == "B25"))
    if b25 is None:
        b25 = Product(code="B25", name="Béton B25")
        db.add(b25)
    adm = db.scalar(select(Admixture).where(Admixture.name == "Plastifiant"))
    if adm is None:
        adm = Admixture(name="Plastifiant", dosage="1 %")
        db.add(adm)
    db.flush()
    price_list = PriceList(
        plant_id=plant.id, valid_from=date(2020, 1, 1), created_by=uuid.uuid4(), created_by_name="Seed"
    )
    db.add(price_list)
    db.flush()
    rows = [
        (PriceKind.PRODUCT_M3, b25.id, "9000.00"),
        (PriceKind.ADMIXTURE_M3, adm.id, "800.00"),
        (PriceKind.TRANSPORT_KM, None, "50.00"),
        (PriceKind.PUMP_M3, None, "1500.00"),
        (PriceKind.PUMP_KM, None, "100.00"),
    ]
    db.add_all(PriceItem(price_list_id=price_list.id, kind=k, ref_id=r, amount=Decimal(a)) for k, r, a in rows)
    db.flush()
    return plant, b25, adm


def order_body(plant, product, customer, **kw) -> dict:
    """A delivered sale of 2.00 m3 at 12 km, no pump, no admixture, no discount (override with `kw`)."""
    body = {
        "plant_id": str(plant.id),
        "kind": "sale",
        "customer_id": None if customer is None else str(customer.id),
        "destination": "Chantier Bab Ezzouar",
        "km": 12,
        "product_id": str(product.id),
        "admixture_id": None,
        "with_pump": False,
        "collected": False,
        "quantity_m3": "2.00",
    }
    return body | kw


def make_order(client, db: Session, customer, **kw) -> dict:
    """POST a collected sale of 2.00 m3 B25 with Plastifiant, no pump, km 0 at Plant P1 (priced on first use):
    total_ttc "23324.00". Returns the created Order's JSON."""
    plant = db.scalar(select(Plant).where(Plant.code == "P1"))
    priced = plant is not None and db.scalar(select(PriceList.id).where(PriceList.plant_id == plant.id)) is not None
    if priced:
        b25 = db.scalar(select(Product).where(Product.code == "B25"))
        adm = db.scalar(select(Admixture).where(Admixture.name == "Plastifiant"))
    else:
        plant, b25, adm = priced_plant(db)
    body = order_body(plant, b25, customer, admixture_id=str(adm.id), collected=True, km=0) | kw
    r = client.post("/api/orders", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def last_event(db: Session) -> AuditEvent:
    return db.scalars(select(AuditEvent).order_by(AuditEvent.seq.desc())).first()


def set_discount_ceiling(db: Session, role: Role, pct: str) -> None:
    db.get(RoleCeiling, role).discount_max_pct = pct
    db.flush()


def client_for_plant(db: Session, plant, username: str, role: Role = Role.COMMERCIAL_AGENT):
    make_user(db, username=username, role=role, plants=[plant])
    c = make_test_client(db)
    assert login(c, username).status_code == 200
    return c


def confirmed_order(client_agent, cashier_client, db: Session, customer, **kw) -> dict:
    o = make_order(client_agent, db, customer, **kw)
    total = o["total_ttc"]
    r_dep = cashier_client.post(
        "/api/deposits", json={"customer_id": str(customer.id), "method": "cash", "amount": total}
    )
    assert r_dep.status_code == 201, r_dep.text
    r_conf = cashier_client.post(f"/api/orders/{o['id']}/confirm-payment")
    assert r_conf.status_code == 200, r_conf.text
    return client_agent.get(f"/api/orders/{o['id']}").json()


def fleet_pair(db: Session, plant: Plant, *, plate: str = "12345-120-16", name: str = "Karim Benali"):
    """A registered mixer truck (capacity 12.00 m3) and an active Driver, both homed at `plant`."""
    from oualimp.modules.fleet import Driver, Ownership, Vehicle, VehicleKind, plate_key

    vehicle = Vehicle(
        kind=VehicleKind.MIXER_TRUCK,
        ownership=Ownership.OWNED,
        plate=plate,
        plate_key=plate_key(plate),
        label="Toupie",
        capacity_m3=Decimal("12.00"),
        home_plant_id=plant.id,
    )
    driver = Driver(full_name=name, home_plant_id=plant.id)
    db.add_all([vehicle, driver])
    db.flush()
    return vehicle, driver
