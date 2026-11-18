from conftest import login
from sqlalchemy import select

from concrete.helpers import order_body, priced_plant
from concrete.test_orders_api import client_for_plant, last_event, set_discount_ceiling
from oualimp.modules.audit import AuditEvent
from oualimp.modules.identity import Role


def test_manager_raises_discount_beyond_agent_ceiling(agent_client, manager_client, admin_client, db, customer, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    plant, b25, adm = priced_plant(db)
    set_discount_ceiling(db, Role.COMMERCIAL_AGENT, "5.00")
    set_discount_ceiling(db, Role.MANAGER, "15.00")
    o = agent_client.post("/api/orders", json=order_body(plant, b25, customer, discount_pct="5.00")).json()
    assert (o["discount_pct"], o["total_ttc"]) == ("5.00", "21705.60")
    # A newer, dearer price list becomes current: the Order must keep its own copied prices.
    new_list = {
        "valid_from": "2026-11-19",
        "transport_km": "50.00",
        "pump_m3": "1500.00",
        "pump_km": "100.00",
        "products": [{"product_id": str(b25.id), "amount": "9999.00"}],
        "admixtures": [{"admixture_id": str(adm.id), "amount": "800.00"}],
    }
    assert admin_client.post(f"/api/plants/{plant.id}/price-lists", json=new_list).status_code == 201
    freezer.move_to("2026-11-19T09:00:00Z")
    assert login(manager_client, "manager").status_code == 200

    r = manager_client.put(f"/api/orders/{o['id']}/discount", json={"discount_pct": "12.00"})
    assert r.status_code == 200
    out = r.json()
    # 2 m3 delivered 12 km from stored 9000 + 12*50 = 9600/m3 -> 19200 HT, -12% = 16896.00, VAT 19% = 3210.24
    assert (out["discount_pct"], out["total_ht"], out["vat"], out["total_ttc"]) == (
        "12.00",
        "16896.00",
        "3210.24",
        "20106.24",
    )
    assert out["prices"]["product_m3"] == "9000.00"
    assert out["unit_price_ht"] == "9600.00"
    ev = last_event(db)
    assert (ev.action, ev.entity_type, str(ev.entity_id)) == ("order.discount_changed", "order", o["id"])
    assert ev.data == {
        "number": o["number"],
        "from": "5.00",
        "to": "12.00",
        "ceiling": "15.00",
        "total_ttc": "20106.24",
    }

    r = manager_client.put(f"/api/orders/{o['id']}/discount", json={"discount_pct": "15.01"})
    assert (r.status_code, r.json()) == (403, {"detail": "discount_above_ceiling"})

    # Same value: no change, no audit event.
    before = db.scalars(select(AuditEvent)).all()
    r = manager_client.put(f"/api/orders/{o['id']}/discount", json={"discount_pct": "12.00"})
    assert (r.status_code, r.json()["total_ttc"]) == (200, "20106.24")
    assert len(db.scalars(select(AuditEvent)).all()) == len(before)


def test_discount_to_total_not_positive(manager_client, agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    set_discount_ceiling(db, Role.MANAGER, "100.00")
    o = agent_client.post("/api/orders", json=order_body(plant, b25, customer)).json()
    r = manager_client.put(f"/api/orders/{o['id']}/discount", json={"discount_pct": "100.00"})
    assert (r.status_code, r.json()) == (422, {"detail": "total_not_positive"})


def test_discount_only_while_awaiting_confirmation_and_for_sales(manager_client, agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    set_discount_ceiling(db, Role.MANAGER, "15.00")
    o = agent_client.post("/api/orders", json=order_body(plant, b25, customer)).json()
    agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Erreur"})
    r = manager_client.put(f"/api/orders/{o['id']}/discount", json={"discount_pct": "1.00"})
    assert (r.status_code, r.json()) == (409, {"detail": "order_not_awaiting_confirmation"})
    internal = agent_client.post(
        "/api/orders", json=order_body(plant, b25, None, kind="internal", internal_recipient="Sarl Ouali")
    ).json()
    r = manager_client.put(f"/api/orders/{internal['id']}/discount", json={"discount_pct": "1.00"})
    assert (r.status_code, r.json()) == (422, {"detail": "not_a_sale"})
    r = manager_client.put("/api/orders/00000000-0000-0000-0000-000000000000/discount", json={"discount_pct": "1.00"})
    assert (r.status_code, r.json()) == (404, {"detail": "order_not_found"})


def test_agent_cannot_change_discount(agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    o = agent_client.post("/api/orders", json=order_body(plant, b25, customer)).json()
    r = agent_client.put(f"/api/orders/{o['id']}/discount", json={"discount_pct": "1.00"})
    assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})
    r = agent_client.post(f"/api/orders/{o['id']}/approve")
    assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})


def test_manager_approves_internal_order_once(agent_client, manager_client, db):
    plant, b25, _ = priced_plant(db)
    o = agent_client.post(
        "/api/orders", json=order_body(plant, b25, None, kind="internal", internal_recipient="Sarl Ouali")
    ).json()
    r = manager_client.post(f"/api/orders/{o['id']}/approve")
    assert (r.status_code, r.json()["status"], r.json()["confirmed_by_name"]) == (200, "open", "Manager")
    ev = last_event(db)
    assert (ev.action, ev.entity_type, str(ev.entity_id)) == ("order.internal_approved", "order", o["id"])
    assert ev.data == {"number": o["number"], "internal_recipient": "Sarl Ouali", "quantity_m3": "2.00"}
    r = manager_client.post(f"/api/orders/{o['id']}/approve")
    assert (r.status_code, r.json()) == (409, {"detail": "order_not_awaiting_confirmation"})


def test_manager_of_other_plant_cannot_approve_or_discount(agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    p2, _, _ = priced_plant(db, "P2")
    mgr2 = client_for_plant(db, p2, "manager2", Role.MANAGER)
    o = agent_client.post(
        "/api/orders", json=order_body(plant, b25, None, kind="internal", internal_recipient="Sarl Ouali")
    ).json()
    r = mgr2.post(f"/api/orders/{o['id']}/approve")
    assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})
    r = mgr2.put(f"/api/orders/{o['id']}/discount", json={"discount_pct": "1.00"})
    assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})


def test_sale_order_cannot_be_approved(manager_client, agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    o = agent_client.post("/api/orders", json=order_body(plant, b25, customer)).json()
    r = manager_client.post(f"/api/orders/{o['id']}/approve")
    assert (r.status_code, r.json()) == (422, {"detail": "not_internal"})
