"""Every route except the health checks, login and logout answers 401 without a session cookie."""

import re

import pytest
from conftest import make_test_client
from fastapi import APIRouter
from fastapi.routing import APIRoute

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


def mounted_routes(routes):
    """Every APIRoute actually mounted, including ones hidden from the schema. Included routers are
    nested objects in app.routes (FastAPI >= 0.16x), so recurse into them."""
    for r in routes:
        if isinstance(r, APIRoute):
            yield r
        elif hasattr(r, "original_router"):
            yield from mounted_routes(r.original_router.routes)
        elif isinstance(r, APIRouter):
            yield from mounted_routes(r.routes)


def test_there_are_routes_to_check():
    paths = {p for _, p in protected_routes()}
    assert {"/api/customers", "/api/admin/users", "/api/auth/me"} <= paths


def test_no_route_hides_from_this_check():
    """The 401 check walks the OpenAPI schema, so a route with include_in_schema=False would escape it."""
    routes = list(mounted_routes(create_app().routes))
    hidden = [f"{sorted(r.methods)} {r.path}" for r in routes if not r.include_in_schema]
    assert hidden == []
    schema_operations = sum(len(ops) for ops in create_app().openapi()["paths"].values())
    assert sum(len(r.methods) for r in routes) == schema_operations


@pytest.mark.parametrize("method,path", sorted(set(protected_routes())))
def test_route_requires_login(db, method, path):
    with make_test_client(db) as c:
        r = c.request(method, path, json={})
        assert (r.status_code, r.json()) == (401, {"detail": "not_authenticated"}), f"{method} {path}"
