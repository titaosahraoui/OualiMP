"""The client IP behind the pilot's proxies (plan Tasks 1 and 3, ADR 0007). The login rate limit keys on
`scope["client"]`, which uvicorn's proxy-header middleware sets from X-Forwarded-For. With `*` it takes the
left-most entry, which the client writes: measured on Render, a forged entry bypassed the login limit.
render.yaml's FORWARDED_ALLOW_IPS lists the proxies instead, so uvicorn walks the header from the right and
stops at the first untrusted address: the one Cloudflare appended, after anything the client sent.

The X-Forwarded-For values below were recorded on Render on 2026-12-02 (real client 105.108.202.181)."""

import pathlib

import pytest
import yaml
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from oualimp.config import Settings
from oualimp.db import get_db
from oualimp.main import create_app

REPO = pathlib.Path(__file__).parents[3]
CLIENT = "105.108.202.181"
RENDER_PEER = ("10.26.25.170", 50000)  # Render's internal load balancer, the API's direct peer
# Through the web app: client, Cloudflare (web), Render's rewrite proxy, Cloudflare (API), Render internal.
VIA_REWRITE = f"{CLIENT}, 172.68.23.187, 172.68.23.187,74.220.48.216, 172.68.175.11, 10.28.190.31"
DIRECT = f"{CLIENT}, 104.23.122.17, 10.28.190.31"  # straight to oualimp-api.onrender.com
LIMITED = (429, {"detail": "rate_limited"})


def render_trusted_proxies() -> str:
    services = yaml.safe_load((REPO / "render.yaml").read_text(encoding="utf-8"))["services"]
    (api,) = [s for s in services if s["name"] == "oualimp-api"]
    return {v["key"]: v["value"] for v in api["envVars"] if "value" in v}["FORWARDED_ALLOW_IPS"]


@pytest.fixture
def behind_render(db):
    """The app as Render runs it: uvicorn's proxy-header middleware with render.yaml's trusted list."""
    app = create_app(Settings(rate_limit_login_per_minute=3))
    app.dependency_overrides[get_db] = lambda: db
    return TestClient(ProxyHeadersMiddleware(app, trusted_hosts=render_trusted_proxies()), client=RENDER_PEER)


def login(c: TestClient, xff: str):
    r = c.post("/api/auth/login", json={"username": "nobody", "password": "wrong"}, headers={"X-Forwarded-For": xff})
    return r.status_code, r.json()


@pytest.mark.parametrize("path", [VIA_REWRITE, DIRECT], ids=["via-rewrite", "direct"])
@pytest.mark.parametrize("forged", ["198.51.100.{n}", "198.51.100.{n}, 10.0.0.1", "198.51.100.{n}, 172.68.1.1"])
def test_a_forged_forwarded_for_does_not_change_the_login_key(behind_render, freezer, path, forged):
    """The header Cloudflare passes on starts with whatever the client sent, even entries that look trusted."""
    freezer.move_to("2026-12-02T16:00:00Z")
    for n in range(3):
        assert login(behind_render, f"{forged.format(n=n)},{path}")[0] == 401
    assert login(behind_render, f"{forged.format(n=99)},{path}") == LIMITED


def test_each_real_client_keeps_its_own_budget(behind_render, freezer):
    freezer.move_to("2026-12-02T16:00:00Z")
    for _ in range(3):
        login(behind_render, VIA_REWRITE)
    assert login(behind_render, VIA_REWRITE) == LIMITED
    other = VIA_REWRITE.replace(CLIENT, "41.200.1.1", 1)
    assert login(behind_render, other)[0] == 401  # not every user behind the rewrite shares one key


def test_the_vps_keeps_trusting_caddy():
    """The default stays `*`: on the VPS only Caddy reaches the API, and Caddy replaces X-Forwarded-For."""
    docker = REPO / "infrastructure" / "docker"
    entrypoint = (docker / "api-entrypoint.sh").read_text(encoding="utf-8")
    assert '--forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-*}"' in entrypoint
    compose = yaml.safe_load((docker / "compose.prod.yml").read_text(encoding="utf-8"))
    assert "FORWARDED_ALLOW_IPS" not in compose["services"]["api"]["environment"]
