"""Rate limiting (issue #89): 429 rate_limited past a per-minute budget, counted per client IP before
login and per session after it."""

import secrets

from conftest import DEFAULT_PASSWORD, make_user
from fastapi import FastAPI
from fastapi.testclient import TestClient

from oualimp.config import Settings
from oualimp.db import get_db
from oualimp.main import create_app

LIMITED = (429, {"detail": "rate_limited"})
BAD_LOGIN = (401, {"detail": "invalid_credentials"})


def app_for(db, **limits) -> FastAPI:
    app = create_app(Settings(**limits))
    app.dependency_overrides[get_db] = lambda: db
    return app


def from_ip(app: FastAPI, ip: str) -> TestClient:
    """A client whose address the app sees as `ip` (in production uvicorn sets it from Caddy's X-Forwarded-For)."""
    return TestClient(app, client=(ip, 50000))


def try_login(c: TestClient, username: str = "nobody", password: str = "wrong"):
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    return r.status_code, r.json()


def test_the_eleventh_login_in_a_minute_from_one_ip_is_refused(db, freezer):
    freezer.move_to("2026-12-01T10:00:00Z")
    app = app_for(db)
    c = from_ip(app, "203.0.113.7")
    for _ in range(10):
        assert try_login(c) == BAD_LOGIN
    assert try_login(c) == LIMITED
    assert try_login(from_ip(app, "198.51.100.1")) == BAD_LOGIN  # another IP has its own budget

    freezer.move_to("2026-12-01T10:01:00Z")
    assert try_login(c) == BAD_LOGIN  # a new minute


def test_a_refused_login_never_reaches_the_account_lock(db, freezer):
    """The throttle answers before the password is checked: hammering past it does not lock the account."""
    freezer.move_to("2026-12-01T10:00:00Z")
    make_user(db, username="ali")
    c = from_ip(app_for(db), "203.0.113.7")
    for _ in range(10):
        try_login(c)
    for _ in range(20):
        assert try_login(c, "ali") == LIMITED
    freezer.move_to("2026-12-01T10:01:00Z")
    assert try_login(c, "ali", DEFAULT_PASSWORD)[0] == 200


SMALL = {"rate_limit_reads_per_minute": 3, "rate_limit_writes_per_minute": 2}


def logged_in(app: FastAPI, db, username: str, ip: str = "203.0.113.7") -> TestClient:
    make_user(db, username=username)
    c = from_ip(app, ip)
    assert try_login(c, username, DEFAULT_PASSWORD)[0] == 200
    return c


def read(c: TestClient) -> int:
    return c.get("/api/auth/me").status_code


def write(c: TestClient) -> int:
    return c.post("/api/customers", json={}).status_code  # refused as invalid, but still a write


def test_reads_past_the_budget_are_refused_until_the_next_minute(db, freezer):
    freezer.move_to("2026-12-01T10:00:00Z")
    c = logged_in(app_for(db, **SMALL), db, "ali")
    assert [read(c) for _ in range(3)] == [200, 200, 200]
    r = c.get("/api/auth/me")
    assert (r.status_code, r.json()) == LIMITED
    assert write(c) == 422  # writes have their own budget

    freezer.move_to("2026-12-01T10:01:00Z")
    assert read(c) == 200


def test_writes_past_the_budget_are_refused(db, freezer):
    freezer.move_to("2026-12-01T10:00:00Z")
    c = logged_in(app_for(db, **SMALL), db, "ali")
    assert [write(c) for _ in range(3)] == [422, 422, 429]
    assert read(c) == 200


def test_each_session_has_its_own_budget_even_from_one_ip(db, freezer):
    """Several users behind one office connection share an IP, not a budget."""
    freezer.move_to("2026-12-01T10:00:00Z")
    app = app_for(db, **SMALL)
    ali = logged_in(app, db, "ali")
    sara = logged_in(app, db, "sara")
    assert [read(ali) for _ in range(4)] == [200, 200, 200, 429]
    assert read(sara) == 200


def test_health_checks_are_never_limited(db, freezer):
    freezer.move_to("2026-12-01T10:00:00Z")
    c = from_ip(app_for(db, **SMALL), "203.0.113.7")
    assert {c.get("/api/health").status_code for _ in range(10)} == {200}
    assert {c.get("/api/health/live").status_code for _ in range(10)} == {200}


def test_writes_are_allowed_again_the_next_minute(db, freezer):
    freezer.move_to("2026-12-01T10:00:00Z")
    c = logged_in(app_for(db, **SMALL), db, "ali")
    assert [write(c) for _ in range(3)] == [422, 422, 429]
    freezer.move_to("2026-12-01T10:01:00Z")
    assert write(c) == 422


def test_logout_is_never_limited(db, freezer):
    freezer.move_to("2026-12-01T10:00:00Z")
    c = logged_in(app_for(db, **SMALL), db, "ali")
    assert [write(c) for _ in range(3)] == [422, 422, 429]
    assert c.post("/api/auth/logout").status_code == 204


def with_cookie(c: TestClient, value: str) -> int:
    c.cookies.set("oualimp_session", value)
    return c.get("/api/auth/me").status_code


def test_a_made_up_cookie_does_not_buy_a_fresh_budget(db, freezer):
    """A random well-formed token per request is still capped per IP, at 10x the per-session budget."""
    freezer.move_to("2026-12-01T10:00:00Z")
    c = from_ip(app_for(db, **SMALL), "203.0.113.7")
    answers = [with_cookie(c, secrets.token_urlsafe(32)) for _ in range(31)]
    assert answers == [401] * 30 + [429]


def test_a_malformed_cookie_counts_as_no_cookie(db, freezer):
    freezer.move_to("2026-12-01T10:00:00Z")
    c = from_ip(app_for(db, **SMALL), "203.0.113.7")
    assert [with_cookie(c, f"junk-{i}") for i in range(4)] == [401, 401, 401, 429]
