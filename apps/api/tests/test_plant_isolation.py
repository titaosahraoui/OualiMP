"""IDOR guard (issue #88): a non-admin user of another Plant can never read or act on a Plant's records
through a route that names one by id.

Every route with a path parameter must be listed exactly once below:
- PLANT_SCOPED: called by an agent, a Cashier, a Manager and a Gate Guard of Plant P2 on records of
  Plant P1; each answer must be 403 or 404 (never a success, and never a 409/422 that shows the
  business logic was reached).
- NOT_PLANT_SCOPED: deliberately reachable from any Plant, with the reason.
A new `{id}` route fails `test_every_id_route_is_classified` until someone decides which it is."""

import re

import pytest
from concrete.helpers import client_for_plant, confirmed_order, fleet_pair, make_order, priced_plant
from conftest import client_as

from oualimp.main import create_app
from oualimp.modules.identity import Role

PLANT_SCOPED: dict[tuple[str, str], dict | None] = {
    # concrete: Orders
    ("GET", "/api/orders/{order_id}"): None,
    ("POST", "/api/orders/{order_id}/cancel"): {"reason": "Contrôle d accès"},
    ("PUT", "/api/orders/{order_id}/discount"): {"discount_pct": "0"},
    ("PUT", "/api/orders/{order_id}/pump"): {"pump_vehicle_id": None},
    ("POST", "/api/orders/{order_id}/reduce"): {"new_quantity_m3": "1.00", "reason": "Contrôle d accès"},
    ("POST", "/api/orders/{order_id}/close"): {"reason": "Contrôle d accès"},
    ("POST", "/api/orders/{order_id}/increases"): {"quantity_m3": "1.00"},
    ("POST", "/api/orders/{order_id}/withdrawals"): {"quantity_m3": "1.00", "truck": "12345-120-16", "driver": "Karim"},
    ("GET", "/api/orders/{order_id}/withdrawals"): None,
    ("POST", "/api/orders/{order_id}/paper-withdrawals"): {
        "quantity_m3": "1.00",
        "truck": "12345-120-16",
        "driver": "Karim",
        "paper_number": "123",
        "exited_at": "2026-01-01T10:00:00Z",
    },
    ("GET", "/api/orders/{order_id}/adjustments"): None,
    # concrete: quantity increases, Withdrawals, Delivery Notes
    ("POST", "/api/order-increases/{id}/cancel"): {"reason": "Contrôle d accès"},
    ("POST", "/api/order-increases/{id}/approve"): None,
    ("POST", "/api/withdrawals/{id}/cancel"): {"reason": "Contrôle d accès"},
    ("POST", "/api/withdrawals/{id}/adjustments"): {"quantity_returned_m3": "0.50", "reason": "Contrôle d accès"},
    ("GET", "/api/withdrawals/{id}/note"): None,
    ("GET", "/api/gate/withdrawals/{number}"): None,
    # cashdesk: everything reached through an Order
    ("GET", "/api/orders/{order_id}/payment"): None,
    ("GET", "/api/orders/{order_id}/sheet"): None,
    ("POST", "/api/orders/{order_id}/confirm-payment"): None,
    ("POST", "/api/orders/{order_id}/override-requests"): None,
    ("POST", "/api/orders/{order_id}/payments"): {"method": "cash", "amount": "1.00"},
    ("GET", "/api/orders/{order_id}/payments"): None,
    ("GET", "/api/order-increases/{id}/payment"): None,
    ("POST", "/api/order-increases/{id}/confirm-payment"): None,
    ("POST", "/api/order-increases/{id}/payments"): {"method": "cash", "amount": "1.00"},
    ("POST", "/api/order-payments/{payment_id}/cancel"): {"reason": "Contrôle d accès"},
    ("GET", "/api/order-payments/{payment_id}/receipt"): None,
    # pricing
    ("GET", "/api/plants/{plant_id}/price-list/current"): None,
    # fleet: changes to another Plant's Vehicles and Drivers
    ("PATCH", "/api/fleet/vehicles/{vehicle_id}"): {"label": "x"},
    ("POST", "/api/fleet/vehicles/{vehicle_id}/out-of-service"): {"reason": "Contrôle d accès"},
    ("POST", "/api/fleet/vehicles/{vehicle_id}/back-in-service"): None,
    ("PATCH", "/api/fleet/drivers/{driver_id}"): {"phone": "0550000000"},
}

