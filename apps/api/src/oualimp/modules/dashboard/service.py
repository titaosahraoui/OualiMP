"""Admin dashboard: read-only aggregates over the other modules' tables. Never writes, never audits.

Period figures cover Africa/Algiers days `start`..`end` (inclusive); debt and pending counts are as of now."""

from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import Date, case, cast, func, literal_column, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import ColumnElement

from oualimp.clock import day_bounds_utc
from oualimp.modules.accounts import AccountEntry, EntryKind
from oualimp.modules.cashdesk import CashClosing, Deposit, DepositMethod, Override
from oualimp.modules.concrete import (
    IncreaseStatus,
    Order,
    OrderIncrease,
    OrderKind,
    OrderStatus,
    Withdrawal,
    WithdrawalStatus,
)
from oualimp.modules.customers import Customer, CustomerKind
from oualimp.modules.dashboard.schemas import (
    ClosingRow,
    DashboardOut,
    DayRow,
    MethodRow,
    OverLimitRow,
    OverrideRow,
    PlantRow,
)
from oualimp.modules.identity import Plant

ZERO = Decimal("0.00")
MAX_DAYS = 366
OVER_LIMIT_MAX = 20
OVERRIDES_MAX = 50


class DashboardError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


_ALGIERS = literal_column("'Africa/Algiers'")  # a literal, not a bound parameter: GROUP BY must see the same expression


def _algiers_day(ts: ColumnElement[datetime]) -> ColumnElement[date]:
    return cast(func.timezone(_ALGIERS, ts), Date)


def _sum(col) -> ColumnElement[Decimal]:
    return func.coalesce(func.sum(col), ZERO)


def _customer_name() -> ColumnElement[str]:
    return case((Customer.kind == CustomerKind.BUSINESS, Customer.company_name), else_=Customer.name)


def period_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    """UTC bounds [lo, hi) of the Algiers days start..end (inclusive); DashboardError if the range is bad."""
    if end < start:
        raise DashboardError("range_invalid")
    if (end - start).days + 1 > MAX_DAYS:
        raise DashboardError("range_too_long")
    return day_bounds_utc(start)[0], day_bounds_utc(end)[1]


