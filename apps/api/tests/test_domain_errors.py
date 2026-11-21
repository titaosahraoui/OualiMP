"""Domain errors become HTTP responses in one place: each module's error class declares the status
of its codes, one app-level handler answers `{"detail": code}`, unknown codes fall back to 422."""

import uuid

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from oualimp.errors import DomainError
from oualimp.main import create_app
from oualimp.modules.cashdesk import CashdeskError
from oualimp.modules.concrete import ConcreteError
from oualimp.modules.customers import CustomerError
from oualimp.modules.dashboard import DashboardError
from oualimp.modules.fleet import FleetError
from oualimp.modules.identity import IdentityError, Role
from oualimp.modules.pricing import PricingError

from conftest import client_as, set_ceiling

ERROR_CLASSES = [CashdeskError, ConcreteError, CustomerError, DashboardError, FleetError, IdentityError, PricingError]


def client_raising(error: DomainError) -> TestClient:
    """An app with one extra route that raises `error`, to observe the handler through HTTP."""
    app = create_app()
    router = APIRouter()

    @router.get("/raise")
    def raise_it() -> None:
        raise error

    app.include_router(router)
    return TestClient(app)


DECLARED = [(cls, code, status) for cls in ERROR_CLASSES for code, status in cls.STATUS.items()]


@pytest.mark.parametrize(("cls", "code", "status"), DECLARED, ids=[f"{c.__name__}-{k}" for c, k, _ in DECLARED])
def test_declared_codes_answer_their_status(cls, code, status):
    r = client_raising(cls(code)).get("/raise")
    assert (r.status_code, r.json()) == (status, {"detail": code})


@pytest.mark.parametrize("cls", ERROR_CLASSES, ids=lambda c: c.__name__)
def test_undeclared_code_falls_back_to_422(cls):
    r = client_raising(cls("some_new_rule")).get("/raise")
    assert (r.status_code, r.json()) == (422, {"detail": "some_new_rule"})


def test_fleet_declares_its_pick_codes():
    """Codes `fleet` raises are declared in `fleet`, not in the modules that surface them."""
    assert FleetError.STATUS["vehicle_not_pickable"] == 409
    assert FleetError.STATUS["load_over_capacity"] == 409
    assert FleetError.STATUS["driver_inactive"] == 409
    assert "vehicle_not_pickable" not in ConcreteError.STATUS


# --- representative real endpoints, one per status class ------------------------------------------


def test_not_found_through_endpoints(db: Session):
    agent = client_as(db, Role.COMMERCIAL_AGENT)
    r = agent.get(f"/api/customers/{uuid.uuid4()}")
    assert (r.status_code, r.json()) == (404, {"detail": "customer_not_found"})
    r = agent.get(f"/api/customers/{uuid.uuid4()}/account")
    assert (r.status_code, r.json()) == (404, {"detail": "customer_not_found"})
    r = agent.get(f"/api/orders/{uuid.uuid4()}")
    assert (r.status_code, r.json()) == (404, {"detail": "order_not_found"})
    guard = client_as(db, Role.GATE_GUARD)
    r = guard.post("/api/gate/exits", json={"number": " bl-2026-999999 "})
    assert (r.status_code, r.json()) == (404, {"detail": "withdrawal_not_found"})
    cashier = client_as(db, Role.CASHIER)
    r = cashier.post(f"/api/order-increases/{uuid.uuid4()}/confirm-payment")
    assert (r.status_code, r.json()) == (404, {"detail": "increase_not_found"})


def test_conflict_and_unprocessable_through_endpoints(db: Session):
    admin = client_as(db, Role.ADMIN)
    body = {"code": "PX", "name": "Centrale X"}
    assert admin.post("/api/admin/plants", json=body).status_code == 201
    r = admin.post("/api/admin/plants", json=body)
    assert (r.status_code, r.json()) == (409, {"detail": "plant_code_taken"})
    r = admin.get("/api/dashboard", params={"from": "2026-05-02", "to": "2026-05-01"})
    assert (r.status_code, r.json()) == (422, {"detail": "range_invalid"})


def test_each_module_through_its_own_endpoints(db: Session, customer):
    admin = client_as(db, Role.ADMIN)
    # pricing: 404, 409
    r = admin.patch(f"/api/products/{uuid.uuid4()}", json={"name": "Béton"})
    assert (r.status_code, r.json()) == (404, {"detail": "product_not_found"})
    assert admin.post("/api/products", json={"code": "B99", "name": "Béton B99"}).status_code == 201
    r = admin.post("/api/products", json={"code": "B99", "name": "Encore"})
    assert (r.status_code, r.json()) == (409, {"detail": "product_code_taken"})
    # fleet: 404
    manager = client_as(db, Role.MANAGER)
    r = manager.get(f"/api/fleet/vehicles/{uuid.uuid4()}")
    assert (r.status_code, r.json()) == (404, {"detail": "vehicle_not_found"})
    # cashdesk: 404
    cashier = client_as(db, Role.CASHIER)
    r = cashier.get(f"/api/deposits/{uuid.uuid4()}/receipt")
    assert (r.status_code, r.json()) == (404, {"detail": "deposit_not_found"})
    # customers: 403 (a declared non-HTTP rule, not the role guard)
    set_ceiling(db, Role.COMMERCIAL_AGENT, "1000.00")
    agent = client_as(db, Role.COMMERCIAL_AGENT)
    r = agent.put(f"/api/customers/{customer.id}/credit-limit", json={"credit_limit": "1000.01"})
    assert (r.status_code, r.json()) == (403, {"detail": "credit_limit_above_ceiling"})
    # an undeclared code through a real endpoint: 422
    r = agent.post("/api/customers", json={"kind": "individual", "name": "Ali", "phone": "abc"})
    assert (r.status_code, r.json()) == (422, {"detail": "phone_invalid"})
