import pytest
from conftest import login, make_test_client, make_user

from oualimp.modules.identity import Plant, Role


@pytest.fixture
def admin_client(db):
    make_user(db, username="admin", role=Role.ADMIN)
    with make_test_client(db) as c:
        login(c, "admin")
        yield c


def create(c, code="P1", name="Centrale 1"):
    return c.post("/api/admin/plants", json={"code": code, "name": name})


def test_admin_creates_and_lists_plants_sorted_by_code(admin_client):
    assert create(admin_client, "P2", "Centrale 2").status_code == 201
    r = create(admin_client, "p1", "  Centrale 1 ")
    assert r.status_code == 201
    assert {k: r.json()[k] for k in ("code", "name", "active")} == {"code": "P1", "name": "Centrale 1", "active": True}
    listed = admin_client.get("/api/admin/plants").json()
    assert [(p["code"], p["name"], p["active"]) for p in listed] == [
        ("P1", "Centrale 1", True),
        ("P2", "Centrale 2", True),
    ]


@pytest.mark.parametrize("code", ["P-1", "TOOLONG7", "", "  ", "é1"])
def test_invalid_plant_code_rejected(admin_client, code):
    r = create(admin_client, code)
    assert (r.status_code, r.json()) == (422, {"detail": "plant_code_invalid"})


@pytest.mark.parametrize("code", ["ß1", "ﬁ", "Ｐ1"])
def test_non_ascii_code_rejected_instead_of_silently_changed(admin_client, code):
    r = create(admin_client, code)
    assert (r.status_code, r.json()) == (422, {"detail": "plant_code_invalid"})
    assert admin_client.get("/api/admin/plants").json() == []


@pytest.mark.parametrize("name", ["a\x00b", "a\x07b", "ligne\nsuivante"])
def test_control_characters_in_name_rejected_not_500(admin_client, name):
    r = create(admin_client, "P1", name)
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})
    plant_id = create(admin_client, "P2", "Centrale 2").json()["id"]
    r = admin_client.patch(f"/api/admin/plants/{plant_id}", json={"name": name})
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})


def test_blank_name_rejected(admin_client):
    r = create(admin_client, "P1", "   ")
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})


def test_duplicate_code_rejected_case_insensitively(admin_client):
    create(admin_client, "P1")
    r = create(admin_client, "p1", "Autre")
    assert (r.status_code, r.json()) == (409, {"detail": "plant_code_taken"})


def test_rename_and_deactivate_then_reactivate(admin_client):
    plant_id = create(admin_client).json()["id"]
    r = admin_client.patch(f"/api/admin/plants/{plant_id}", json={"name": "Centrale Nord"})
    assert (r.status_code, r.json()["name"], r.json()["active"]) == (200, "Centrale Nord", True)
    r = admin_client.patch(f"/api/admin/plants/{plant_id}", json={"active": False})
    assert (r.json()["name"], r.json()["active"]) == ("Centrale Nord", False)
    r = admin_client.patch(f"/api/admin/plants/{plant_id}", json={"active": True})
    assert r.json()["active"] is True


def test_code_cannot_be_changed(admin_client):
    plant_id = create(admin_client).json()["id"]
    r = admin_client.patch(f"/api/admin/plants/{plant_id}", json={"code": "P9"})
    assert (r.status_code, r.json()) == (422, {"detail": "plant_code_immutable"})
    assert admin_client.get("/api/admin/plants").json()[0]["code"] == "P1"


def test_unknown_plant_returns_404(admin_client):
    r = admin_client.patch("/api/admin/plants/00000000-0000-0000-0000-000000000000", json={"name": "X"})
    assert (r.status_code, r.json()) == (404, {"detail": "plant_not_found"})


@pytest.mark.parametrize("role", [r for r in Role if r is not Role.ADMIN])
def test_non_admins_get_forbidden_role(db, role):
    plant = Plant(code="P1", name="Centrale 1")
    make_user(db, username="staff", role=role, plants=[plant])
    with make_test_client(db) as c:
        login(c, "staff")
        assert c.get("/api/admin/plants").json() == {"detail": "forbidden_role"}
        assert create(c, "P2").status_code == 403
        assert c.patch(f"/api/admin/plants/{plant.id}", json={"name": "X"}).status_code == 403


def test_anonymous_gets_401(client):
    assert client.get("/api/admin/plants").json() == {"detail": "not_authenticated"}
