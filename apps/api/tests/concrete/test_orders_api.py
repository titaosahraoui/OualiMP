import pytest
from conftest import login
from sqlalchemy import select

from concrete.helpers import (
    client_for_plant,
    confirmed_order,
    last_event,
    order_body,
    priced_plant,
    set_discount_ceiling,
)
from oualimp.modules.audit import AuditEvent
from oualimp.modules.identity import Plant, Role


def test_create_sale_order_copies_prices_and_numbers(agent_client, db, customer, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    plant, b25, adm = priced_plant(db)
    r = agent_client.post(
        "/api/orders",
        json=order_body(plant, b25, customer, admixture_id=str(adm.id), km=12, with_pump=True, quantity_m3="10.50"),
    )
    o = r.json()
    assert r.status_code == 201
    assert (o["number"], o["status"], o["unit_price_ht"], o["total_ttc"]) == (
        "CMD-P1-2026-000001",
        "awaiting_payment",
        "11900.00",
        "150118.50",
    )
    assert (o["pump_travel_ht"], o["total_ht"], o["vat_rate"], o["vat"], o["discount_pct"]) == (
        "1200.00",
        "126150.00",
        "19.00",
        "23968.50",
        "0.00",
    )
    assert o["prices"] == {
        "product_m3": "9000.00",
        "admixture_m3": "800.00",
        "transport_km": "50.00",
        "pump_m3": "1500.00",
        "pump_km": "100.00",
    }
    assert o["plant"] == {"id": str(plant.id), "code": "P1", "name": plant.name}
    assert o["product"] == {"id": str(b25.id), "code": "B25", "name": "Béton B25"}
    assert o["admixture"] == {"id": str(adm.id), "name": "Plastifiant", "dosage": "1 %"}
    assert (o["customer_id"], o["customer_name"], o["kind"], o["quantity_m3"], o["km"]) == (
        str(customer.id),
        "Ali Benali",
        "sale",
        "10.50",
        12,
    )
    assert (o["created_by_name"], o["confirmed_at"], o["internal_recipient"]) == ("Commercial_Agent", None, None)
    assert agent_client.get(f"/api/customers/{customer.id}/account").json()["balance"] == "0.00"  # nothing charged yet


def test_quote_matches_created_order(agent_client, db, customer):
    plant, b25, adm = priced_plant(db)
    body = order_body(plant, b25, customer, admixture_id=str(adm.id), km=12, with_pump=True, quantity_m3="10.50")
    q = agent_client.post("/api/orders/quote", json=body)
    assert q.status_code == 200
    assert q.json() == {
        "unit_price_ht": "11900.00",
        "pump_travel_ht": "1200.00",
        "total_ht": "126150.00",
        "vat_rate": "19.00",
        "vat": "23968.50",
        "total_ttc": "150118.50",
    }
    o = agent_client.post("/api/orders", json=body).json()
    assert o["total_ttc"] == q.json()["total_ttc"]


def test_cashier_and_manager_may_quote(cashier_client, manager_client, db, customer):
    plant, b25, _ = priced_plant(db)
    for c in (cashier_client, manager_client):
        assert c.post("/api/orders/quote", json=order_body(plant, b25, customer)).status_code == 200


def test_collected_without_pump_stores_km_zero_and_matches_task5_total(agent_client, db, customer):
    plant, b25, adm = priced_plant(db)
    body = order_body(plant, b25, customer, admixture_id=str(adm.id), collected=True, km=0, quantity_m3="2.00")
    o = agent_client.post("/api/orders", json=body).json()
    assert (o["km"], o["unit_price_ht"], o["total_ttc"]) == (0, "9800.00", "23324.00")
    o = agent_client.post("/api/orders", json=body | {"km": 30}).json()
    assert (o["km"], o["total_ttc"]) == (0, "23324.00")


def test_new_price_list_does_not_change_existing_order(admin_client, agent_client, db, customer, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    plant, b25, adm = priced_plant(db)
    body = order_body(plant, b25, customer)
    o = agent_client.post("/api/orders", json=body).json()
    new_list = {
        "valid_from": "2026-11-19",
        "transport_km": "50.00",
        "pump_m3": "1500.00",
        "pump_km": "100.00",
        "products": [{"product_id": str(b25.id), "amount": "9999.00"}],
        "admixtures": [{"admixture_id": str(adm.id), "amount": "800.00"}],
    }
    assert admin_client.post(f"/api/plants/{plant.id}/price-lists", json=new_list).status_code == 201
    # A list dated tomorrow does not affect today's quotes.
    assert agent_client.post("/api/orders/quote", json=body).json()["total_ttc"] == o["total_ttc"]
    freezer.move_to("2026-11-19T09:00:00Z")
    assert login(agent_client, "commercial_agent").status_code == 200  # the old session idled out
    again = agent_client.get(f"/api/orders/{o['id']}").json()
    assert (again["total_ttc"], again["unit_price_ht"], again["prices"]["product_m3"]) == (
        o["total_ttc"],
        o["unit_price_ht"],
        "9000.00",
    )
    assert agent_client.post("/api/orders/quote", json=body).json()["unit_price_ht"] == "10599.00"


def test_discount_above_agent_ceiling(agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    set_discount_ceiling(db, Role.COMMERCIAL_AGENT, "5.00")
    r = agent_client.post("/api/orders", json=order_body(plant, b25, customer, discount_pct="5.00"))
    assert (r.status_code, r.json()["discount_pct"]) == (201, "5.00")
    ev = last_event(db)
    assert (ev.action, ev.entity_type, str(ev.entity_id)) == ("order.discount_granted", "order", r.json()["id"])
    assert ev.data == {"number": r.json()["number"], "discount_pct": "5.00", "ceiling": "5.00"}
    r = agent_client.post("/api/orders", json=order_body(plant, b25, customer, discount_pct="5.01"))
    assert (r.status_code, r.json()) == (403, {"detail": "discount_above_ceiling"})
    r = agent_client.post("/api/orders/quote", json=order_body(plant, b25, customer, discount_pct="5.01"))
    assert (r.status_code, r.json()) == (403, {"detail": "discount_above_ceiling"})


def test_discount_rounding_half_up(admin_client, db, customer):
    plant, b25, adm = priced_plant(db)
    body = order_body(
        plant, b25, customer, admixture_id=str(adm.id), km=12, with_pump=True, quantity_m3="10.50", discount_pct="5.00"
    )
    o = admin_client.post("/api/orders", json=body).json()
    assert (o["total_ht"], o["vat"], o["total_ttc"]) == ("119842.50", "22770.08", "142612.58")
    ev = last_event(db)
    assert ev.data["ceiling"] is None  # Admin: unlimited


def test_no_discount_is_not_audited(agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    r = agent_client.post("/api/orders", json=order_body(plant, b25, customer))
    assert r.status_code == 201
    granted = db.scalars(select(AuditEvent).where(AuditEvent.action == "order.discount_granted")).all()
    assert granted == []


def test_other_plant_is_forbidden_and_hidden(agent_client, db, customer):
    priced_plant(db)
    p2, b25, _ = priced_plant(db, "P2")
    agent2 = client_for_plant(db, p2, "agent2")
    o2 = agent2.post("/api/orders", json=order_body(p2, b25, customer))
    assert (o2.status_code, o2.json()["number"]) == (201, "CMD-P2-2026-000001")
    o2 = o2.json()
    r = agent_client.get(f"/api/orders/{o2['id']}")
    assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})
    assert [o["id"] for o in agent_client.get("/api/orders").json()["items"]] == []
    assert [o["id"] for o in agent2.get("/api/orders").json()["items"]] == [o2["id"]]
    for path in ("/api/orders", "/api/orders/quote"):
        r = agent_client.post(path, json=order_body(p2, b25, customer))
        assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})
    r = agent_client.post(f"/api/orders/{o2['id']}/cancel", json={"reason": "Erreur"})
    assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})
    r = agent_client.get(f"/api/orders?plant_id={p2.id}")
    assert (r.status_code, r.json()) == (403, {"detail": "plant_forbidden"})


