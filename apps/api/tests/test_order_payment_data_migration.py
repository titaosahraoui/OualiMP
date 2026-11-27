"""Issue #47: data recorded before the Order Payment model (ADR 0004) is migrated to its rules.

Runs on its own throw-away database: migrate to 0021 (the last revision before the refactor), insert
rows the way the old application wrote them, migrate to head, then read them back through the API."""

import uuid
from decimal import Decimal
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.orm import Session

from conftest import API_ROOT, client_as, ensure_test_database
from oualimp.config import get_settings
from oualimp.modules.identity import Role

BEFORE_REFACTOR = "0021"

PLANT = uuid.uuid4()
PRODUCT = uuid.uuid4()
AGENT = uuid.uuid4()
MANAGER = uuid.uuid4()
ADMIN = uuid.uuid4()
IN_CREDIT = uuid.uuid4()  # Top-ups by cash and transfer, one Order awaiting confirmation
IN_DEBT = uuid.uuid4()  # negative balance from an Order confirmed under a Credit Limit
WAITING = uuid.uuid4()  # sale awaiting confirmation
INTERNAL = uuid.uuid4()  # Internal Order awaiting the Manager's approval
OPEN = uuid.uuid4()  # confirmed Order with a pending quantity increase
INCREASE = uuid.uuid4()
WAITING_ADMIN = uuid.uuid4()  # sale awaiting confirmation, with an unused Admin Override
UNUSED_OVERRIDE = uuid.uuid4()
UNUSED_ADMIN_OVERRIDE = uuid.uuid4()
USED_OVERRIDE = uuid.uuid4()

OLD_DATA = f"""
insert into plant (id, code, name, active) values ('{PLANT}', 'P1', 'Centrale 1', true);
insert into product (id, code, name) values ('{PRODUCT}', 'B25', 'Béton B25');
insert into app_user (id, username, full_name, password_hash, role, active, failed_logins) values
    ('{AGENT}', 'old_agent', 'Old Agent', 'x', 'commercial_agent', true, 0),
    ('{MANAGER}', 'old_manager', 'Old Manager', 'x', 'manager', true, 0),
    ('{ADMIN}', 'old_admin', 'Old Admin', 'x', 'admin', true, 0);
update role_ceiling set credit_limit_max = 500000 where role = 'manager';

insert into customer (id, kind, company_name, credit_limit, active) values
    ('{IN_CREDIT}', 'business', 'SARL Crédit', 0, true),
    ('{IN_DEBT}', 'business', 'SARL Dette', 200000, true);

insert into deposit (id, number, customer_id, method, amount, reference, bank, cashier_id, cashier_name, at) values
    ('{uuid.uuid4()}', 'RC-2026-000006', '{IN_CREDIT}', 'cash', 10000, null, null,
        '{AGENT}', 'Caissier', '2026-03-01 09:00+01'),
    ('{uuid.uuid4()}', 'RC-2026-000007', '{IN_CREDIT}', 'transfer', 40000, 'VIR-1', 'BNA',
        '{AGENT}', 'Caissier', '2026-03-02 09:00+01');
insert into doc_counter (series, plant_code, year, last_value) values ('RC', '', 2026, 5);

insert into account_entry (id, customer_id, at, kind, amount, label) values
    ('{uuid.uuid4()}', '{IN_CREDIT}', '2026-03-01 09:00+01', 'deposit', 10000, 'RC-2026-000006'),
    ('{uuid.uuid4()}', '{IN_CREDIT}', '2026-03-02 09:00+01', 'deposit', 40000, 'RC-2026-000007'),
    ('{uuid.uuid4()}', '{IN_DEBT}', '2026-03-03 09:00+01', 'order_charge', -150000, 'CMD-P1-2026-000003');

insert into concrete_order (id, number, plant_id, kind, customer_id, internal_recipient, destination, km,
        product_id, with_pump, collected, quantity_m3, total_ttc, status, created_by, created_by_name,
        created_at) values
    ('{WAITING}', 'CMD-P1-2026-000001', '{PLANT}', 'sale', '{IN_CREDIT}', null, 'Chantier', 5,
        '{PRODUCT}', false, true, 10, 95000.00, 'awaiting_confirmation', '{AGENT}', 'Old Agent',
        '2026-03-04 08:00+01'),
    ('{INTERNAL}', 'CMD-P1-2026-000002', '{PLANT}', 'internal', null, 'Atelier', 'Dépôt', 1,
        '{PRODUCT}', false, true, 3, null, 'awaiting_confirmation', '{AGENT}', 'Old Agent',
        '2026-03-04 08:30+01'),
    ('{OPEN}', 'CMD-P1-2026-000003', '{PLANT}', 'sale', '{IN_DEBT}', null, 'Chantier', 5,
        '{PRODUCT}', false, true, 15, 150000.00, 'open', '{AGENT}', 'Old Agent', '2026-03-03 08:00+01'),
    ('{WAITING_ADMIN}', 'CMD-P1-2026-000004', '{PLANT}', 'sale', '{IN_CREDIT}', null, 'Chantier', 5,
        '{PRODUCT}', false, true, 2, 19000.00, 'awaiting_confirmation', '{AGENT}', 'Old Agent',
        '2026-03-04 10:00+01');

insert into order_increase (id, order_id, quantity_m3, new_quantity_m3, amount_ttc, status, requested_by,
        requested_by_name, requested_at) values
    ('{INCREASE}', '{OPEN}', 2, 17, 20000.00, 'pending', '{AGENT}', 'Old Agent', '2026-03-05 08:00+01');

insert into override (id, order_id, customer_id, approved_by, approved_by_name, reason, balance_at_grant,
        created_at, used_at, debt_after) values
    ('{UNUSED_OVERRIDE}', '{WAITING}', '{IN_CREDIT}', '{MANAGER}', 'Old Manager', 'Client sérieux', 50000,
        '2026-03-04 09:00+01', null, null),
    ('{USED_OVERRIDE}', '{OPEN}', '{IN_DEBT}', '{MANAGER}', 'Old Manager', 'Chantier urgent', 0,
        '2026-03-03 08:30+01', '2026-03-03 09:00+01', 150000),
    ('{UNUSED_ADMIN_OVERRIDE}', '{WAITING_ADMIN}', '{IN_CREDIT}', '{ADMIN}', 'Old Admin', 'Accord direction', 50000,
        '2026-03-04 10:30+01', null, null);
"""

