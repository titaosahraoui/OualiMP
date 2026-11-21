"""The gate: scan a Delivery Note, record its Gate Exit, list today's exits. The Withdrawal's rules
(status checks, Plant access, the lock) live in concrete; errors are concrete's."""

from datetime import date

from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, day_bounds_utc, now_utc
from oualimp.modules.concrete import Withdrawal, list_exited_between, lookup_delivery_note, record_gate_exit
from oualimp.modules.identity import CurrentUser


def record_exit(db: Session, number: str, actor: CurrentUser) -> Withdrawal:
    return record_gate_exit(db, number, actor)


def lookup(db: Session, number: str, actor: CurrentUser) -> Withdrawal:
    return lookup_delivery_note(db, number, actor)


def list_today_exits(db: Session, actor: CurrentUser, day: date | None = None) -> list[Withdrawal]:
    if day is None:
        day = algiers_day(now_utc())
    start, end = day_bounds_utc(day)
    return list_exited_between(db, actor, start=start, end=end)
