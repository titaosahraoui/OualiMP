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


# The pilot (ADR 0007): render.yaml declares the Render services. Secret values live in the Render
# dashboard (`sync: false`); the owner password never reaches Render (ADR 0003).
REPO = DOCKER.parents[1]
SITE_ORIGIN = "https://oualimp.onrender.com"


def blueprint() -> dict[str, dict]:
    services = yaml.safe_load((REPO / "render.yaml").read_text(encoding="utf-8"))["services"]
    return {s["name"]: s for s in services}


def api_env() -> dict[str, dict]:
    return {v["key"]: v for v in blueprint()["oualimp-api"]["envVars"]}


def caddy_site_headers() -> dict[str, str]:
    """The `header { ... }` block of the Caddyfile: name -> value."""
    caddy = (DOCKER / "Caddyfile").read_text(encoding="utf-8")
    block = caddy.split("\theader {", 1)[1].split("}", 1)[0]
    lines = [line.strip() for line in block.splitlines() if line.strip() and not line.strip().startswith("#")]
    return {name: value.strip('"') for name, value in (line.split(" ", 1) for line in lines)}


def static_headers(path: str) -> dict[str, str]:
    return {h["name"]: h["value"] for h in blueprint()["oualimp"]["headers"] if h["path"] == path}


def test_render_never_gets_an_owner_or_migration_credential():
    for name, service in blueprint().items():
        for var in service.get("envVars", []):
            key = var["key"]
            assert not any(word in key for word in ("MIGRATION", "POSTGRES", "OWNER", "DATABASE_URL")), (name, key)


def test_the_render_api_connects_as_the_application_role_over_tls():
    env = api_env()
    assert env["OUALIMP_DB_USER"]["value"] == "oualimp_app"
    assert env["OUALIMP_DB_SSLMODE"]["value"] == "require"
    assert env["OUALIMP_DB_NAME"]["value"] == "oualimp"


def test_the_render_api_runs_with_production_settings():
    env = api_env()
    assert env["OUALIMP_COOKIE_SECURE"]["value"] == "true"
    assert env["OUALIMP_API_DOCS"]["value"] == "false"
    assert env["OUALIMP_ALLOWED_ORIGINS"]["value"] == f'["{SITE_ORIGIN}"]'


def test_render_secrets_are_set_in_the_dashboard_not_in_the_file():
    env = api_env()
    for key in ("OUALIMP_DB_HOST", "OUALIMP_DB_PASSWORD", "OUALIMP_VAPID_PUBLIC_KEY", "OUALIMP_VAPID_PRIVATE_KEY"):
        assert env[key] == {"key": key, "sync": False}, key


def test_the_render_api_is_built_from_the_api_image_and_checks_the_database():
    api = blueprint()["oualimp-api"]
    assert (api["type"], api["runtime"], api["plan"], api["region"]) == ("web", "docker", "free", "frankfurt")
    assert api["dockerfilePath"] == "./infrastructure/docker/api.Dockerfile"
    assert api["healthCheckPath"] == "/api/health"


def test_render_entrypoint_listens_on_renders_port():
    entrypoint = (DOCKER / "api-entrypoint.sh").read_text(encoding="utf-8")
    assert '--port "${PORT:-8000}"' in entrypoint


def test_render_never_deploys_by_itself():
    """deploy-pilot migrates first, then calls the deploy hooks; an auto-deploy would skip the migration."""
    for name, service in blueprint().items():
        assert service["autoDeployTrigger"] == "off", name


def test_the_web_app_forwards_the_api_before_the_spa_fallback():
    routes = blueprint()["oualimp"]["routes"]
    assert routes == [
        {"type": "rewrite", "source": "/api/*", "destination": "https://oualimp-api.onrender.com/api/*"},
        {"type": "rewrite", "source": "/*", "destination": "/index.html"},
    ]


def test_the_web_app_is_built_with_the_deployed_commit_as_build_id():
    web = blueprint()["oualimp"]
    assert (web["type"], web["runtime"]) == ("web", "static")
    assert "VITE_BUILD_ID=$RENDER_GIT_COMMIT pnpm --filter web build" in web["buildCommand"]
    assert web["staticPublishPath"] == "./apps/web/dist"


def test_the_web_app_builds_on_renders_image_with_cis_node():
    """Render's build image has a read-only /usr/bin, so `corepack enable` fails there; Render already
    installs with the pnpm named in package.json. Node is pinned to CI's major version."""
    web = blueprint()["oualimp"]
    assert "corepack" not in web["buildCommand"]
    env = {v["key"]: v.get("value") for v in web["envVars"]}
    ci = (REPO / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert env["NODE_VERSION"] == "22" and "node-version: 22" in ci


def test_the_web_app_sends_the_caddyfile_security_headers():
    """One source of truth: the Caddyfile. The CSP (Report-Only, issue #92) must not drift between the two."""
    caddy = caddy_site_headers()
    assert caddy["Content-Security-Policy-Report-Only"] == CSP
    assert static_headers("/*") == caddy


def test_the_web_app_caches_like_caddy():
    for path in ("/sw.js", "/manifest.webmanifest", "/registerSW.js"):
        assert static_headers(path) == {"Cache-Control": "no-cache"}, path
    assert static_headers("/assets/*") == {"Cache-Control": "public, max-age=31536000, immutable"}


def test_a_failed_pilot_deploy_fails_its_job():
    """The deploy step pipes through tee: without pipefail (the default shell has none) a failure ends green."""
    workflow = yaml.safe_load((REPO / ".github" / "workflows" / "deploy-pilot.yml").read_text(encoding="utf-8"))
    (step,) = [s for s in workflow["jobs"]["deploy"]["steps"] if "deploy-pilot.sh" in s.get("run", "")]
    assert step["shell"] == "bash"  # GitHub runs an explicit `bash` with -eo pipefail


def test_the_pilot_deploys_from_the_prod_branch():
    """main is integration; merging main into Prod is the release. Render, CI and deploy-pilot agree on it."""
    for name, service in blueprint().items():
        assert service["branch"] == "Prod", name
    workflows = REPO / ".github" / "workflows"
    ci = yaml.safe_load((workflows / "ci.yml").read_text(encoding="utf-8"))
    assert "Prod" in ci[True]["push"]["branches"]  # PyYAML reads the `on:` key as True
    deploy = yaml.safe_load((workflows / "deploy-pilot.yml").read_text(encoding="utf-8"))
    assert deploy[True]["workflow_run"]["branches"] == ["Prod"]
    (checkout,) = [s for s in deploy["jobs"]["deploy"]["steps"] if s.get("uses", "").startswith("actions/checkout")]
    assert checkout["with"]["ref"].endswith("|| 'Prod' }}")  # a manual run without a ref deploys Prod's head


def test_the_restore_check_picks_the_newest_backup_from_the_plain_run_list():
    """`gh run list --status success` uses GitHub's lagging search: it returned the previous backup."""
    steps = yaml.safe_load((REPO / ".github/workflows/restore-check-pilot.yml").read_text(encoding="utf-8"))["jobs"]
    script = next(st["run"] for job in steps.values() for st in job["steps"] if st.get("name") == "Download the backup")
    command = " ".join(line for line in script.splitlines() if not line.lstrip().startswith("#"))
    assert "--status" not in command
    assert 'select(.conclusion == "success")' in script
