import uuid

import pytest
from conftest import DEFAULT_PASSWORD, login, make_test_client, make_user

from oualimp.config import Settings
from oualimp.modules.identity import MIN_PASSWORD_LENGTH, Plant, Role, User


@pytest.fixture
def plant(db):
    p = Plant(code="P1", name="Centrale 1")
    db.add(p)
    db.flush()
    return p


@pytest.fixture
def admin_user(db):
    return make_user(db, username="admin", role=Role.ADMIN)


@pytest.fixture
def admin_client(db, admin_user):
    with make_test_client(db) as c:
        login(c, "admin")
        yield c


@pytest.fixture
def other_client(db):
    """A second browser, for checking someone else's session."""
    with make_test_client(db) as c:
        yield c


def new_user(c, plant, **over):
    body = {
        "username": "ahmed",
        "full_name": "Ahmed Benali",
        "password": DEFAULT_PASSWORD,
        "role": "cashier",
        "plant_ids": [str(plant.id)],
    } | over
    return c.post("/api/admin/users", json=body)


# --- create / list --------------------------------------------------------------------------


def test_create_user_and_list_without_password_hash(admin_client, plant):
    r = new_user(admin_client, plant, username="  Ahmed ")
    assert r.status_code == 201
    created = r.json()
    assert (created["username"], created["role"], created["active"]) == ("ahmed", "cashier", True)
    assert [p["code"] for p in created["plants"]] == ["P1"]
    listed = admin_client.get("/api/admin/users").json()
    assert [u["username"] for u in listed] == ["admin", "ahmed"]
    assert all("password" not in k for u in listed for k in u)


def test_created_user_can_log_in(admin_client, other_client, plant):
    new_user(admin_client, plant)
    assert login(other_client, "ahmed").status_code == 200


@pytest.mark.parametrize("taken", [" Ahmed", "AHMED", "ahmed "])
def test_username_conflicts_ignore_case_and_spaces(admin_client, plant, taken):
    new_user(admin_client, plant)
    r = new_user(admin_client, plant, username=taken)
    assert (r.status_code, r.json()) == (409, {"detail": "username_taken"})


@pytest.mark.parametrize("bad", ["a", "ah med", "ahméd", "-ahmed", "a\x00b", "x" * 65])
def test_invalid_usernames_rejected(admin_client, plant, bad):
    r = new_user(admin_client, plant, username=bad)
    assert (r.status_code, r.json()) == (422, {"detail": "username_invalid"})


def test_non_admin_needs_a_plant(admin_client, plant):
    r = new_user(admin_client, plant, plant_ids=[])
    assert (r.status_code, r.json()) == (422, {"detail": "plant_required"})


def test_admin_role_holds_no_plants(admin_client, plant):
    r = new_user(admin_client, plant, username="chef", role="admin")
    assert (r.status_code, r.json()["plants"]) == (201, [])


def test_unknown_or_inactive_plant_rejected(admin_client, db, plant):
    r = new_user(admin_client, plant, plant_ids=["00000000-0000-0000-0000-000000000000"])
    assert (r.status_code, r.json()) == (422, {"detail": "plant_invalid"})
    closed = Plant(code="P9", name="Fermée", active=False)
    db.add(closed)
    db.flush()
    r = new_user(admin_client, plant, plant_ids=[str(closed.id)])
    assert (r.status_code, r.json()) == (422, {"detail": "plant_invalid"})


@pytest.mark.parametrize(
    ("password", "code"),
    [
        ("short", "password_too_short"),
        ("Kz8#vq2Lm", "password_too_short"),  # 9 characters
        ("x" * 257, "password_too_long"),
        ("password123", "password_common"),
        ("Password123", "password_common"),  # the list is compared ignoring case
        ("qwertyuiop", "password_common"),
        ("1234567890", "password_common"),
    ],
)
def test_password_rules(admin_client, plant, password, code):
    r = new_user(admin_client, plant, password=password)
    assert (r.status_code, r.json()) == (422, {"detail": code})


def test_a_strong_ten_character_password_is_accepted(admin_client, plant):
    assert new_user(admin_client, plant, password="Kz8#vq2Lm!").status_code == 201


