"""The production compose file and smoke test stay in step with the API (they are not run by pytest)."""

import pathlib

import yaml

DOCKER = pathlib.Path(__file__).parents[3] / "infrastructure" / "docker"


def compose() -> dict:
    return yaml.safe_load((DOCKER / "compose.prod.yml").read_text(encoding="utf-8"))


def test_api_healthcheck_uses_the_database_health_check():
    test = " ".join(compose()["services"]["api"]["healthcheck"]["test"])
    assert "http://localhost:8000/api/health'" in test


def test_smoke_test_checks_liveness_and_database_health():
    smoke = (DOCKER / "smoke.sh").read_text(encoding="utf-8")
    assert '"/api/health/live"' in smoke
    assert '"/api/health"' in smoke


def test_only_the_migrate_service_gets_the_owner_password():
    services = compose()["services"]
    for name, service in services.items():
        env = service.get("environment", {})
        holds_owner_password = any("POSTGRES_PASSWORD" in str(v) for v in env.values())
        assert holds_owner_password == (name in {"db", "migrate"}), name
    assert not any("MIGRATION" in key for key in services["api"]["environment"])


def test_migrate_runs_once_before_the_api():
    services = compose()["services"]
    assert services["migrate"]["entrypoint"] == ["api-migrate.sh"]
    assert services["migrate"]["restart"] == "no"
    assert services["api"]["depends_on"]["migrate"] == {"condition": "service_completed_successfully"}
    migrate = (DOCKER / "api-migrate.sh").read_text(encoding="utf-8")
    assert "alembic upgrade head" in migrate and "oualimp set-app-db-password" in migrate
    entrypoint = (DOCKER / "api-entrypoint.sh").read_text(encoding="utf-8")
    assert "alembic" not in entrypoint and "set-app-db-password" not in entrypoint


def test_caddy_serves_sw_uncached():
    caddy = (DOCKER / "Caddyfile").read_text(encoding="utf-8")
    assert "@pwa path /sw.js /manifest.webmanifest /registerSW.js" in caddy
    assert 'Cache-Control "no-cache"' in caddy
    assert "/assets/*" in caddy
    assert 'Cache-Control "public, max-age=31536000, immutable"' in caddy
    assert 'X-Frame-Options "DENY"' in caddy


def test_api_gets_the_vapid_settings_and_only_the_api():
    services = compose()["services"]
    env = services["api"]["environment"]
    for key in ("OUALIMP_VAPID_PUBLIC_KEY", "OUALIMP_VAPID_PRIVATE_KEY", "OUALIMP_VAPID_SUBJECT"):
        assert key in env, key
        assert "${" + key in str(env[key])  # from .env, never written into the compose file
    assert not any("VAPID" in k for name in ("db", "migrate", "caddy") for k in services[name].get("environment", {}))


def test_the_web_build_id_is_required_not_defaulted():
    """An unset GIT_SHA must fail the build, or every deploy would share one id and old saved dashboards would be kept."""
    build_id = compose()["services"]["caddy"]["build"]["args"]["VITE_BUILD_ID"]
    assert build_id == "${GIT_SHA:?set GIT_SHA to the deployed commit}"


CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


def test_caddy_sends_the_agreed_csp_report_only_and_permissions_policy():
    """Issue #92: Report-Only until a release runs clean through the e2e suite's CSP guard; then a
    follow-up switches to the enforcing Content-Security-Policy header."""
    caddy = (DOCKER / "Caddyfile").read_text(encoding="utf-8")
    assert f'Content-Security-Policy-Report-Only "{CSP}"' in caddy
    assert 'Permissions-Policy "camera=(), microphone=(), geolocation=(), payment=(), usb=()"' in caddy


def test_production_serves_no_api_docs():
    """Issue #93: no /docs, /redoc or /openapi.json in production; fixed here, not left to .env."""
    assert compose()["services"]["api"]["environment"]["OUALIMP_API_DOCS"] == "false"


def test_caddy_caps_api_request_bodies_at_1mb():
    """Issue #93: an oversize body is refused (413) before it reaches the API."""
    caddy = (DOCKER / "Caddyfile").read_text(encoding="utf-8")
    api_block = caddy.split("handle /api/* {", 1)[1].split("reverse_proxy", 1)[0]  # the /api block, before the proxy
    assert "request_body {" in api_block and "max_size 1MB" in api_block


def test_smoke_test_checks_the_body_cap():
    """Issue #93: the cap is also checked against the running stack, not only read from the Caddyfile."""
    smoke = (DOCKER / "smoke.sh").read_text(encoding="utf-8")
    assert "head -c 2000000" in smoke and '"$status" = "413"' in smoke
