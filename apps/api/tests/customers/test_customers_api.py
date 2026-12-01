import pytest
from conftest import client_as

from oualimp.modules.identity import Role


def test_create_business_and_find_it(agent_client):
    r = agent_client.post(
        "/api/customers",
        json={"kind": "business", "company_name": " Sarl Batir ", "phone": "0550 12.34-56", "nif": "000116001234567"},
    )
    assert r.status_code == 201
    c = r.json()
    assert (c["display_name"], c["phone"]) == ("Sarl Batir", "0550123456")
    assert "credit_limit" not in c
    assert [x["id"] for x in agent_client.get("/api/customers?q=batir").json()["items"]] == [c["id"]]
    assert agent_client.get("/api/customers?q=1234567").json()["items"][0]["id"] == c["id"]


def test_kind_rules(agent_client):
    assert agent_client.post("/api/customers", json={"kind": "individual", "company_name": "X"}).json() == {
        "detail": "name_required"
    }
    assert agent_client.post("/api/customers", json={"kind": "business", "name": "Ali"}).json() == {
        "detail": "company_name_required"
    }


def test_duplicate_nif(agent_client):
    body = {"kind": "business", "company_name": "A", "nif": "000116001234567"}
    agent_client.post("/api/customers", json=body)
    r = agent_client.post("/api/customers", json=body | {"company_name": "B"})
    assert (r.status_code, r.json()) == (409, {"detail": "nif_taken"})


@pytest.mark.parametrize("field,value,code", [("phone", "12ab", "phone_invalid"), ("nif", "123", "nif_invalid")])
def test_bad_identifiers(agent_client, field, value, code):
    assert agent_client.post("/api/customers", json={"kind": "individual", "name": "Ali", field: value}).json() == {
        "detail": code
    }


def test_only_manager_deactivates(agent_client, manager_client, customer):
    assert agent_client.patch(f"/api/customers/{customer.id}", json={"active": False}).status_code == 403
    assert manager_client.patch(f"/api/customers/{customer.id}", json={"active": False}).json()["active"] is False
    assert manager_client.get("/api/customers?q=" + customer.name).json()["items"] == []
    assert len(manager_client.get("/api/customers?include_inactive=true").json()["items"]) == 1


def test_gate_guard_has_no_access(guard_client):
    assert guard_client.get("/api/customers").json() == {"detail": "forbidden_role"}


def test_empty_query_lists_active_by_display_name(agent_client):
    for body in (
        {"kind": "business", "company_name": "Zeta"},
        {"kind": "individual", "name": "alpha"},
        {"kind": "business", "company_name": "Mid"},
    ):
        agent_client.post("/api/customers", json=body)
    assert [c["display_name"] for c in agent_client.get("/api/customers").json()["items"]] == ["alpha", "Mid", "Zeta"]
    assert len(agent_client.get("/api/customers?limit=2").json()["items"]) == 2


def test_get_and_not_found(cashier_client, customer):
    assert cashier_client.get(f"/api/customers/{customer.id}").json()["display_name"] == "Ali Benali"
    r = cashier_client.get("/api/customers/00000000-0000-0000-0000-000000000000")
    assert (r.status_code, r.json()) == (404, {"detail": "customer_not_found"})


def test_patch_edits_and_clears_fields(agent_client, customer):
    url = f"/api/customers/{customer.id}"
    c = agent_client.patch(url, json={"phone": "+213 550 123 456", "rc": "16/00-1234"}).json()
    assert (c["phone"], c["rc"]) == ("+213550123456", "16/00-1234")
    c = agent_client.patch(url, json={"phone": ""}).json()
    assert (c["phone"], c["rc"], c["name"]) == (None, "16/00-1234", "Ali Benali")


def test_patch_kind_change_revalidates(agent_client, customer):
    r = agent_client.patch(f"/api/customers/{customer.id}", json={"kind": "business"})
    assert (r.status_code, r.json()) == (422, {"detail": "company_name_required"})
    r = agent_client.patch(f"/api/customers/{customer.id}", json={"kind": "business", "company_name": "Sarl X"})
    assert r.json()["display_name"] == "Sarl X"


def test_patch_nif_taken_by_other_but_not_by_self(agent_client, customer):
    other = agent_client.post(
        "/api/customers", json={"kind": "business", "company_name": "A", "nif": "000116001234567"}
    ).json()
    r = agent_client.patch(f"/api/customers/{customer.id}", json={"nif": "000116001234567"})
    assert (r.status_code, r.json()) == (409, {"detail": "nif_taken"})
    assert agent_client.patch(f"/api/customers/{other['id']}", json={"nif": "0001 1600 1234 567"}).status_code == 200


def test_create_and_update_are_audited(admin_client, agent_client, customer):
    agent_client.post("/api/customers", json={"kind": "individual", "name": "Sami"})
    agent_client.patch(f"/api/customers/{customer.id}", json={"phone": "0550123456"})
    agent_client.patch(f"/api/customers/{customer.id}", json={"phone": "0550123456"})  # no change: no event
    events = admin_client.get("/api/admin/audit").json()["items"]
    created = [e for e in events if e["action"] == "customer.created"]
    updated = [e for e in events if e["action"] == "customer.updated"]
    assert [e["data"] for e in created] == [{"display_name": "Sami", "kind": "individual"}]
    assert len(updated) == 1
    assert updated[0]["data"]["changes"] == {"phone": {"from": None, "to": "0550123456"}}


def test_cashier_can_create(db):
    c = client_as(db, Role.CASHIER, "cash2")
    assert c.post("/api/customers", json={"kind": "individual", "name": "Ali"}).status_code == 201


def all_pages(client, url: str) -> list[list[str]]:
    """Follow `next_cursor` from `url` to the end; the display names of each page."""
    pages, cursor = [], None
    while True:
        sep = "&" if "?" in url else "?"
        body = client.get(url + (f"{sep}cursor={cursor}" if cursor else "")).json()
        pages.append([c["display_name"] for c in body["items"]])
        cursor = body["next_cursor"]
        if cursor is None:
            return pages


def test_list_pages_through_every_customer_once(agent_client, manager_client):
    ids = {}
    for body in (
        {"kind": "business", "company_name": "Zeta"},
        {"kind": "individual", "name": "same"},
        {"kind": "business", "company_name": "Mid"},
        {"kind": "individual", "name": "Same"},  # ties with "same" once lowered: the id breaks it
        {"kind": "individual", "name": "alpha"},
    ):
        ids[body.get("name") or body["company_name"]] = agent_client.post("/api/customers", json=body).json()["id"]
    tied = sorted(["same", "Same"], key=lambda n: ids[n])
    assert all_pages(agent_client, "/api/customers?limit=2") == [["alpha", "Mid"], tied, ["Zeta"]]
    assert all_pages(agent_client, "/api/customers?limit=5") == [["alpha", "Mid", *tied, "Zeta"]]
    # Filters hold on every page.
    manager_client.patch(f"/api/customers/{ids['Mid']}", json={"active": False})
    assert all_pages(agent_client, "/api/customers?limit=1&q=m") == [[tied[0]], [tied[1]]]
    assert all_pages(agent_client, "/api/customers?limit=2&q=m&include_inactive=true") == [["Mid", tied[0]], [tied[1]]]


def test_list_limit_bounds_and_bad_cursor(agent_client):
    assert agent_client.get("/api/customers?limit=200").status_code == 200
    assert agent_client.get("/api/customers?limit=201").status_code == 422
    r = agent_client.get("/api/customers?cursor=not-a-cursor")
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_cursor"})
