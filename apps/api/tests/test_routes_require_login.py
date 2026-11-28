"""Every route except the health checks, login and logout answers 401 without a session cookie."""

import re

import pytest
from conftest import make_test_client

from oualimp.main import create_app

ZERO = "00000000-0000-0000-0000-000000000000"
PUBLIC = {
    ("GET", "/api/health"),
    ("GET", "/api/health/live"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
}


def protected_routes():
    for path, operations in create_app().openapi()["paths"].items():
        for method in operations:
            if (method.upper(), path) not in PUBLIC:
                yield method.upper(), re.sub(r"\{[^}]+\}", ZERO, path)


def test_there_are_routes_to_check():
    paths = {p for _, p in protected_routes()}
    assert {"/api/customers", "/api/admin/users", "/api/auth/me"} <= paths


@pytest.mark.parametrize("method,path", sorted(set(protected_routes())))
def test_route_requires_login(db, method, path):
    with make_test_client(db) as c:
        r = c.request(method, path, json={})
        assert (r.status_code, r.json()) == (401, {"detail": "not_authenticated"}), f"{method} {path}"
