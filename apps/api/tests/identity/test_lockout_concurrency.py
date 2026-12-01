"""Lockout must hold under parallel guesses. Uses real committed sessions: the savepoint
fixture would serialise everything on one connection and hide the race."""

import threading

import pytest
from conftest import DEFAULT_PASSWORD
from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from oualimp.modules.identity import Role, User, hash_password
from oualimp.modules.identity.service import authenticate

ATTEMPTS = 12


@pytest.fixture
def racer(engine):
    with Session(engine) as s:
        s.execute(delete(User).where(User.username == "racer"))
        s.add(User(username="racer", full_name="R", password_hash=hash_password(DEFAULT_PASSWORD), role=Role.CASHIER))
        s.commit()
    yield
    with Session(engine) as s:
        s.execute(delete(User).where(User.username == "racer"))
        s.commit()


def test_parallel_wrong_passwords_still_lock_the_account(engine, racer):
    barrier = threading.Barrier(ATTEMPTS)
    statuses: list[int] = []

    def guess() -> None:
        with Session(engine) as s:
            barrier.wait()
            try:
                authenticate(s, "racer", "wrong-password")
            except HTTPException as e:
                statuses.append(e.status_code)
            finally:
                s.rollback()

    threads = [threading.Thread(target=guess) for _ in range(ATTEMPTS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    with Session(engine) as s:
        user = s.scalar(select(User).where(User.username == "racer"))
        assert user.locked_until is not None
    assert statuses.count(401) == 5
    assert statuses.count(423) == ATTEMPTS - 5