NOT_PLANT_SCOPED: dict[tuple[str, str], str] = {
    # Admin only (Admins see every Plant; non-admins are refused by role, see test_admin_routes_protected)
    ("PATCH", "/api/admin/plants/{plant_id}"): "admin only",
    ("PATCH", "/api/admin/users/{user_id}"): "admin only",
    ("DELETE", "/api/admin/users/{user_id}"): "admin only",
    ("POST", "/api/admin/users/{user_id}/reset-password"): "admin only",
    ("PUT", "/api/admin/role-ceilings/{role}"): "admin only",
    ("POST", "/api/orders/{order_id}/override"): "admin only (Overrides, ADR 0004)",
    ("POST", "/api/override-requests/{request_id}/approve"): "admin only",
    ("POST", "/api/override-requests/{request_id}/refuse"): "admin only",
    ("POST", "/api/refund-decisions/{decision_id}/credit"): "admin only",
    ("POST", "/api/refund-decisions/{decision_id}/cash"): "admin only",
    ("PATCH", "/api/products/{product_id}"): "admin only; the catalogue is company-wide",
    ("PATCH", "/api/admixtures/{admixture_id}"): "admin only; the catalogue is company-wide",
    ("GET", "/api/plants/{plant_id}/price-lists"): "admin only",
    ("POST", "/api/plants/{plant_id}/price-lists"): "admin only",
    ("DELETE", "/api/fleet/lessors/{lessor_id}"): "admin only",
    ("DELETE", "/api/fleet/vehicles/{vehicle_id}"): "admin only",
    ("DELETE", "/api/fleet/drivers/{driver_id}"): "admin only",
    # Company-wide by design
    ("GET", "/api/customers/{customer_id}"): "Customers are shared across all Plants (GLOSSARY)",
    ("PATCH", "/api/customers/{customer_id}"): "Customers are shared across all Plants (GLOSSARY)",
    ("GET", "/api/customers/{customer_id}/account"): "one Customer Account across all Plants",
    ("GET", "/api/deposits/{deposit_id}/receipt"): "Account Top-ups have no Plant; a Cashier sees only their own",
    ("POST", "/api/deposits/{deposit_id}/cancel"): "Account Top-ups have no Plant; a Cashier only their own",
    ("POST", "/api/refunds/{refund_id}/pay"): "cash Refunds are paid at the company-wide desk",
    ("GET", "/api/refunds/{refund_id}/receipt"): "a Cashier sees only their own paid Refunds",
    ("PATCH", "/api/fleet/lessors/{lessor_id}"): "Lessors have no Plant",
    ("GET", "/api/fleet/vehicles/{vehicle_id}"): "trucks move between Plants; reading is company-wide",
    ("GET", "/api/fleet/drivers/{driver_id}"): "Drivers move with trucks; reading is company-wide",
}

OUTSIDER_ROLES = (Role.COMMERCIAL_AGENT, Role.CASHIER, Role.MANAGER, Role.GATE_GUARD)


def id_routes() -> set[tuple[str, str]]:
    return {
        (method.upper(), path)
        for path, operations in create_app().openapi()["paths"].items()
        if "{" in path
        for method in operations
    }


def test_every_id_route_is_classified():
    both = PLANT_SCOPED.keys() & NOT_PLANT_SCOPED.keys()
    assert both == set()
    assert id_routes() - PLANT_SCOPED.keys() - NOT_PLANT_SCOPED.keys() == set(), "classify the new route"
    assert (PLANT_SCOPED.keys() | NOT_PLANT_SCOPED.keys()) - id_routes() == set(), "route gone: drop it here"


@pytest.fixture
def p1_records(db, customer):
    """Records of Plant P1, made by P1 users: a confirmed Order with a Withdrawal and a pending quantity
    increase, its cash Order Payment, an unpaid Order, and a Vehicle and Driver homed at P1."""
    agent = client_as(db, Role.COMMERCIAL_AGENT, "agent_p1")
    cashier = client_as(db, Role.CASHIER, "cashier_p1")
    plant, _, _ = priced_plant(db, "P1")

    confirmed = confirmed_order(agent, cashier, db, customer)
    withdrawal = agent.post(
        f"/api/orders/{confirmed['id']}/withdrawals",
        json={"quantity_m3": "1.00", "truck": "12345-120-16", "driver": "Karim"},
    )
    assert withdrawal.status_code == 201, withdrawal.text
    increase = agent.post(f"/api/orders/{confirmed['id']}/increases", json={"quantity_m3": "1.00"})
    assert increase.status_code == 201, increase.text
    payment = cashier.get(f"/api/orders/{confirmed['id']}/payments").json()[0]
    unpaid = make_order(agent, db, customer)
    vehicle, driver = fleet_pair(db, plant)
    return {
        "order_id": unpaid["id"],
        "confirmed_order_id": confirmed["id"],
        "id": None,  # per route: a Withdrawal or an increase
        "withdrawal_id": withdrawal.json()["id"],
        "withdrawal_number": withdrawal.json()["number"],
        "increase_id": increase.json()["id"],
        "payment_id": payment["id"],
        "plant_id": str(plant.id),
        "vehicle_id": str(vehicle.id),
        "driver_id": str(driver.id),
    }


def fill(path: str, r: dict) -> str:
    if path.startswith("/api/withdrawals/{id}"):
        r = r | {"id": r["withdrawal_id"]}
    elif path.startswith("/api/order-increases/{id}"):
        r = r | {"id": r["increase_id"]}
    elif path.startswith("/api/gate/withdrawals/"):
        r = r | {"number": r["withdrawal_number"]}
    elif "withdrawals" in path or "adjustments" in path or "increases" in path or "sheet" in path:
        r = r | {"order_id": r["confirmed_order_id"]}  # these need an Order that is already confirmed
    return re.sub(r"\{(\w+)\}", lambda m: str(r[m.group(1)]), path)


@pytest.fixture
def outsiders(db):
    p2, _, _ = priced_plant(db, "P2")
    return {role: client_for_plant(db, p2, f"{role.value}_p2", role) for role in OUTSIDER_ROLES}


@pytest.mark.parametrize("method,path", sorted(PLANT_SCOPED))
def test_another_plant_cannot_reach_it(db, p1_records, outsiders, method, path):
    url = fill(path, p1_records)
    body = PLANT_SCOPED[(method, path)]
    for role, c in outsiders.items():
        r = c.request(method, url, json=body)
        assert r.status_code in (403, 404), f"{role.value} of P2: {method} {url} -> {r.status_code} {r.text}"
