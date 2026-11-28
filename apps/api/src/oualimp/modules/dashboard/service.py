"""Admin dashboard: read-only aggregates over the other modules' tables. Never writes, never audits.

Period figures cover Africa/Algiers days `start`..`end` (inclusive); debt and pending counts are as of now."""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import String, case, cast, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import ColumnElement

from oualimp.modules.accounts import AccountEntry, EntryKind
from oualimp.modules.cashdesk import CashClosing, Deposit, DepositMethod, OrderPayment, OrderPaymentMethod, Override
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
    DebtRow,
    OverrideRow,
    PlantRow,
)
from oualimp.modules.dashboard.queries import ZERO, period_bounds, sql_algiers_day, sum_or_zero
from oualimp.modules.identity import Plant

DEBTS_MAX = 20
OVERRIDES_MAX = 50
IN_USE_METHODS = (DepositMethod.CASH, DepositMethod.CHEQUE)


def _customer_name() -> ColumnElement[str]:
    return case((Customer.kind == CustomerKind.BUSINESS, Customer.company_name), else_=Customer.name)


def dashboard_for(db: Session, start: date, end: date) -> DashboardOut:
    lo, hi = period_bounds(start, end)

    # Delivered: exited Withdrawals by exit time (paper ones included; Adjustments not subtracted).
    exited = (Withdrawal.status == WithdrawalStatus.EXITED, Withdrawal.exited_at >= lo, Withdrawal.exited_at < hi)
    w_plant = {
        pid: (m3, n)
        for pid, m3, n in db.execute(
            select(Withdrawal.plant_id, sum_or_zero(Withdrawal.quantity_m3), func.count(Withdrawal.id))
            .where(*exited)
            .group_by(Withdrawal.plant_id)
        )
    }
    w_day = {
        d: (m3, n)
        for d, m3, n in db.execute(
            select(
                sql_algiers_day(Withdrawal.exited_at), sum_or_zero(Withdrawal.quantity_m3), func.count(Withdrawal.id)
            )
            .where(*exited)
            .group_by(sql_algiers_day(Withdrawal.exited_at))
        )
    }

    # Sales: order charges (initial confirmations and increases) are negative entries.
    charges = (AccountEntry.kind == EntryKind.ORDER_CHARGE, AccountEntry.at >= lo, AccountEntry.at < hi)
    sales_day = dict(
        db.execute(
            select(sql_algiers_day(AccountEntry.at), -sum_or_zero(AccountEntry.amount))
            .where(*charges)
            .group_by(sql_algiers_day(AccountEntry.at))
        ).all()
    )
    sales_plant = dict(
        db.execute(
            select(Order.plant_id, -sum_or_zero(AccountEntry.amount))
            .join(Order, (AccountEntry.ref_type == "order") & (AccountEntry.ref_id == Order.id))
            .where(*charges)
            .group_by(Order.plant_id)
        ).all()
    )
    credits_ttc = db.scalar(
        select(sum_or_zero(AccountEntry.amount)).where(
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

    # Money received at the desk: live (not cancelled) Account Top-ups and cash/cheque Order Payments
    # (ADR 0004), by method and by day. Account Debit and Internal payments move no money. No Plant.
    received = (
        select(cast(Deposit.method, String).label("method"), Deposit.amount.label("amount"), Deposit.at.label("at"))
        .where(Deposit.cancelled_at.is_(None), Deposit.at >= lo, Deposit.at < hi)
        .union_all(
            select(cast(OrderPayment.method, String), OrderPayment.amount, OrderPayment.at).where(
                OrderPayment.cancelled_at.is_(None),
                OrderPayment.method.in_([OrderPaymentMethod.CASH, OrderPaymentMethod.CHEQUE]),
                OrderPayment.at >= lo,
                OrderPayment.at < hi,
            )
        )
        .subquery()
    )
    by_method = {
        DepositMethod(m): (n, amount)
        for m, n, amount in db.execute(
            select(received.c.method, func.count(), sum_or_zero(received.c.amount)).group_by(received.c.method)
        )
    }
    dep_day = {
        d: (total, cash)
        for d, total, cash in db.execute(
            select(
                sql_algiers_day(received.c.at),
                sum_or_zero(received.c.amount),
                sum_or_zero(case((received.c.method == DepositMethod.CASH.value, received.c.amount), else_=ZERO)),
            ).group_by(sql_algiers_day(received.c.at))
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

    # Cash and cheque are the only methods the desk takes now (ADR 0004): always listed. Transfer, card and
    # bank deposit survive only in history, so they appear only for a period that holds some.
    methods = [
        MethodRow(method=m, count=by_method.get(m, (0, ZERO))[0], amount=by_method.get(m, (0, ZERO))[1])
        for m in DepositMethod
        if m in IN_USE_METHODS or m in by_method
    ]

    total_debt, customers_in_debt, largest_debts = _debt(db)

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
            # A used Override records the Debt it left (0 or more); a voided or expired one has none.
            used=o.debt_after is not None,
            expired=o.expired_at is not None,
            voided=o.used_at is not None and o.debt_after is None and o.expired_at is None,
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
        largest_debts=largest_debts,
        awaiting_payment=db.scalar(
            select(func.count(Order.id)).where(
                Order.kind == OrderKind.SALE, Order.status == OrderStatus.AWAITING_PAYMENT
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


def _debt(db: Session) -> tuple[Decimal, int, list[DebtRow]]:
    """Debt as of now: −balance of every Customer whose balance is negative."""
    balances = (
        select(AccountEntry.customer_id.label("customer_id"), func.sum(AccountEntry.amount).label("balance"))
        .group_by(AccountEntry.customer_id)
        .subquery()
    )
    in_debt = balances.c.balance < 0
    total, count = db.execute(select(-sum_or_zero(balances.c.balance), func.count()).where(in_debt)).one()
    rows = db.execute(
        select(Customer.id, _customer_name(), -balances.c.balance)
        .join(balances, balances.c.customer_id == Customer.id)
        .where(in_debt)
        .order_by(balances.c.balance.asc(), Customer.id)
        .limit(DEBTS_MAX)
    ).all()
    debts = [DebtRow(customer_id=cid, name=name or "", debt=debt) for cid, name, debt in rows]
    return total or ZERO, count, debts