BALANCES = "select customer_id, sum(amount) from account_entry group by customer_id"


def _alembic(url: str) -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.attributes["database_url"] = url
    return cfg


@pytest.fixture(scope="module")
def migrated() -> Iterator[tuple[Engine, dict[uuid.UUID, Decimal]]]:
    """A database holding pre-refactor data, migrated to head; yields it and the balances before."""
    test_url = make_url(get_settings().test_database_url)
    url = test_url.set(database=f"{test_url.database.removesuffix('_test')}_migration_test")
    ensure_test_database(url.render_as_string(hide_password=False))
    rendered = url.render_as_string(hide_password=False)
    admin = create_engine(test_url, isolation_level="AUTOCOMMIT")
    eng = create_engine(rendered)
    try:
        with admin.connect() as conn:
            conn.execute(text(f'drop database if exists "{url.database}" with (force)'))
            conn.execute(text(f'create database "{url.database}"'))
        command.upgrade(_alembic(rendered), BEFORE_REFACTOR)
        with eng.begin() as conn:
            conn.exec_driver_sql(OLD_DATA)
            before = dict(conn.execute(text(BALANCES)).all())
        command.upgrade(_alembic(rendered), "head")
        yield eng, before
    finally:
        eng.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'drop database if exists "{url.database}" with (force)'))
        admin.dispose()


@pytest.fixture
def mdb(migrated) -> Iterator[Session]:
    eng, _ = migrated
    with eng.connect() as conn:
        outer = conn.begin()
        session = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
        try:
            yield session
        finally:
            session.close()
            outer.rollback()


def test_every_order_that_was_waiting_is_in_the_queue_with_its_full_total_left_to_pay(mdb):
    queue = client_as(mdb, Role.CASHIER).get("/api/cash-queue").json()
    rows = {(r["number"], r["increase_id"]): (r["total_ttc"], r["paid"], r["left_to_pay"]) for r in queue}
    assert rows == {
        ("CMD-P1-2026-000001", None): ("95000.00", "0.00", "95000.00"),
        ("CMD-P1-2026-000002", None): ("0.00", "0.00", "0.00"),  # Internal Order: no price
        ("CMD-P1-2026-000003", str(INCREASE)): ("20000.00", "0.00", "20000.00"),
        ("CMD-P1-2026-000004", None): ("19000.00", "0.00", "19000.00"),
    }