def test_reset_password_applies_the_same_rules(admin_client, plant):
    uid = new_user(admin_client, plant).json()["id"]
    r = admin_client.post(f"/api/admin/users/{uid}/reset-password", json={"password": "azertyuiop"})
    assert (r.status_code, r.json()) == (422, {"detail": "password_common"})


def test_password_is_stored_exactly_as_typed_including_spaces(admin_client, other_client, plant):
    uid = new_user(admin_client, plant, password=" pass word ").json()["id"]
    assert login(other_client, "ahmed", " pass word ").status_code == 200
    admin_client.post(f"/api/admin/users/{uid}/reset-password", json={"password": "  nouveau1  "})
    assert login(other_client, "ahmed", "  nouveau1  ").status_code == 200


def test_oversized_plant_list_is_rejected_not_500(db, admin_user, plant):
    """Beyond PostgreSQL's 65,535 bind parameters. The 1 MiB body cap (tests/test_body_limit.py) answers
    first with its default; validation must still hold wherever the cap is set higher."""
    many = [str(uuid.uuid4()) for _ in range(70_000)]
    with make_test_client(db, Settings(max_body_bytes=10 * 1_048_576)) as c:
        login(c, "admin")
        r = new_user(c, plant, plant_ids=many)
        assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})
        uid = new_user(c, plant).json()["id"]
        r = c.patch(f"/api/admin/users/{uid}", json={"plant_ids": many})
        assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})


def test_full_name_rejects_control_characters(admin_client, plant):
    r = new_user(admin_client, plant, full_name="Ahmed\x00")
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})


# --- edit -----------------------------------------------------------------------------------


def test_edit_full_name_role_plants_active(admin_client, db, plant):
    uid = new_user(admin_client, plant).json()["id"]
    p2 = Plant(code="P2", name="Centrale 2")
    db.add(p2)
    db.flush()
    r = admin_client.patch(
        f"/api/admin/users/{uid}",
        json={"full_name": "Ahmed B.", "role": "manager", "plant_ids": [str(plant.id), str(p2.id)], "active": False},
    )
    assert r.status_code == 200
    u = r.json()
    assert (u["full_name"], u["role"], u["active"]) == ("Ahmed B.", "manager", False)
    assert [p["code"] for p in u["plants"]] == ["P1", "P2"]


def test_existing_assignment_to_deactivated_plant_is_kept(admin_client, db, plant):
    uid = new_user(admin_client, plant).json()["id"]
    plant.active = False
    db.flush()
    r = admin_client.patch(f"/api/admin/users/{uid}", json={"full_name": "Ahmed B."})
    assert r.status_code == 200
    r = admin_client.patch(f"/api/admin/users/{uid}", json={"plant_ids": [str(plant.id)]})
    assert r.status_code == 200


def test_unknown_user_returns_404(admin_client):
    r = admin_client.patch("/api/admin/users/00000000-0000-0000-0000-000000000000", json={"full_name": "X"})
    assert (r.status_code, r.json()) == (404, {"detail": "user_not_found"})


def test_demoting_to_staff_requires_a_plant(admin_client, plant):
    uid = new_user(admin_client, plant, username="chef", role="admin").json()["id"]
    r = admin_client.patch(f"/api/admin/users/{uid}", json={"role": "manager"})
    assert (r.status_code, r.json()) == (422, {"detail": "plant_required"})


# --- last admin -----------------------------------------------------------------------------


@pytest.mark.parametrize("patch", [{"active": False}, {"role": "manager", "plant_ids": None}])
def test_cannot_disable_or_demote_the_last_active_admin(admin_client, admin_user, plant, patch):
    if "plant_ids" in patch:
        patch = patch | {"plant_ids": [str(plant.id)]}
    r = admin_client.patch(f"/api/admin/users/{admin_user.id}", json=patch)
    assert (r.status_code, r.json()) == (409, {"detail": "last_admin"})


def test_can_demote_an_admin_when_another_active_admin_remains(admin_client, plant):
    uid = new_user(admin_client, plant, username="chef", role="admin").json()["id"]
    r = admin_client.patch(f"/api/admin/users/{uid}", json={"role": "manager", "plant_ids": [str(plant.id)]})
    assert r.status_code == 200


