import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from oualimp.cli import main


def as_app(db):
    db.execute(text("set local role oualimp_app"))


def test_app_role_can_read_and_write_identity_tables(db):
    as_app(db)
    db.execute(text("insert into plant(id, code, name, active) values (gen_random_uuid(), 'R1', 'x', true)"))
    assert db.execute(text("select count(*) from plant where code='R1'")).scalar() == 1


@pytest.mark.parametrize(
    "sql",
    [
        "alter table audit_event disable trigger audit_event_no_update_delete",
        "truncate audit_event",
        "update audit_event set action = 'x'",
        "delete from audit_event",
        "update account_entry set amount = 1",
        "delete from account_entry",
        "truncate account_entry",
        "create table evil(id int)",
    ],
)
def test_app_role_cannot_bypass_append_only_or_change_schema(db, sql):
    as_app(db)
    with pytest.raises(ProgrammingError) as e:  # psycopg InsufficientPrivilege
        with db.begin_nested():
            db.execute(text(sql))
    assert "permission denied" in str(e.value) or "must be owner" in str(e.value)


def test_every_table_is_granted_to_app_role(db):
    missing = (
        db.execute(
            text(
                """
        select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public' and c.relkind in ('r', 'p') and c.relname <> 'alembic_version'
        and not has_table_privilege('oualimp_app', c.oid, 'SELECT,INSERT')
        """
            )
        )
        .scalars()
        .all()
    )
    assert missing == []


def test_set_app_db_password_requires_password(monkeypatch, capsys):
    monkeypatch.delenv("OUALIMP_DB_PASSWORD", raising=False)
    assert main(["set-app-db-password"], session_factory=lambda: None) == 1
    assert "error: OUALIMP_DB_PASSWORD is not set" in capsys.readouterr().err
