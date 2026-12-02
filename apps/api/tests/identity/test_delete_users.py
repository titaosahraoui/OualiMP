"""Hard delete of a user account: Admin only, only for an account that never did anything on record."""

from concrete.helpers import make_order
from conftest import DEFAULT_PASSWORD, client_as, login, make_test_client
from fleet.helpers import audited, plant_of, truck
from sqlalchemy import select

from oualimp.modules.identity import Role, User, UserSession


def user_id(db, username):
    return str(db.scalar(select(User.id).where(User.username == username)))


def deletable(admin_client) -> dict[str, bool]:
    return {u["username"]: u["deletable"] for u in admin_client.get("/api/admin/users").json()}


def test_admin_deletes_an_account_that_never_acted(db, admin_client):
    created = admin_client.post(
        "/api/admin/users",
        json={
            "username": "ahmed",
            "full_name": "Ahmed Benali",
            "password": DEFAULT_PASSWORD,
            "role": "cashier",
            "plant_ids": [str(plant_of(db).id)],
        },
    ).json()
    assert created["deletable"] is True
    with make_test_client(db) as browser:  # logging in leaves a session, not a record
        assert login(browser, "ahmed").status_code == 200

    r = admin_client.delete(f"/api/admin/users/{created['id']}")

    assert r.status_code == 204, r.text
    assert "ahmed" not in deletable(admin_client)
    assert db.scalars(select(UserSession).where(UserSession.user_id == created["id"])).all() == []
    [event] = audited(db, "user.deleted")
    assert str(event.entity_id) == created["id"]
    assert event.data == {
        "username": "ahmed",
        "full_name": "Ahmed Benali",
        "role": "cashier",
        "plants": ["P1"],
        "active": True,
    }


def test_an_account_that_created_an_order_cannot_be_deleted(db, admin_client, agent_client, customer):
    make_order(agent_client, db, customer)

    assert deletable(admin_client)["commercial_agent"] is False
    r = admin_client.delete(f"/api/admin/users/{user_id(db, 'commercial_agent')}")
    assert (r.status_code, r.json()) == (409, {"detail": "in_use"})


def test_an_account_that_appears_in_the_journal_cannot_be_deleted(db, admin_client, manager_client):
    v = manager_client.post("/api/fleet/vehicles", json=truck(db)).json()
    manager_client.patch(f"/api/fleet/vehicles/{v['id']}", json={"active": False})  # journaled, nothing else

    assert deletable(admin_client)["manager"] is False
    r = admin_client.delete(f"/api/admin/users/{user_id(db, 'manager')}")
    assert (r.status_code, r.json()) == (409, {"detail": "in_use"})


def test_an_admin_cannot_delete_their_own_account(db):
    admin = client_as(db, Role.ADMIN, "solo")
    r = admin.delete(f"/api/admin/users/{user_id(db, 'solo')}")
    assert (r.status_code, r.json()) == (409, {"detail": "cannot_delete_self"})


def test_only_an_admin_deletes_accounts(db, manager_client, agent_client):
    r = manager_client.delete(f"/api/admin/users/{user_id(db, 'commercial_agent')}")
    assert r.status_code == 403


def test_deleting_an_unknown_account_is_404(admin_client):
    r = admin_client.delete("/api/admin/users/00000000-0000-0000-0000-000000000000")
    assert (r.status_code, r.json()) == (404, {"detail": "user_not_found"})


def test_your_own_account_is_never_offered_for_deletion(db):
    admin = client_as(db, Role.ADMIN, "solo")  # has not acted yet: only being yourself forbids it
    assert deletable(admin)["solo"] is False