def test_disabled_admins_do_not_count_as_remaining(admin_client, admin_user, plant):
    uid = new_user(admin_client, plant, username="chef", role="admin").json()["id"]
    admin_client.patch(f"/api/admin/users/{uid}", json={"active": False})
    r = admin_client.patch(f"/api/admin/users/{admin_user.id}", json={"active": False})
    assert (r.status_code, r.json()) == (409, {"detail": "last_admin"})


# --- sessions end on sensitive changes ------------------------------------------------------


@pytest.mark.parametrize(
    "change",
    [
        {"active": False},
        {"role": "manager"},
        {"plant_ids": "OTHER"},
    ],
)
def test_sensitive_changes_end_the_users_sessions(admin_client, other_client, db, plant, change):
    uid = new_user(admin_client, plant).json()["id"]
    login(other_client, "ahmed")
    assert other_client.get("/api/auth/me").status_code == 200
    if change.get("plant_ids") == "OTHER":
        p2 = Plant(code="P2", name="Centrale 2")
        db.add(p2)
        db.flush()
        change = {"plant_ids": [str(p2.id)]}
    admin_client.patch(f"/api/admin/users/{uid}", json=change)
    assert other_client.get("/api/auth/me").json() == {"detail": "session_expired"}


def test_renaming_does_not_end_sessions(admin_client, other_client, plant):
    uid = new_user(admin_client, plant).json()["id"]
    login(other_client, "ahmed")
    admin_client.patch(f"/api/admin/users/{uid}", json={"full_name": "Ahmed B.", "role": "cashier"})
    assert other_client.get("/api/auth/me").status_code == 200


def test_reset_password_ends_sessions_unlocks_and_sets_new_password(admin_client, other_client, db, plant):
    uid = new_user(admin_client, plant).json()["id"]
    login(other_client, "ahmed")
    for _ in range(5):
        login(make_test_client(db), "ahmed", "wrong-password")  # lock the account
    r = admin_client.post(f"/api/admin/users/{uid}/reset-password", json={"password": "nouveau-mdp-1"})
    assert r.status_code == 204
    assert other_client.get("/api/auth/me").json() == {"detail": "session_expired"}
    assert login(other_client, "ahmed", DEFAULT_PASSWORD).status_code == 401
    assert login(other_client, "ahmed", "nouveau-mdp-1").status_code == 200


def test_reset_password_length_rule(admin_client, plant):
    uid = new_user(admin_client, plant).json()["id"]
    r = admin_client.post(f"/api/admin/users/{uid}/reset-password", json={"password": "short"})
    assert (r.status_code, r.json()) == (422, {"detail": "password_too_short"})


# --- access ---------------------------------------------------------------------------------


def test_cashier_cannot_use_user_admin(db, plant):
    make_user(db, username="ali", role=Role.CASHIER, plants=[plant])
    with make_test_client(db) as c:
        login(c, "ali")
        assert c.get("/api/admin/users").json() == {"detail": "forbidden_role"}
        assert new_user(c, plant, username="x2").status_code == 403


def test_create_admin_cli_rule_matches_api(db):
    from oualimp.modules.identity import IdentityError, create_admin

    with pytest.raises(IdentityError) as e:
        create_admin(db, username="ah med", full_name="A", password=DEFAULT_PASSWORD)
    assert e.value.code == "username_invalid"
    assert db.query(User).count() == 0


def test_a_password_set_before_the_rule_still_logs_in(db, other_client):
    """The rule applies when a password is set, never at login: existing accounts keep working."""
    make_user(db, username="ancien", password="password")  # 8 characters and common
    assert login(other_client, "ancien", "password").status_code == 200


def test_the_common_list_holds_only_passwords_the_length_rule_lets_through():
    """Shorter entries would be dead weight; if MIN_PASSWORD_LENGTH drops, the list must be rebuilt."""
    from oualimp.modules.identity.passwords import _common_passwords

    common = _common_passwords()
    assert len(common) == 20_000
    assert min(map(len, common)) == MIN_PASSWORD_LENGTH
    assert all(p == p.lower() for p in common)
