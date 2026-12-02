"""Origin check (issue #91): a state-changing /api request whose Origin names another site is refused
with 403 origin_forbidden, as defence in depth behind the SameSite=Strict session cookie. The test
client's own origin is http://testserver."""

import pytest
from conftest import DEFAULT_PASSWORD, login, make_test_client, make_user

FORBIDDEN = (403, {"detail": "origin_forbidden"})


@pytest.fixture
def c(db):
    make_user(db, username="ali")
    with make_test_client(db) as client:
        assert login(client, "ali").status_code == 200
        yield client


def logout(c, **headers):
    r = c.post("/api/auth/logout", headers=headers)
    return r.status_code, (r.json() if r.content else None)


@pytest.mark.parametrize(
    "origin", ["https://evil.example", "http://testserver.evil.example", "http://testserver:8443", "null"]
)
def test_a_write_from_another_origin_is_refused(c, origin):
    assert logout(c, Origin=origin) == FORBIDDEN
    assert c.get("/api/auth/me").status_code == 200  # the session was not closed


def test_a_write_from_our_own_origin_goes_through(c):
    assert logout(c, Origin="http://testserver") == (204, None)


def test_a_write_without_origin_goes_through(c):
    """Some clients send no Origin (older browsers, curl); SameSite=Strict still protects the cookie."""
    assert logout(c) == (204, None)


def test_reads_are_not_checked(c):
    assert c.get("/api/auth/me", headers={"Origin": "https://evil.example"}).status_code == 200


def test_login_from_another_origin_is_refused(db):
    """Login CSRF: another site must not sign the browser into an account of its choosing."""
    make_user(db, username="ali")
    with make_test_client(db) as c:
        r = c.post(
            "/api/auth/login",
            json={"username": "ali", "password": DEFAULT_PASSWORD},
            headers={"Origin": "https://evil.example"},
        )
        assert (r.status_code, r.json()) == FORBIDDEN
