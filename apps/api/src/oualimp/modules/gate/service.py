from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, day_bounds_utc, now_utc
from oualimp.modules.concrete import (
    Withdrawal,
    WithdrawalStatus,
    find_by_number,
    lock_withdrawal_by_number,
    mark_exited,
)
from oualimp.modules.identity import CurrentUser, Role, ensure_plant_access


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
    stmt = select(Withdrawal).where(
        Withdrawal.status == WithdrawalStatus.EXITED,
        Withdrawal.exited_at >= start,
        Withdrawal.exited_at < end,
    )
    if actor.role is not Role.ADMIN:
        stmt = stmt.where(Withdrawal.plant_id.in_(actor.plant_ids))
    stmt = stmt.order_by(Withdrawal.exited_at.desc())
    return list(db.scalars(stmt))