def dashboard_for(db: Session, start: date, end: date) -> DashboardOut:
    lo, hi = period_bounds(start, end)

    # Delivered: exited Withdrawals by exit time (paper ones included; Adjustments not subtracted).
    exited = (Withdrawal.status == WithdrawalStatus.EXITED, Withdrawal.exited_at >= lo, Withdrawal.exited_at < hi)
    w_plant = {
        pid: (m3, n)
        for pid, m3, n in db.execute(
            select(Withdrawal.plant_id, _sum(Withdrawal.quantity_m3), func.count(Withdrawal.id))
            .where(*exited)
            .group_by(Withdrawal.plant_id)
        )
    }
    w_day = {
        d: (m3, n)
        for d, m3, n in db.execute(
            select(_algiers_day(Withdrawal.exited_at), _sum(Withdrawal.quantity_m3), func.count(Withdrawal.id))
            .where(*exited)
            .group_by(_algiers_day(Withdrawal.exited_at))
        )
    }

    # Sales: order charges (initial confirmations and increases) are negative entries.
    charges = (AccountEntry.kind == EntryKind.ORDER_CHARGE, AccountEntry.at >= lo, AccountEntry.at < hi)
    sales_day = dict(
        db.execute(
            select(_algiers_day(AccountEntry.at), -_sum(AccountEntry.amount))
            .where(*charges)
            .group_by(_algiers_day(AccountEntry.at))
        ).all()
    )
    sales_plant = dict(
        db.execute(
            select(Order.plant_id, -_sum(AccountEntry.amount))
            .join(Order, (AccountEntry.ref_type == "order") & (AccountEntry.ref_id == Order.id))
            .where(*charges)
            .group_by(Order.plant_id)
        ).all()
    )
    credits_ttc = db.scalar(
        select(_sum(AccountEntry.amount)).where(
            AccountEntry.kind.in_((EntryKind.ORDER_CREDIT, EntryKind.ADJUSTMENT)),
            AccountEntry.at >= lo,
            AccountEntry.at < hi,
        )
    )

    confirmed_plant = dict(
        db.execute(
            select(Order.plant_id, func.count(Order.id))
            .where(Order.confirmed_at >= lo, Order.confirmed_at < hi)
            .group_by(Order.plant_id)
        ).all()
    )

    # Deposits: live (not cancelled) ones, by method and by day. Deposits have no Plant.
    live = (Deposit.cancelled_at.is_(None), Deposit.at >= lo, Deposit.at < hi)
    by_method = {
        m: (n, amount)
        for m, n, amount in db.execute(
            select(Deposit.method, func.count(Deposit.id), _sum(Deposit.amount)).where(*live).group_by(Deposit.method)
        )
    }
    dep_day = {
        d: (total, cash)
        for d, total, cash in db.execute(
            select(
                _algiers_day(Deposit.at),
                _sum(Deposit.amount),
                _sum(case((Deposit.method == DepositMethod.CASH, Deposit.amount), else_=ZERO)),
            )
            .where(*live)
            .group_by(_algiers_day(Deposit.at))
        )
    }

    active_or_busy = set(w_plant) | set(sales_plant) | set(confirmed_plant)
    plants = [
        PlantRow(
            plant_id=p.id,
            code=p.code,
            name=p.name,
            delivered_m3=w_plant.get(p.id, (ZERO, 0))[0],
            loads=w_plant.get(p.id, (ZERO, 0))[1],
            orders_confirmed=confirmed_plant.get(p.id, 0),
            sales_ttc=sales_plant.get(p.id, ZERO),
        )
        for p in db.scalars(select(Plant).order_by(Plant.code))
        if p.active or p.id in active_or_busy
    ]

    days: list[DayRow] = []
    d = start
    while d <= end:
        m3, n = w_day.get(d, (ZERO, 0))
        total, cash = dep_day.get(d, (ZERO, ZERO))
        days.append(
            DayRow(
                day=d,
                delivered_m3=m3,
                loads=n,
                sales_ttc=sales_day.get(d, ZERO),
                deposits_total=total,
                cash_collected=cash,
            )
        )
        d += timedelta(days=1)

    methods = [
        MethodRow(method=m, count=by_method.get(m, (0, ZERO))[0], amount=by_method.get(m, (0, ZERO))[1])
        for m in DepositMethod
    ]

    total_debt, customers_in_debt, over_limit, over_limit_count = _debt(db)

    closings = [
        ClosingRow(day=c.day, cashier_name=c.cashier_name, difference=c.difference)
        for c in db.scalars(
            select(CashClosing)
            .where(CashClosing.day >= start, CashClosing.day <= end, CashClosing.difference != 0)
            .order_by(CashClosing.day, CashClosing.cashier_name)
        )
    ]

    overrides = [
        OverrideRow(
            order_id=o.order_id,
            order_number=number,
            customer_name=name or "",
            approved_by_name=o.approved_by_name,
            reason=o.reason,
            created_at=o.created_at,
            used=o.used_at is not None,
        )
        for o, number, name in db.execute(
            select(Override, Order.number, _customer_name())
            .join(Order, Order.id == Override.order_id)
            .join(Customer, Customer.id == Override.customer_id)
            .where(Override.created_at >= lo, Override.created_at < hi)
            .order_by(Override.created_at.desc())
            .limit(OVERRIDES_MAX)
        )
    ]

    return DashboardOut(
        from_day=start,
        to_day=end,
        delivered_m3=sum((v[0] for v in w_plant.values()), ZERO),
        loads=sum(v[1] for v in w_plant.values()),
        sales_ttc=sum(sales_day.values(), ZERO),
        credits_ttc=credits_ttc or ZERO,
        deposits_total=sum((v[1] for v in by_method.values()), ZERO),
        cash_collected=by_method.get(DepositMethod.CASH, (0, ZERO))[1],
        deposits_by_method=methods,
        plants=plants,
        total_debt=total_debt,
        customers_in_debt=customers_in_debt,
        over_limit=over_limit,
        over_limit_count=over_limit_count,
        awaiting_confirmation=db.scalar(
            select(func.count(Order.id)).where(
                Order.kind == OrderKind.SALE, Order.status == OrderStatus.AWAITING_CONFIRMATION
            )
        ),
        pending_increases=db.scalar(
            select(func.count(OrderIncrease.id)).where(OrderIncrease.status == IncreaseStatus.PENDING)
        ),
        unexited_withdrawals=db.scalar(
            select(func.count(Withdrawal.id)).where(Withdrawal.status == WithdrawalStatus.CREATED)
        ),
        closing_differences=closings,
        overrides=overrides,
        days=days,
    )


def _debt(db: Session) -> tuple[Decimal, int, list[OverLimitRow], int]:
    """Debt as of now: −balance of every Customer whose balance is negative."""
    balances = (
        select(AccountEntry.customer_id.label("customer_id"), func.sum(AccountEntry.amount).label("balance"))
        .group_by(AccountEntry.customer_id)
        .subquery()
    )
    in_debt = balances.c.balance < 0
    total, count = db.execute(select(-_sum(balances.c.balance), func.count()).where(in_debt)).one()
    over_limit = (in_debt, -balances.c.balance > Customer.credit_limit)
    over_count = db.scalar(
        select(func.count())
        .select_from(Customer)
        .join(balances, balances.c.customer_id == Customer.id)
        .where(*over_limit)
    )
    rows = db.execute(
        select(Customer.id, _customer_name(), -balances.c.balance, Customer.credit_limit)
        .join(balances, balances.c.customer_id == Customer.id)
        .where(*over_limit)
        .order_by(balances.c.balance.asc(), Customer.id)
        .limit(OVER_LIMIT_MAX)
    ).all()
    over = [
        OverLimitRow(customer_id=cid, name=name or "", debt=debt, credit_limit=limit) for cid, name, debt, limit in rows
    ]
    return total or ZERO, count, over, over_count