@pytest.mark.parametrize(
    "kw,code",
    [
        ({"collected": False, "km": 0}, "km_required"),
        ({"collected": True, "with_pump": True, "km": 0}, "km_required"),
        ({"km": 501}, "invalid_request"),
        ({"quantity_m3": "0"}, "invalid_request"),
        ({"quantity_m3": "1.005"}, "invalid_request"),
        ({"quantity_m3": "10000.00"}, "invalid_request"),
        ({"destination": " "}, "destination_required"),
        ({"discount_pct": "100.00"}, "total_not_positive"),  # as admin (unlimited ceiling)
        ({"customer_id": None}, "customer_required"),
        ({"quantity_m3": "9999.99", "km": 500, "with_pump": True}, None),  # big but fine
    ],
)
def test_validation(admin_client, db, customer, kw, code):
    plant, b25, _ = priced_plant(db)
    r = admin_client.post("/api/orders", json=order_body(plant, b25, customer, **kw))
    if code is None:
        assert r.status_code == 201
    else:
        assert (r.status_code, r.json()) == (422, {"detail": code})


def test_customer_and_catalogue_errors(agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    customer.active = False
    db.flush()
    r = agent_client.post("/api/orders", json=order_body(plant, b25, customer))
    assert (r.status_code, r.json()) == (422, {"detail": "customer_inactive"})
    customer.active = True
    db.flush()
    r = agent_client.post("/api/orders", json=order_body(plant, b25, customer, customer_id=str(plant.id)))
    assert (r.status_code, r.json()) == (404, {"detail": "customer_not_found"})
    r = agent_client.post("/api/orders", json=order_body(plant, b25, customer, product_id=str(plant.id)))
    assert (r.status_code, r.json()) == (404, {"detail": "product_not_found"})
    r = agent_client.post("/api/orders", json=order_body(plant, b25, customer, admixture_id=str(plant.id)))
    assert (r.status_code, r.json()) == (404, {"detail": "admixture_not_found"})
    b25.active = False
    db.flush()
    r = agent_client.post("/api/orders", json=order_body(plant, b25, customer))
    assert (r.status_code, r.json()) == (422, {"detail": "product_inactive"})


def test_plant_inactive_and_unknown(admin_client, db, customer):
    plant, b25, _ = priced_plant(db)
    plant.active = False
    db.flush()
    r = admin_client.post("/api/orders", json=order_body(plant, b25, customer))
    assert (r.status_code, r.json()) == (422, {"detail": "plant_inactive"})
    r = admin_client.post("/api/orders", json=order_body(plant, b25, customer, plant_id=str(b25.id)))
    assert (r.status_code, r.json()) == (404, {"detail": "plant_not_found"})


def test_plant_without_price_list(admin_client, db, customer):
    _, b25, _ = priced_plant(db)
    bare = Plant(code="P3", name="Centrale 3")
    db.add(bare)
    db.flush()
    r = admin_client.post("/api/orders", json=order_body(bare, b25, customer))
    assert (r.status_code, r.json()) == (422, {"detail": "no_price_list"})


def test_internal_order_has_no_price(agent_client, db):
    plant, b25, _ = priced_plant(db)
    body = order_body(plant, b25, None, kind="internal", internal_recipient="Sarl Ouali")
    r = agent_client.post("/api/orders", json=body)
    o = r.json()
    assert r.status_code == 201
    assert (o["number"], o["total_ttc"], o["status"], o["internal_recipient"]) == (
        "CMD-P1-2026-000001",
        None,
        "awaiting_payment",
        "Sarl Ouali",
    )
    assert (o["prices"], o["unit_price_ht"], o["total_ht"], o["vat"], o["vat_rate"]) == (None, None, None, None, None)
    assert (o["customer_id"], o["customer_name"]) == (None, None)
    q = agent_client.post("/api/orders/quote", json=body)
    assert q.json() == dict.fromkeys(["unit_price_ht", "pump_travel_ht", "total_ht", "vat_rate", "vat", "total_ttc"])
    r = agent_client.post("/api/orders", json=order_body(plant, b25, None, kind="internal"))
    assert (r.status_code, r.json()) == (422, {"detail": "internal_recipient_required"})


def test_refused_order_leaves_no_number_gap(agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    assert agent_client.post("/api/orders", json=order_body(plant, b25, customer, km=0)).json() == {
        "detail": "km_required"
    }
    assert agent_client.post("/api/orders", json=order_body(plant, b25, customer)).json()["number"] == (
        "CMD-P1-2026-000001"
    )


def test_cancel_unconfirmed_only(agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    o = agent_client.post("/api/orders", json=order_body(plant, b25, customer)).json()
    r = agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Client a annulé"})
    assert (r.status_code, r.json()["status"], r.json()["cancel_reason"]) == (200, "closed_early", "Client a annulé")
    ev = last_event(db)
    assert (ev.action, ev.entity_type, str(ev.entity_id)) == ("order.cancelled", "order", o["id"])
    assert ev.data == {"number": o["number"], "reason": "Client a annulé"}
    r = agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Encore"})
    assert (r.status_code, r.json()) == (409, {"detail": "order_not_cancellable"})
    r = agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "x"})
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})


