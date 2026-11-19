from datetime import timedelta

from conftest import login, make_test_client, make_user

from oualimp.config import Settings
from oualimp.modules.identity import Plant, Role


def test_login_sets_cookie_and_me_returns_user_with_plants(client, db):
    plant = Plant(code="P1", name="Centrale 1")
    make_user(db, username="ali", role=Role.CASHIER, plants=[plant])
    r = login(client, "  ALI ")
    assert r.status_code == 200
    assert r.json()["username"] == "ali"
    me = client.get("/api/auth/me").json()
    assert me["role"] == "cashier"
    assert me["full_name"] == "Ali"
    assert [(p["code"], p["name"]) for p in me["plants"]] == [("P1", "Centrale 1")]


def test_session_cookie_flags(client, db):
    make_user(db)
    cookie = login(client, "admin").headers["set-cookie"]
    assert cookie.startswith("oualimp_session=")
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie.replace("Strict", "strict")
    assert "Secure" not in cookie


def test_session_cookie_is_secure_in_production(db):
    make_user(db)
    with make_test_client(db, Settings(cookie_secure=True)) as c:
        assert "Secure" in login(c, "admin").headers["set-cookie"]


def test_me_ceiling(agent_client, admin_client, db):
    from concrete.helpers import set_discount_ceiling
    set_discount_ceiling(db, Role.COMMERCIAL_AGENT, "5.00")
    ceil = agent_client.get("/api/auth/me/ceiling").json()
    assert ceil["discount_max_pct"] == "5.00"
    admin_ceil = admin_client.get("/api/auth/me/ceiling").json()
    assert admin_ceil == {"credit_limit_max": None, "discount_max_pct": None}


def test_wrong_password_and_unknown_user_look_the_same(client, db):
    make_user(db)
    a = login(client, "admin", "nope-nope")
    b = login(client, "ghost", "nope-nope")
    assert (a.status_code, a.json()) == (b.status_code, b.json()) == (401, {"detail": "invalid_credentials"})


def test_disabled_user_cannot_log_in(client, db):
    make_user(db, active=False)
    r = login(client, "admin")
    assert (r.status_code, r.json()) == (401, {"detail": "invalid_credentials"})


def test_fifth_failure_locks_account_even_with_correct_password(client, db):
    make_user(db)
    for _ in range(5):
        login(client, "admin", "bad-password")
    r = login(client, "admin")
    assert (r.status_code, r.json()) == (423, {"detail": "account_locked"})


def test_four_failures_then_success_resets_counter(client, db):
    make_user(db)
    for _ in range(4):
        login(client, "admin", "bad-password")
    assert login(client, "admin").status_code == 200
    for _ in range(4):
        login(client, "admin", "bad-password")
    assert login(client, "admin").status_code == 200


def test_lock_expires_after_15_minutes(client, db, freezer):
    make_user(db)
    for _ in range(5):
        login(client, "admin", "bad-password")
    freezer.tick(timedelta(minutes=14, seconds=59))
    assert login(client, "admin").status_code == 423
    freezer.tick(timedelta(seconds=2))
    assert login(client, "admin").status_code == 200


def test_idle_session_expires_after_30_minutes(client, db, freezer):
    make_user(db)
    login(client, "admin")
    freezer.tick(timedelta(minutes=30))
    r = client.get("/api/auth/me")
    assert (r.status_code, r.json()) == (401, {"detail": "session_expired"})


def test_activity_keeps_session_alive(client, db, freezer):
    make_user(db)
    login(client, "admin")
    freezer.tick(timedelta(minutes=29))
    assert client.get("/api/auth/me").status_code == 200
    freezer.tick(timedelta(minutes=29))
    assert client.get("/api/auth/me").status_code == 200


def test_session_expires_after_12_hours_even_when_active(client, db, freezer):
    make_user(db)
    login(client, "admin")
    token = client.cookies.get("oualimp_session")
    for _ in range(24):  # 24 x 29 min = 11h36
        freezer.tick(timedelta(minutes=29))
        assert client.get("/api/auth/me").status_code == 200
    freezer.tick(timedelta(minutes=25))  # 12h01 since login
    # Browsers drop the cookie at max-age; the server must also refuse a client that keeps it.
    client.cookies.set("oualimp_session", token)
    assert client.get("/api/auth/me").json() == {"detail": "session_expired"}


def test_logout_revokes_session(client, db):
    make_user(db)
    login(client, "admin")
    token = client.cookies.get("oualimp_session")
    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.set("oualimp_session", token)  # replaying the old cookie must not work
    assert client.get("/api/auth/me").json() == {"detail": "session_expired"}


def test_me_without_cookie(client):
    r = client.get("/api/auth/me")
    assert (r.status_code, r.json()) == (401, {"detail": "not_authenticated"})


def test_me_with_unknown_cookie(client):
    client.cookies.set("oualimp_session", "forged")
    assert client.get("/api/auth/me").json() == {"detail": "not_authenticated"}


def test_user_disabled_after_login_loses_session(client, db):
    user = make_user(db)
    login(client, "admin")
    user.active = False
    db.flush()
    assert client.get("/api/auth/me").json() == {"detail": "session_expired"}


def test_control_characters_in_username_are_rejected_not_500(client):
    r = client.post("/api/auth/login", json={"username": "ad\u0000min", "password": "password123"})
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})


def test_malformed_login_body_returns_error_code(client):
    r = client.post("/api/auth/login", json={"username": "admin"})
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})
