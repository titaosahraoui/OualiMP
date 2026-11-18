"""Every /api/admin route, from any module, refuses non-admins. Walks the real route table so a
router mounted later without the admin check fails here."""

import re

from conftest import login, make_test_client, make_user

from oualimp.main import create_app
from oualimp.modules.identity import Plant, Role

ZERO = "00000000-0000-0000-0000-000000000000"


def admin_routes():
    # The OpenAPI schema is the public list of every mounted route (included routers are nested
    # objects in app.routes, so walking those would miss them).
    for path, operations in create_app().openapi()["paths"].items():
        if path.startswith("/api/admin"):
            for method in operations:
                yield method.upper(), re.sub(r"\{[^}]+\}", ZERO, path)


def test_there_are_admin_routes_to_check():
    paths = {p for _, p in admin_routes()}
    assert {"/api/admin/plants", "/api/admin/users", "/api/admin/audit"} <= paths


def test_every_admin_route_refuses_a_cashier(db):
    make_user(db, username="ali", role=Role.CASHIER, plants=[Plant(code="P1", name="C1")])
    with make_test_client(db) as c:
        login(c, "ali")
        for method, path in admin_routes():
            r = c.request(method, path, json={})
            assert (r.status_code, r.json()) == (403, {"detail": "forbidden_role"}), f"{method} {path}"