def test_confirmed_order_is_not_cancellable(agent_client, cashier_client, db, customer):
    o = confirmed_order(agent_client, cashier_client, db, customer)
    assert (o["status"], o["confirmed_by_name"]) == ("open", "Cashier")
    assert o["confirmed_at"] is not None
    r = agent_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Trop tard"})
    assert (r.status_code, r.json()) == (409, {"detail": "order_not_cancellable"})


def test_unknown_order_404(agent_client):
    r = agent_client.get("/api/orders/00000000-0000-0000-0000-000000000000")
    assert (r.status_code, r.json()) == (404, {"detail": "order_not_found"})


def test_list_filters(agent_client, cashier_client, db, customer):
    plant, b25, _ = priced_plant(db)
    a = agent_client.post("/api/orders", json=order_body(plant, b25, customer)).json()
    b = agent_client.post("/api/orders", json=order_body(plant, b25, customer)).json()
    agent_client.post(f"/api/orders/{a['id']}/cancel", json={"reason": "Erreur"})
    ids = [o["id"] for o in cashier_client.get("/api/orders").json()["items"]]
    assert ids == [b["id"], a["id"]]  # newest first
    r = cashier_client.get("/api/orders?status=awaiting_payment").json()["items"]
    assert [o["id"] for o in r] == [b["id"]]
    r = cashier_client.get(f"/api/orders?q={b['number']}").json()["items"]
    assert [o["id"] for o in r] == [b["id"]]
    r = cashier_client.get("/api/orders?q=cmd-p1-2026").json()["items"]
    assert len(r) == 2
    r = cashier_client.get(f"/api/orders?customer_id={plant.id}").json()["items"]
    assert r == []
    r = cashier_client.get(f"/api/orders?plant_id={plant.id}&limit=1").json()["items"]
    assert [o["id"] for o in r] == [b["id"]]
    assert cashier_client.get(f"/api/orders/{a['id']}").json()["customer_name"] == "Ali Benali"


