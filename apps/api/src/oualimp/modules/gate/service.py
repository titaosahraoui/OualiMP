from datetime import date

from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, day_bounds_utc, now_utc
from oualimp.modules.concrete import (
    Withdrawal,
    WithdrawalStatus,
    find_by_number,
    list_exited_between,
    lock_withdrawal_by_number,
    mark_exited,
)
from oualimp.modules.identity import CurrentUser, ensure_plant_access


class GateError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def record_exit(db: Session, number: str, actor: CurrentUser) -> Withdrawal:
    norm_number = number.strip().upper()
    w = lock_withdrawal_by_number(db, norm_number)
    if w is None:
        raise GateError("withdrawal_not_found")
    ensure_plant_access(actor, w.plant_id)
    if w.status == WithdrawalStatus.EXITED:
        raise GateError("already_exited")
    if w.status == WithdrawalStatus.CANCELLED:
        raise GateError("withdrawal_cancelled")
    mark_exited(db, w, actor)
    return w


def lookup(db: Session, number: str, actor: CurrentUser) -> Withdrawal:
    norm_number = number.strip().upper()
    w = find_by_number(db, norm_number)
    if w is None:
        raise GateError("withdrawal_not_found")
    ensure_plant_access(actor, w.plant_id)
    return w


def list_today_exits(db: Session, actor: CurrentUser, day: date | None = None) -> list[Withdrawal]:
    if day is None:
        day = algiers_day(now_utc())
    start, end = day_bounds_utc(day)
    return list_exited_between(db, actor, start=start, end=end)
