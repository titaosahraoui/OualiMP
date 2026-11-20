"""The audit log itself: same-transaction writes, append-only, hash chain, admin-only browsing."""

import uuid
from contextlib import nullcontext
from decimal import Decimal

import pytest
from conftest import login, make_test_client, make_user
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from oualimp.cli import main as cli
from oualimp.modules.audit import AuditEvent, record_event, verify_chain
from oualimp.modules.identity import Plant, Role


def record(db, n=1, action="plant.created"):
    for i in range(n):
        record_event(
            db, actor_id=None, actor_name="admin", action=action, entity_type="plant", entity_id=uuid.uuid4(),
            data={"code": f"P{i}"},
        )
    db.flush()


@pytest.fixture
def admin_client(db):
    make_user(db, username="admin", role=Role.ADMIN)
    with make_test_client(db) as c:
        login(c, "admin")
        yield c


# --- transaction ----------------------------------------------------------------------------


def test_record_event_does_not_commit_on_its_own(db):
    savepoint = db.begin_nested()
    record(db)
    savepoint.rollback()
    assert db.scalar(select(AuditEvent)) is None


# --- append-only + chain --------------------------------------------------------------------


@pytest.mark.parametrize("sql", ["update audit_event set action = 'x'", "delete from audit_event"])
def test_events_cannot_be_changed_or_deleted(db, sql):
    record(db)
    savepoint = db.begin_nested()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text(sql))
    savepoint.rollback()


def test_chain_verifies_and_detects_tampering(db):
    record(db, 3)
    assert verify_chain(db) is None
    second = db.scalars(select(AuditEvent).order_by(AuditEvent.seq)).all()[1]
    db.execute(text("alter table audit_event disable trigger user"))
    db.execute(text("update audit_event set data = '{\"code\": \"P9\"}' where seq = :s"), {"s": second.seq})
    db.execute(text("alter table audit_event enable trigger user"))
    db.expire_all()
    assert verify_chain(db) == second.seq


def test_chain_verifies_whatever_the_database_time_zone(db):
    record(db, 2)
    db.execute(text("set local time zone 'Africa/Algiers'"))
    db.expire_all()
    assert verify_chain(db) is None


def test_cli_audit_verify_prints_head_to_record_elsewhere(db, capsys):
    record(db, 2)
    head = db.scalars(select(AuditEvent).order_by(AuditEvent.seq.desc())).first()
    assert cli(["audit-verify"], session_factory=lambda: nullcontext(db)) == 0
    out = capsys.readouterr().out
    assert "2 events, chain intact" in out
    assert f"head: #{head.seq} {head.hash}" in out


@pytest.fixture
def other_database(engine):
    """A second, committed database holding only an audit trail (as a restored backup copy would)."""
    url = engine.url.set(database="oualimp_audit_copy_test")
    admin = engine.execution_options(isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'drop database if exists "{url.database}"'))
        conn.execute(text(f'create database "{url.database}"'))
    copy = create_engine(url)
    AuditEvent.__table__.create(copy)
    try:
        yield copy
    finally:
        copy.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'drop database if exists "{url.database}" with (force)'))


def test_cli_audit_verify_checks_the_database_given_by_url(db, other_database, capsys):
    record(db, 1)  # in the application's database: must not be what gets checked
    with Session(other_database) as s:
        record(s, 3)
        s.commit()
        copy_head = s.scalars(select(AuditEvent).order_by(AuditEvent.seq.desc())).first()
    url = other_database.url.render_as_string(hide_password=False)
    assert cli(["audit-verify", "--database-url", url], session_factory=lambda: nullcontext(db)) == 0
    out = capsys.readouterr().out
    assert "3 events, chain intact" in out
    assert f"head: #{copy_head.seq} {copy_head.hash}" in out

    with other_database.begin() as conn:
        conn.execute(text("update audit_event set data = '{\"code\": \"P9\"}' where seq = :s"), {"s": copy_head.seq})
    assert cli(["audit-verify", "--database-url", url]) == 1
    assert f"audit trail altered at event {copy_head.seq}" in capsys.readouterr().err


