from conftest import worker_database_url
from sqlalchemy import make_url, text


def test_db_fixture_connects_to_test_database(db):
    """This worker's own test database (`oualimp_test` serially, `oualimp_gw0_test` under xdist)."""
    assert db.execute(text("select current_database()")).scalar() == make_url(worker_database_url()).database


def test_alembic_version_table_exists(db):
    assert db.execute(text("select count(*) from alembic_version")).scalar() == 1


def test_writes_are_rolled_back_between_tests_part1(db):
    db.execute(text("create table if not exists rollback_probe (x int)"))
    db.execute(text("insert into rollback_probe values (1)"))


def test_writes_are_rolled_back_between_tests_part2(db):
    exists = db.execute(text("select to_regclass('public.rollback_probe')")).scalar()
    assert exists is None
