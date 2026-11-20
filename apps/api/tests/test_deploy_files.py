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
