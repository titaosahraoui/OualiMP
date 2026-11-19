import pytest
from conftest import login
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from oualimp.modules.audit import AuditEvent
from oualimp.modules.identity import Plant
from oualimp.modules.pricing import Admixture, PriceItem, PriceList, Product


@pytest.fixture
def plant(db):
    p = db.scalar(select(Plant).where(Plant.code == "P1"))
    if p is None:
        p = Plant(code="P1", name="Centrale 1")
        db.add(p)
        db.flush()
    return p


@pytest.fixture
def b25(db):
    p = Product(code="B25", name="Béton B25")
    db.add(p)
    db.flush()
    return p


@pytest.fixture
def plastifiant(db):
    a = Admixture(name="Plastifiant", dosage="1 %")
    db.add(a)
    db.flush()
    return a


def body(valid_from, b25, amount="9000.00", admixtures=()):
    return {
        "valid_from": valid_from,
        "transport_km": "50.00",
        "pump_m3": "1500.00",
        "pump_km": "100.00",
        "products": [{"product_id": str(b25.id), "amount": amount}],
        "admixtures": [{"admixture_id": str(a.id), "amount": "800.00"} for a in admixtures],
    }


def url(plant):
    return f"/api/plants/{plant.id}/price-lists"


def test_current_list_is_latest_valid_from_not_future(admin_client, agent_client, freezer, plant, b25):
    freezer.move_to("2026-11-18 10:00:00")
    assert admin_client.post(url(plant), json=body("2026-11-18", b25)).status_code == 201
    assert admin_client.post(url(plant), json=body("2026-11-20", b25, "9500.00")).status_code == 201
    cur = f"/api/plants/{plant.id}/price-list/current"
    r = agent_client.get(cur)
    assert (
        r.status_code,
        r.json()["products"][0]["amount"],
        r.json()["products"][0]["code"],
    ) == (
        200,
        "9000.00",
        "B25",
    )
    freezer.move_to("2026-11-20 10:00:00")
    assert login(agent_client, "commercial_agent").status_code == 200  # the old session idled out
    assert agent_client.get(cur).json()["products"][0]["amount"] == "9500.00"
    assert login(admin_client, "admin").status_code == 200
    lists = admin_client.get(url(plant)).json()
    assert [x["valid_from"] for x in lists] == ["2026-11-20", "2026-11-18"]


def test_no_current_list_404(agent_client, plant):
    r = agent_client.get(f"/api/plants/{plant.id}/price-list/current")
    assert (r.status_code, r.json()) == (404, {"detail": "no_price_list"})


def test_inactive_items_omitted_from_current(admin_client, agent_client, freezer, plant, b25, plastifiant):
    freezer.move_to("2026-11-18 10:00:00")
    assert admin_client.post(url(plant), json=body("2026-11-18", b25, admixtures=[plastifiant])).status_code == 201
    cur = f"/api/plants/{plant.id}/price-list/current"
    assert agent_client.get(cur).json()["admixtures"][0]["name"] == "Plastifiant"
    admin_client.patch(f"/api/admixtures/{plastifiant.id}", json={"active": False})
    assert agent_client.get(cur).json()["admixtures"] == []


def test_cannot_backdate(admin_client, plant, b25, freezer):
    freezer.move_to("2026-11-18 10:00:00")
    r = admin_client.post(url(plant), json=body("2026-11-17", b25))
    assert (r.status_code, r.json()) == (422, {"detail": "valid_from_in_past"})


def test_same_day_correction_wins(admin_client, agent_client, plant, b25, freezer, db):
    freezer.move_to("2026-11-18 10:00:00")
    assert admin_client.post(url(plant), json=body("2026-11-18", b25, "900.00")).status_code == 201
    assert admin_client.post(url(plant), json=body("2026-11-18", b25, "9000.00")).status_code == 201
    assert len(db.scalars(select(PriceList)).all()) == 2
    cur = agent_client.get(f"/api/plants/{plant.id}/price-list/current").json()
    assert cur["products"][0]["amount"] == "9000.00"
    listed = admin_client.get(url(plant)).json()
    assert [x["id"] for x in listed][0] == cur["id"]
    r = admin_client.post(url(plant), json=body("2026-11-17", b25))
    assert (r.status_code, r.json()) == (422, {"detail": "valid_from_in_past"})


def test_refused_list_writes_nothing(admin_client, plant, b25, db, freezer):
    freezer.move_to("2026-11-18 10:00:00")
    b = body("2026-11-18", b25)
    b["products"] = []
    r = admin_client.post(url(plant), json=b)
    assert (r.status_code, r.json()) == (422, {"detail": "products_required"})
    b = body("2026-11-18", b25)
    b["admixtures"] = [{"admixture_id": "00000000-0000-4000-8000-000000000000", "amount": "1.00"}]
    r = admin_client.post(url(plant), json=b)
    assert (r.status_code, r.json()) == (404, {"detail": "admixture_not_found"})
    b = body("2026-11-18", b25)
    b["products"][0]["product_id"] = "00000000-0000-4000-8000-000000000000"
    r = admin_client.post(url(plant), json=b)
    assert (r.status_code, r.json()) == (404, {"detail": "product_not_found"})
    assert db.scalars(select(PriceList)).all() == []
    assert db.scalars(select(PriceItem)).all() == []


def test_only_admin_manages_lists(agent_client, manager_client, plant, b25):
    assert agent_client.post(url(plant), json=body("2026-11-30", b25)).json() == {"detail": "forbidden_role"}
    assert manager_client.get(url(plant)).json() == {"detail": "forbidden_role"}


def test_agent_of_other_plant_forbidden(agent_client, db):
    p2 = Plant(code="P2", name="Centrale 2")
    db.add(p2)
    db.flush()
    r = agent_client.get(f"/api/plants/{p2.id}/price-list/current")
    assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})


def test_price_rows_are_append_only(admin_client, plant, b25, db, freezer):
    freezer.move_to("2026-11-18 10:00:00")
    admin_client.post(url(plant), json=body("2026-11-18", b25))
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("update price_item set amount = 1"))
    db.rollback()


def test_price_list_created_is_audited(admin_client, plant, b25, plastifiant, db, freezer):
    freezer.move_to("2026-11-18 10:00:00")
    admin_client.post(url(plant), json=body("2026-11-18", b25, admixtures=[plastifiant]))
    ev = db.scalars(select(AuditEvent).order_by(AuditEvent.seq.desc())).first()
    assert ev.action == "price_list.created"
    assert ev.data["products"] == {"B25": "9000.00"}
    assert ev.data["admixtures"] == {"Plastifiant": "800.00"}
    assert ev.data["valid_from"] == "2026-11-18"
    assert ev.data["transport_km"] == "50.00"
