"""Query helpers shared by the dashboard's services (the Admin dashboard and the fleet figures).
Internal to the dashboard module: not part of its package interface."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, cast, func, literal_column
from sqlalchemy.sql import ColumnElement

from oualimp.clock import day_bounds_utc
from oualimp.errors import DomainError

ZERO = Decimal("0.00")
MAX_DAYS = 366

ALGIERS = literal_column("'Africa/Algiers'")  # a literal, not a bound parameter: GROUP BY must see the same expression


class DashboardError(DomainError):
    """Every dashboard code is a bad request: none is declared, so all answer 422."""


def sql_algiers_day(ts: ColumnElement[datetime]) -> ColumnElement[date]:
    """The Africa/Algiers calendar day of a timestamp column, in SQL."""
    return cast(func.timezone(ALGIERS, ts), Date)


def sum_or_zero(col) -> ColumnElement[Decimal]:
    """SUM(col), 0.00 when there are no rows."""
    return func.coalesce(func.sum(col), ZERO)


def period_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    """UTC bounds [lo, hi) of the Algiers days start..end (inclusive); DashboardError if the range is bad."""
    if end < start:
        raise DashboardError("range_invalid")
    if (end - start).days + 1 > MAX_DAYS:
        raise DashboardError("range_too_long")
    return day_bounds_utc(start)[0], day_bounds_utc(end)[1]
