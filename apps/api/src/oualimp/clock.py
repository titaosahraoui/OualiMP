"""The one place code asks for "now" and for the Algiers calendar day."""

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

ALGIERS = ZoneInfo("Africa/Algiers")


def now_utc() -> datetime:
    return datetime.now(UTC)


def algiers_day(at: datetime) -> date:
    """Calendar day in Africa/Algiers of a timezone-aware instant."""
    return at.astimezone(ALGIERS).date()


def day_bounds_utc(day: date) -> tuple[datetime, datetime]:
    """Half-open [start, end) in UTC covering one Algiers calendar day."""
    start = datetime.combine(day, time.min, tzinfo=ALGIERS)
    end = datetime.combine(date.fromordinal(day.toordinal() + 1), time.min, tzinfo=ALGIERS)
    return start.astimezone(UTC), end.astimezone(UTC)
