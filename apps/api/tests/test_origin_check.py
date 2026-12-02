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


# The pilot (ADR 0007): the web app's rewrite forwards /api/* with the API's own Host, while the
# browser's Origin stays the web app's. OUALIMP_ALLOWED_ORIGINS lists that origin explicitly.
SITE = "https://oualimp.onrender.com"
API_HOST = "oualimp-api.onrender.com"


@pytest.fixture
def proxied(db):
    from oualimp.config import Settings

    make_user(db, username="ali")
    with make_test_client(db, Settings(allowed_origins=[SITE])) as client:
        assert login(client, "ali").status_code == 200
        yield client


@pytest.mark.parametrize("origin", [SITE, "HTTPS://OUALIMP.onrender.com"])
def test_a_listed_origin_passes_behind_a_rewriting_proxy(proxied, origin):
    assert logout(proxied, Origin=origin, Host=API_HOST) == (204, None)


@pytest.mark.parametrize(
    "origin", ["https://evil.example", "http://oualimp.onrender.com", f"{SITE}:8443", f"{SITE}/", "null"]
)
def test_an_unlisted_origin_is_still_refused_behind_the_proxy(proxied, origin):
    assert logout(proxied, Origin=origin, Host=API_HOST) == FORBIDDEN


def test_no_origin_still_passes_with_a_list(proxied):
    assert logout(proxied, Host=API_HOST) == (204, None)


def test_the_same_host_rule_still_holds_with_a_list(proxied):
    assert logout(proxied, Origin="http://testserver") == (204, None)


def test_without_a_list_a_proxied_origin_is_refused(c):
    """Default (the VPS): nothing listed, so only the same-host rule applies."""
    assert logout(c, Origin=SITE, Host=API_HOST) == FORBIDDEN


@pytest.mark.parametrize("bad", [f"{SITE}/", "oualimp.onrender.com", "*"])
def test_a_malformed_allowed_origin_stops_the_settings_from_loading(bad):
    """A typo must fail at start-up, not silently refuse every write from the web app."""
    from oualimp.config import Settings

    with pytest.raises(ValueError, match="scheme://host"):
        Settings(allowed_origins=[bad])
