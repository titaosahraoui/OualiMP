"""Every Plant and user change is recorded with who, when and what changed — never passwords."""

import json
from contextlib import nullcontext

import pytest
from conftest import DEFAULT_PASSWORD, login, make_test_client, make_user
from sqlalchemy import func, select

from oualimp.cli import main as cli
from oualimp.modules.audit import AuditEvent
from oualimp.modules.identity import Role


@pytest.fixture
def admin(db):
    return make_user(db, username="admin", role=Role.ADMIN)


@pytest.fixture
def admin_client(db, admin):
    with make_test_client(db) as c:
        login(c, "admin")
        yield c


@pytest.fixture(autouse=True)
def audit_baseline(db):
    """The audit trail is append-only: events another test committed for real (the concurrency tests
    clean up their rows, but cannot remove their audit events) stay. Count only this test's."""
    db.info["audit_baseline"] = db.scalar(select(func.coalesce(func.max(AuditEvent.seq), 0)))


def events(db) -> list[AuditEvent]:
    stmt = select(AuditEvent).where(AuditEvent.seq > db.info["audit_baseline"]).order_by(AuditEvent.seq)
    return list(db.scalars(stmt))


def plant(c, code="P1", name="Centrale 1"):
    return c.post("/api/admin/plants", json={"code": code, "name": name}).json()


def user(c, plant_id, **over):
    body = {
        "username": "ali",
        "full_name": "Ali",
        "password": DEFAULT_PASSWORD,
        "role": "cashier",
        "plant_ids": [plant_id],
    }
    return c.post("/api/admin/users", json=body | over).json()


def test_plant_created_and_updated_are_recorded_with_actor(admin_client, db, admin):
    p = plant(admin_client)
    admin_client.patch(f"/api/admin/plants/{p['id']}", json={"name": "Centrale Nord", "active": False})
    created, updated = events(db)
    assert (created.action, created.entity_type, str(created.entity_id)) == ("plant.created", "plant", p["id"])
    assert (created.actor_id, created.actor_name) == (admin.id, "admin")
    assert created.data == {"code": "P1", "name": "Centrale 1"}
    assert updated.action == "plant.updated"
    assert updated.data == {
        "code": "P1",
        "changes": {"name": {"from": "Centrale 1", "to": "Centrale Nord"}, "active": {"from": True, "to": False}},
    }


def test_update_that_changes_nothing_records_nothing(admin_client, db):
    p = plant(admin_client)
    admin_client.patch(f"/api/admin/plants/{p['id']}", json={"name": "Centrale 1"})
    assert [e.action for e in events(db)] == ["plant.created"]


def test_user_created_updated_and_password_reset_are_recorded(admin_client, db):
    p1 = plant(admin_client, "P1")
    p2 = plant(admin_client, "P2", "Centrale 2")
    u = user(admin_client, p1["id"])
    admin_client.patch(
        f"/api/admin/users/{u['id']}",
        json={"full_name": "Ali B.", "role": "manager", "plant_ids": [p1["id"], p2["id"]], "active": False},
    )
    admin_client.post(f"/api/admin/users/{u['id']}/reset-password", json={"password": "nouveau-mdp-1"})
    created, updated, reset = [e for e in events(db) if e.entity_type == "user"]
    assert (created.action, created.data) == (
        "user.created",
        {"username": "ali", "full_name": "Ali", "role": "cashier", "plants": ["P1"]},
    )
    assert updated.action == "user.updated"
    assert updated.data == {
        "username": "ali",
        "changes": {
            "full_name": {"from": "Ali", "to": "Ali B."},
            "role": {"from": "cashier", "to": "manager"},
            "plants": {"from": ["P1"], "to": ["P1", "P2"]},
            "active": {"from": True, "to": False},
        },
    }
    assert (reset.action, reset.data) == ("user.password_reset", {"username": "ali"})


def test_passwords_never_reach_the_log(admin_client, db):
    p = plant(admin_client)
    u = user(admin_client, p["id"], password="secret-initial-1")
    admin_client.post(f"/api/admin/users/{u['id']}/reset-password", json={"password": "secret-reset-22"})
    dumped = json.dumps([e.data for e in events(db)])
    for leak in ("secret-initial-1", "secret-reset-22", "$argon2", "password"):
        assert leak not in dumped


def test_refused_change_records_nothing(admin_client, db):
    p = plant(admin_client)
    user(admin_client, p["id"])
    before = len(events(db))
    r = admin_client.post(
        "/api/admin/users",
        json={
            "username": "ALI",
            "full_name": "X",
            "password": DEFAULT_PASSWORD,
            "role": "cashier",
            "plant_ids": [p["id"]],
        },
    )
    assert r.status_code == 409
    assert len(events(db)) == before


def test_cli_create_admin_is_recorded_as_system(db):
    assert (
        cli(
            ["create-admin", "--username", "boss", "--full-name", "Boss", "--password", DEFAULT_PASSWORD],
            session_factory=lambda: nullcontext(db),
        )
        == 0
    )
    (e,) = events(db)
    assert (e.action, e.actor_id, e.actor_name) == ("user.created", None, None)
    assert e.data == {"username": "boss", "full_name": "Boss", "role": "admin", "plants": []}