def test_cashier_cannot_create(cashier_client, db, customer):
    plant, b25, _ = priced_plant(db)
    r = cashier_client.post("/api/orders", json=order_body(plant, b25, customer))
    assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})


def test_cashier_cannot_cancel_and_guard_sees_nothing(cashier_client, guard_client, agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    o = agent_client.post("/api/orders", json=order_body(plant, b25, customer)).json()
    r = cashier_client.post(f"/api/orders/{o['id']}/cancel", json={"reason": "Erreur"})
    assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"})
    assert guard_client.get("/api/orders").json() == {"detail": "forbidden_role"}
    assert guard_client.post("/api/orders/quote", json=order_body(plant, b25, customer)).status_code == 403


def test_manager_creates_order(manager_client, db, customer):
    plant, b25, _ = priced_plant(db)
    r = manager_client.post("/api/orders", json=order_body(plant, b25, customer))
    assert (r.status_code, r.json()["created_by_name"]) == (201, "Manager")


def test_list_kind_filter_and_oldest_first(agent_client, cashier_client, db, customer):
    plant, b25, _ = priced_plant(db)
    a = agent_client.post("/api/orders", json=order_body(plant, b25, customer)).json()
    i = agent_client.post(
        "/api/orders", json=order_body(plant, b25, None, kind="internal", internal_recipient="Sarl Ouali")
    ).json()
    b = agent_client.post("/api/orders", json=order_body(plant, b25, customer)).json()
    sales = cashier_client.get("/api/orders?kind=sale&order=asc").json()["items"]
    assert [o["id"] for o in sales] == [a["id"], b["id"]]
    assert [o["id"] for o in cashier_client.get("/api/orders?kind=internal").json()["items"]] == [i["id"]]
    assert [o["id"] for o in cashier_client.get("/api/orders?order=asc&limit=2").json()["items"]] == [a["id"], i["id"]]
    assert [o["id"] for o in cashier_client.get("/api/orders").json()["items"]] == [b["id"], i["id"], a["id"]]
    assert cashier_client.get("/api/orders?order=sideways").status_code == 422


def test_same_day_price_list_correction_is_used_by_quotes(admin_client, agent_client, db, customer, freezer):
    freezer.move_to("2026-11-18T09:00:00Z")
    plant, b25, adm = priced_plant(db)
    body = order_body(plant, b25, customer)
    before = agent_client.post("/api/orders/quote", json=body).json()["unit_price_ht"]
    fix = {
        "valid_from": "2026-11-18",
        "transport_km": "50.00",
        "pump_m3": "1500.00",
        "pump_km": "100.00",
        "products": [{"product_id": str(b25.id), "amount": "9999.00"}],
        "admixtures": [],
    }
    assert admin_client.post(f"/api/plants/{plant.id}/price-lists", json=fix).status_code == 201
    assert agent_client.post("/api/orders/quote", json=body).json()["unit_price_ht"] != before
    o = agent_client.post("/api/orders", json=body).json()
    assert o["prices"]["product_m3"] == "9999.00"


def all_pages(client, url: str) -> list[list[str]]:
    """Follow `next_cursor` from `url` to the end; the Order ids of each page."""
    pages, cursor = [], None
    while True:
        sep = "&" if "?" in url else "?"
        body = client.get(url + (f"{sep}cursor={cursor}" if cursor else "")).json()
        pages.append([o["id"] for o in body["items"]])
        cursor = body["next_cursor"]
        if cursor is None:
            return pages


def test_list_pages_through_every_order_once(agent_client, cashier_client, db, customer):
    plant, b25, _ = priced_plant(db)
    # One test transaction: every Order gets the same created_at, so the Order number breaks the tie.
    made = [agent_client.post("/api/orders", json=order_body(plant, b25, customer)).json()["id"] for _ in range(5)]
    assert all_pages(cashier_client, "/api/orders?limit=2") == [made[4:2:-1], made[2:0:-1], made[:1]]
    assert all_pages(cashier_client, "/api/orders?limit=2&order=asc") == [made[0:2], made[2:4], made[4:]]
    assert all_pages(cashier_client, "/api/orders?limit=5") == [made[::-1]]


def test_list_pages_keep_filters_and_plant_scope(agent_client, cashier_client, admin_client, db, customer):
    p1, b25, _ = priced_plant(db)
    p2, _, _ = priced_plant(db, "P2")
    mine = []
    for i in range(4):
        mine.append(agent_client.post("/api/orders", json=order_body(p1, b25, customer)).json()["id"])
        admin_client.post("/api/orders", json=order_body(p2, b25, customer))  # not the cashier's Plant
        if i % 2:
            agent_client.post(f"/api/orders/{mine[-1]}/cancel", json={"reason": "Erreur"})
    assert all_pages(cashier_client, "/api/orders?limit=1") == [[o] for o in mine[::-1]]
    assert all_pages(cashier_client, "/api/orders?limit=1&status=awaiting_payment") == [[mine[2]], [mine[0]]]


def test_list_pages_keep_kind_customer_and_search_filters(agent_client, cashier_client, db, customer):
    plant, b25, _ = priced_plant(db)
    sales = []
    for _ in range(3):
        sales.append(agent_client.post("/api/orders", json=order_body(plant, b25, customer)).json())
        agent_client.post(
            "/api/orders", json=order_body(plant, b25, None, kind="internal", internal_recipient="Sarl Ouali")
        )
    ids = [o["id"] for o in sales]
    for query in ("kind=sale", f"customer_id={customer.id}", f"plant_id={plant.id}&kind=sale"):
        assert all_pages(cashier_client, f"/api/orders?limit=2&order=asc&{query}") == [ids[:2], ids[2:]]
    prefix = sales[0]["number"][:-1]  # shared by the first few numbers of the year
    found = sum(all_pages(cashier_client, f"/api/orders?limit=1&q={prefix}"), [])
    assert set(ids) <= set(found) and len(found) == len(set(found))


@pytest.mark.parametrize(
    "cursor", ["nonsense", "WzFd", "WyJ4IiwiQ01EIl0", "W10", "WyIyMDI2LTExLTAxVDEwOjAwOjAwIiwiQ01EIl0"]
)
def test_list_rejects_a_bad_cursor(cashier_client, cursor):
    r = cashier_client.get(f"/api/orders?cursor={cursor}")
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_cursor"})
