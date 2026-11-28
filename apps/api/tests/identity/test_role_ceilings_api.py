from decimal import Decimal

import pytest
from conftest import login, make_test_client, make_user
from sqlalchemy import select

from oualimp.modules.audit import AuditEvent
from oualimp.modules.identity import Plant, Role, get_role_ceiling

ORDER = ["commercial_agent", "cashier", "gate_guard", "manager", "admin"]


@pytest.fixture
def admin_client(db):
    make_user(db, username="admin", role=Role.ADMIN)
    with make_test_client(db) as c:
        login(c, "admin")
        yield c


def put(c, role, discount):
    return c.put(f"/api/admin/role-ceilings/{role}", json={"discount_max_pct": discount})


def test_first_install_admin_unlimited_others_zero(admin_client):
    rows = admin_client.get("/api/admin/role-ceilings").json()
    assert [r["role"] for r in rows] == ORDER
    by_role = {r["role"]: r for r in rows}
    assert by_role["admin"] == {"role": "admin", "discount_max_pct": None}
    for role in ORDER[:-1]:
        assert by_role[role]["discount_max_pct"] == "0.00"


def test_admin_edits_a_role_ceiling(admin_client, db):
    r = put(admin_client, "manager", "10.5")
    assert r.status_code == 200
    assert r.json() == {"role": "manager", "discount_max_pct": "10.50"}
    assert get_role_ceiling(db, Role.MANAGER).discount_max_pct == Decimal("10.50")


def test_change_is_audited_with_old_and_new_values_as_strings(admin_client, db):
    put(admin_client, "manager", "10")
    put(admin_client, "manager", "12.5")
    first, second = db.scalars(
        select(AuditEvent).where(AuditEvent.action == "role_ceiling.updated").order_by(AuditEvent.seq)
    )
    assert first.actor_name == "admin"
    assert first.data == {
        "role": "manager",
        "changes": {"discount_max_pct": {"from": "0.00", "to": "10.00"}},
    }
    assert second.data == {"role": "manager", "changes": {"discount_max_pct": {"from": "10.00", "to": "12.50"}}}


def test_unchanged_values_record_nothing(admin_client, db):
    put(admin_client, "cashier", "0")
    assert db.scalar(select(AuditEvent).where(AuditEvent.action == "role_ceiling.updated")) is None


@pytest.mark.parametrize("zero", ["-0", "-0.00", -0.0])
def test_negative_zero_is_plain_zero_and_records_nothing(admin_client, db, zero):
    r = put(admin_client, "cashier", zero)
    assert (r.status_code, r.json()["discount_max_pct"]) == (200, "0.00")
    assert db.scalar(select(AuditEvent).where(AuditEvent.action == "role_ceiling.updated")) is None


def test_admin_row_is_fixed(admin_client):
    r = put(admin_client, "admin", "1")
    assert (r.status_code, r.json()) == (422, {"detail": "admin_ceiling_fixed"})


@pytest.mark.parametrize("discount", ["-0.5", "100.01", "0.001", "abc", None, "NaN", "Infinity"])
def test_invalid_values_rejected(admin_client, discount):
    r = put(admin_client, "manager", discount)
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})


def test_unknown_role_rejected(admin_client):
    r = put(admin_client, "boss", "0")
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})


def test_boundaries_accepted(admin_client):
    r = put(admin_client, "manager", "100")
    assert r.json()["discount_max_pct"] == "100.00"


def test_cashier_gets_forbidden_role(db):
    make_user(db, username="ali", role=Role.CASHIER, plants=[Plant(code="P1", name="C1")])
    with make_test_client(db) as c:
        login(c, "ali")
        assert c.get("/api/admin/role-ceilings").json() == {"detail": "forbidden_role"}
        assert put(c, "cashier", "1").json() == {"detail": "forbidden_role"}
