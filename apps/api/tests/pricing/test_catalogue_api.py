from sqlalchemy import select

from oualimp.modules.audit import AuditEvent


def newest_action(db) -> str:
    return db.scalars(select(AuditEvent).order_by(AuditEvent.seq.desc())).first().action


def test_admin_creates_product_agent_lists_it(admin_client, agent_client):
    r = admin_client.post("/api/products", json={"code": " b25 ", "name": "Béton B25"})
    assert (r.status_code, r.json()["code"]) == (201, "B25")
    assert [p["code"] for p in agent_client.get("/api/products").json()] == ["B25"]


def test_agent_cannot_edit_catalogue(agent_client):
    r = agent_client.post("/api/products", json={"code": "B30", "name": "x"})
    assert r.json() == {"detail": "forbidden_role"}
    r = agent_client.post("/api/admixtures", json={"name": "x"})
    assert r.json() == {"detail": "forbidden_role"}


def test_guard_cannot_list_catalogue(guard_client):
    assert guard_client.get("/api/products").status_code == 403


def test_duplicate_code_and_inactive_hidden(admin_client):
    first = admin_client.post("/api/products", json={"code": "B25", "name": "Béton B25"}).json()
    r = admin_client.post("/api/products", json={"code": "b25", "name": "Autre"})
    assert (r.status_code, r.json()) == (409, {"detail": "product_code_taken"})
    r = admin_client.patch(f"/api/products/{first['id']}", json={"active": False})
    assert (r.status_code, r.json()["active"]) == (200, False)
    assert admin_client.get("/api/products").json() == []
    assert [p["code"] for p in admin_client.get("/api/products?include_inactive=true").json()] == ["B25"]


def test_invalid_code_refused(admin_client):
    r = admin_client.post("/api/products", json={"code": "B 25", "name": "x"})
    assert (r.status_code, r.json()) == (422, {"detail": "product_code_invalid"})


def test_product_audited(admin_client, db):
    p = admin_client.post("/api/products", json={"code": "B25", "name": "Béton B25"}).json()
    assert newest_action(db) == "product.created"
    admin_client.patch(f"/api/products/{p['id']}", json={"name": "Béton B25 bis"})
    assert newest_action(db) == "product.updated"


def test_unknown_product_404(admin_client):
    r = admin_client.patch("/api/products/00000000-0000-4000-8000-000000000000", json={"active": False})
    assert (r.status_code, r.json()) == (404, {"detail": "product_not_found"})


def test_admixture_create_audited(admin_client, agent_client, db):
    r = admin_client.post("/api/admixtures", json={"name": "Hydrofuge", "dosage": "1 %"})
    assert (r.status_code, r.json()["dosage"]) == (201, "1 %")
    assert newest_action(db) == "admixture.created"
    dup = admin_client.post("/api/admixtures", json={"name": "Hydrofuge"})
    assert (dup.status_code, dup.json()) == (409, {"detail": "admixture_name_taken"})
    admin_client.patch(f"/api/admixtures/{r.json()['id']}", json={"active": False})
    assert newest_action(db) == "admixture.updated"
    assert agent_client.get("/api/admixtures").json() == []
    assert len(agent_client.get("/api/admixtures?include_inactive=true").json()) == 1


def test_ceiling_refuses_ambiguous_amount(admin_client):
    r = admin_client.put(
        "/api/admin/role-ceilings/commercial_agent",
        json={"credit_limit_max": "150.000", "discount_max_pct": "5.00"},
    )
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})
    r = admin_client.put(
        "/api/admin/role-ceilings/commercial_agent",
        json={"credit_limit_max": "150.00", "discount_max_pct": "5.001"},
    )
    assert r.status_code == 422