def test_customer_balances_are_identical_and_negative_ones_stay_as_debt(migrated, mdb):
    _, before = migrated
    assert before == {IN_CREDIT: 50000, IN_DEBT: -150000}
    c = client_as(mdb, Role.CASHIER)
    accounts = {cid: c.get(f"/api/customers/{cid}/account").json() for cid in before}
    assert {cid: (a["balance"], a["debt"]) for cid, a in accounts.items()} == {
        IN_CREDIT: ("50000.00", "0.00"),
        IN_DEBT: ("-150000.00", "150000.00"),
    }


def test_credit_limits_and_their_role_ceilings_are_gone(mdb):
    # A dropped column is only visible in the schema: no endpoint returns these fields any more.
    cols = mdb.execute(
        text(
            "select table_name, column_name from information_schema.columns where table_schema = 'public'"
            " and column_name in ('credit_limit', 'credit_limit_max')"
        )
    ).all()
    assert cols == []


def test_unused_manager_overrides_are_kept_in_history_as_expired(mdb):
    history = client_as(mdb, Role.ADMIN).get("/api/dashboard", params={"from": "2026-03-01", "to": "2026-03-31"})
    rows = {(o["order_number"], o["approved_by_name"], o["used"], o["expired"]) for o in history.json()["overrides"]}
    assert rows == {
        ("CMD-P1-2026-000001", "Old Manager", False, True),
        ("CMD-P1-2026-000003", "Old Manager", True, False),
        ("CMD-P1-2026-000004", "Old Admin", False, False),  # an Admin's Override stays valid
    }


def test_an_expired_override_no_longer_covers_its_order(mdb):
    preview = client_as(mdb, Role.CASHIER).get(f"/api/orders/{WAITING}/payment").json()
    assert (preview["override"], preview["covered"]) == (None, False)


def test_an_unused_admin_override_still_covers_its_order(mdb):
    preview = client_as(mdb, Role.CASHIER).get(f"/api/orders/{WAITING_ADMIN}/payment").json()
    assert preview["override"]["id"] == str(UNUSED_ADMIN_OVERRIDE)


def test_transfer_deposits_are_kept_as_account_top_ups(mdb):
    c = client_as(mdb, Role.ADMIN)
    deposits = [d for day in ("2026-03-01", "2026-03-02") for d in c.get("/api/deposits", params={"day": day}).json()]
    assert {(d["number"], d["method"], d["amount"]) for d in deposits} == {
        ("RC-2026-000006", "cash", "10000.00"),
        ("RC-2026-000007", "transfer", "40000.00"),
    }


def test_receipt_series_continues_from_the_highest_number_across_top_ups_and_order_payments(mdb, freezer):
    freezer.move_to("2026-11-26T09:00:00Z")
    c = client_as(mdb, Role.CASHIER)
    top_up = c.post("/api/deposits", json={"customer_id": str(IN_CREDIT), "method": "cash", "amount": "1000.00"})
    payment = c.post(f"/api/orders/{WAITING}/payments", json={"method": "cash", "amount": "5000.00"})
    assert (top_up.json()["number"], payment.json()["payment"]["number"]) == ("RC-2026-000008", "RC-2026-000009")


def test_downgrade_below_the_order_payment_model_is_refused_once_order_payments_exist(migrated):
    """Kept last: it commits an Order Payment to the shared migrated database, then removes it."""
    eng, _ = migrated
    url = eng.url.render_as_string(hide_password=False)
    payment = uuid.uuid4()
    with eng.begin() as conn:
        conn.execute(
            text(
                "insert into order_payment (id, number, order_id, order_number, customer_id, method, amount,"
                " charge_ttc, left_after, cashier_id, cashier_name, at) values (:id, 'RC-2026-000099', :o,"
                " 'CMD-P1-2026-000001', :c, 'cash', 100, 95000, 94900, :u, 'Caissier', now())"
            ),
            {"id": payment, "o": WAITING, "c": IN_CREDIT, "u": AGENT},
        )
    try:
        with pytest.raises(RuntimeError, match="cannot downgrade below 0022"):
            command.downgrade(_alembic(url), BEFORE_REFACTOR)
        with eng.connect() as conn:
            assert conn.execute(text("select version_num from alembic_version")).scalar() == "0030"
    finally:
        with eng.begin() as conn:
            conn.execute(text("delete from order_payment where id = :id"), {"id": payment})