def test_cli_audit_verify_reads_a_password_left_out_of_the_url_from_pgpassword(other_database, monkeypatch, capsys):
    # restore-check.sh passes the password this way, so no password character needs URL-escaping.
    monkeypatch.setenv("PGPASSWORD", other_database.url.password or "")
    url = other_database.url.set(password=None).render_as_string(hide_password=False)
    assert cli(["audit-verify", "--database-url", url]) == 0
    assert "0 events, chain intact" in capsys.readouterr().out


def test_cli_audit_verify_unreachable_database_url_fails_cleanly(engine, capsys):
    url = engine.url.set(database="oualimp_no_such_database_test").render_as_string(hide_password=False)
    assert cli(["audit-verify", "--database-url", url]) == 1
    assert "error: cannot read the database" in capsys.readouterr().err


@pytest.mark.parametrize("bad", [{"amount": 1.5}, {"amount": Decimal("12.50")}, {"n": [1e16]}])
def test_record_event_refuses_values_that_would_not_hash_stably(db, bad):
    with pytest.raises(TypeError, match="audit data"):
        record_event(db, actor_id=None, actor_name=None, action="x.y", entity_type="x", entity_id=None, data=bad)


def test_record_event_requires_read_committed(engine):
    """Under REPEATABLE READ the 'last hash' read predates the lock wait and could fork the chain."""
    with Session(engine) as s:
        s.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        with pytest.raises(RuntimeError, match="READ COMMITTED"):
            record_event(s, actor_id=None, actor_name=None, action="x.y", entity_type="x", entity_id=None, data={})
        s.rollback()


# --- browsing -------------------------------------------------------------------------------


def test_admin_lists_events_newest_first(admin_client, db):
    record(db, 3)
    r = admin_client.get("/api/admin/audit")
    assert r.status_code == 200
    body = r.json()
    assert [e["data"]["code"] for e in body["items"]] == ["P2", "P1", "P0"]
    assert body["next_before"] is None
    first = body["items"][0]
    assert set(first) == {"seq", "at", "actor_name", "action", "entity_type", "entity_id", "data"}


def test_pagination_with_before_and_200_max(admin_client, db):
    record(db, 205)
    page1 = admin_client.get("/api/admin/audit", params={"limit": 200}).json()
    assert len(page1["items"]) == 200 and page1["next_before"] is not None
    page2 = admin_client.get("/api/admin/audit", params={"limit": 200, "before": page1["next_before"]}).json()
    assert len(page2["items"]) == 5 and page2["next_before"] is None
    seqs = [e["seq"] for e in page1["items"] + page2["items"]]
    assert seqs == sorted(seqs, reverse=True) and len(set(seqs)) == 205


def test_default_page_size_is_50(admin_client, db):
    record(db, 60)
    assert len(admin_client.get("/api/admin/audit").json()["items"]) == 50


@pytest.mark.parametrize("limit", [0, 201])
def test_limit_out_of_range(admin_client, limit):
    r = admin_client.get("/api/admin/audit", params={"limit": limit})
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})


def test_cursor_beyond_bigint_is_rejected_not_500(admin_client):
    r = admin_client.get("/api/admin/audit", params={"before": 2**63})
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})


@pytest.mark.parametrize("role", [r for r in Role if r is not Role.ADMIN])
def test_non_admins_get_forbidden_role(db, role):
    make_user(db, username="staff", role=role, plants=[Plant(code="P1", name="C1")])
    with make_test_client(db) as c:
        login(c, "staff")
        assert c.get("/api/admin/audit").json() == {"detail": "forbidden_role"}


def test_anonymous_gets_401(client):
    assert client.get("/api/admin/audit").json() == {"detail": "not_authenticated"}
