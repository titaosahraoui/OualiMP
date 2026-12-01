"""The gate: scan a Delivery Note, record its Gate Exit, list today's exits and total them. The Withdrawal's rules
(status checks, Plant access, the lock) live in concrete; errors are concrete's."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, day_bounds_utc, now_utc
from oualimp.modules.concrete import (
    Withdrawal,
    exited_totals_between,
    list_exited_between,
    lookup_delivery_note,
    record_gate_exit,
)
from oualimp.modules.identity import CurrentUser


def record_exit(db: Session, number: str, actor: CurrentUser) -> Withdrawal:
    return record_gate_exit(db, number, actor)


def lookup(db: Session, number: str, actor: CurrentUser) -> Withdrawal:
    return lookup_delivery_note(db, number, actor)


def _day_bounds(day: date | None) -> tuple[datetime, datetime]:
    return day_bounds_utc(algiers_day(now_utc()) if day is None else day)


def list_today_exits(
    db: Session, actor: CurrentUser, day: date | None = None, *, limit: int, cursor: str | None = None
) -> tuple[list[Withdrawal], str | None]:
    """A page of the day's Gate Exits (today in Algiers by default), latest first, and the next cursor."""
    start, end = _day_bounds(day)
    return list_exited_between(db, actor, start=start, end=end, limit=limit, cursor=cursor)


def day_totals(db: Session, actor: CurrentUser, day: date | None = None) -> tuple[int, Decimal]:
    """How many Delivery Notes went out on the day (today in Algiers by default), and their volume."""
    start, end = _day_bounds(day)
    return exited_totals_between(db, actor, start=start, end=end)
