from decimal import Decimal

import pytest
from conftest import make_user
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from oualimp.modules.accounts import EntryKind, balance, lock_account, post_entry
from oualimp.modules.identity import CurrentUser, Role


@pytest.fixture
def cashier_user(db):
    u = make_user(db, username="caisse1", role=Role.CASHIER)
    return CurrentUser(id=u.id, username=u.username, full_name=u.full_name, role=u.role, plant_ids=frozenset())


def test_balance_is_sum_of_entries(db, customer, cashier_user):
    e = post_entry(db, customer_id=customer.id, kind=EntryKind.DEPOSIT, amount=Decimal("1000.00"), actor=cashier_user)
    post_entry(db, customer_id=customer.id, kind=EntryKind.ORDER_CHARGE, amount=Decimal("-1500.50"), actor=None)
    assert balance(db, customer.id) == Decimal("-500.50")
    assert e.actor_name == "caisse1" and e.actor_id == cashier_user.id


def test_balance_of_empty_account_is_zero(db, customer):
    assert balance(db, customer.id) == Decimal("0")


@pytest.mark.parametrize(
    "kind,amount", [(EntryKind.DEPOSIT, "-1"), (EntryKind.ORDER_CHARGE, "5"), (EntryKind.ADJUSTMENT, "0")]
)
def test_sign_rules(db, customer, kind, amount):
    with pytest.raises(IntegrityError), db.begin_nested():
        post_entry(db, customer_id=customer.id, kind=kind, amount=Decimal(amount), actor=None)


@pytest.mark.parametrize(
    "sql", ["update account_entry set amount = 1", "delete from account_entry", "truncate account_entry"]
)
def test_entries_are_append_only(db, customer, sql):
    post_entry(db, customer_id=customer.id, kind=EntryKind.DEPOSIT, amount=Decimal("1"), actor=None)
    with pytest.raises(DBAPIError, match="append-only"), db.begin_nested():
        db.execute(text(sql))


LOCK_PROBE = text("select pg_try_advisory_xact_lock(hashtextextended(:customer_id, 0))")


def other_connection_gets_lock(engine, customer_id) -> bool:
    with engine.connect() as other:
        tx = other.begin()
        try:
            return other.execute(LOCK_PROBE, {"customer_id": str(customer_id)}).scalar()
        finally:
            tx.rollback()


def test_lock_account_excludes_other_connections(db, engine, customer):
    assert other_connection_gets_lock(engine, customer.id) is True  # probe works when nobody holds it
    lock_account(db, customer.id)
    lock_account(db, customer.id)  # re-entrant
    assert other_connection_gets_lock(engine, customer.id) is False


def test_post_entry_takes_the_account_lock(db, engine, customer):
    post_entry(db, customer_id=customer.id, kind=EntryKind.DEPOSIT, amount=Decimal("1"), actor=None)
    assert other_connection_gets_lock(engine, customer.id) is False
