from contextlib import nullcontext

from sqlalchemy import func, select

from oualimp.cli import main
from oualimp.modules.audit import verify_chain
from oualimp.modules.cashdesk import CashClosing, Deposit, Override
from oualimp.modules.concrete import Adjustment, Order, OrderIncrease, OrderStatus, Withdrawal, WithdrawalStatus
from oualimp.modules.fleet import Driver, Vehicle
from oualimp.modules.identity import Role, User


def run(db, *args: str) -> int:
    return main(list(args), session_factory=lambda: nullcontext(db))


def count(db, model, *where) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where))


def test_seed_creates_every_kind_of_record(db, capsys):
    assert run(db, "seed") == 0
    assert "Seed done" in capsys.readouterr().out

    assert {u.role for u in db.scalars(select(User))} == set(Role)
    assert count(db, Vehicle) >= 9 and count(db, Driver) >= 5
    statuses = set(db.scalars(select(Order.status).distinct()))
    assert statuses == set(OrderStatus)
    assert set(db.scalars(select(Withdrawal.status).distinct())) == set(WithdrawalStatus)
    assert count(db, Withdrawal, Withdrawal.paper.is_(True)) == 1
    assert count(db, Deposit, Deposit.cancelled_at.is_not(None)) == 1
    assert count(db, CashClosing) == 1
    assert count(db, Override) == 2
    assert count(db, Adjustment) == 2
    assert set(db.scalars(select(OrderIncrease.status).distinct())) == {"pending", "confirmed", "cancelled"}
    assert verify_chain(db) is None


def test_seed_refuses_a_second_run(db, capsys):
    assert run(db, "seed") == 0
    assert run(db, "seed") == 1
    assert "already seeded" in capsys.readouterr().err
