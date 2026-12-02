"""Request body cap (issue #93, ADR 0007): a body over OUALIMP_MAX_BODY_BYTES (1 MiB) gets 413
request_too_large before the route runs. On the VPS Caddy caps first; on the pilot nothing in front
of the API does, so the API enforces it itself."""

import json

from conftest import login, make_test_client, make_user

MIB = 1_048_576
TOO_LARGE = (413, {"detail": "request_too_large"})


def json_body(size: int) -> bytes:
    """A valid login body padded with JSON whitespace to exactly `size` bytes."""
    body = json.dumps({"username": "ali", "password": "wrong"}).encode()
    return body + b" " * (size - len(body))


def test_a_declared_length_over_the_cap_is_refused_before_the_route_runs(db):
    make_user(db, username="ali")
    with make_test_client(db) as c:
        assert login(c, "ali").status_code == 200
        r = c.post("/api/auth/logout", content=b"x" * (MIB + 1))
        assert (r.status_code, r.json()) == TOO_LARGE
        assert c.get("/api/auth/me").status_code == 200  # logout did not run


def test_a_chunked_body_crossing_the_cap_is_refused(db):
    """No Content-Length: the bytes are counted as they arrive."""
    with make_test_client(db) as c:

        def chunks():
            for _ in range(5):
                yield b"x" * (MIB // 4)

        r = c.post("/api/auth/login", content=chunks(), headers={"Content-Type": "application/json"})
        assert (r.status_code, r.json()) == TOO_LARGE


def test_a_body_of_exactly_the_cap_reaches_the_route(db):
    make_user(db, username="ali")
    with make_test_client(db) as c:
        body = json_body(MIB)
        assert len(body) == MIB
        r = c.post("/api/auth/login", content=body, headers={"Content-Type": "application/json"})
        assert (r.status_code, r.json()) == (401, {"detail": "invalid_credentials"})


def test_a_chunked_body_under_the_cap_reaches_the_route(db):
    with make_test_client(db) as c:
        body = json.dumps({"username": "nobody", "password": "wrong"}).encode()
        r = c.post(
            "/api/auth/login", content=iter([body[:10], body[10:]]), headers={"Content-Type": "application/json"}
        )
        assert (r.status_code, r.json()) == (401, {"detail": "invalid_credentials"})


def test_reads_are_unaffected(client):
    assert client.get("/api/health/live").json() == {"status": "ok"}


def test_the_cap_is_a_setting(db):
    from oualimp.config import Settings

    with make_test_client(db, Settings(max_body_bytes=100)) as c:
        r = c.post("/api/auth/login", content=json_body(101), headers={"Content-Type": "application/json"})
        assert (r.status_code, r.json()) == TOO_LARGE


def test_an_oversize_body_spends_no_rate_limit_budget(db):
    """Mounted outside the rate limit: refusing a huge body costs the client's login budget nothing."""
    from fastapi.testclient import TestClient

    from oualimp.config import Settings
    from oualimp.db import get_db
    from oualimp.main import create_app

    app = create_app(Settings(rate_limit_login_per_minute=2))
    app.dependency_overrides[get_db] = lambda: db
    c = TestClient(app, client=("203.0.113.7", 50000))
    for _ in range(5):
        r = c.post("/api/auth/login", content=b"x" * (MIB + 1), headers={"Content-Type": "application/json"})
        assert (r.status_code, r.json()) == TOO_LARGE
    r = c.post("/api/auth/login", json={"username": "nobody", "password": "wrong"})
    assert (r.status_code, r.json()) == (401, {"detail": "invalid_credentials"})
