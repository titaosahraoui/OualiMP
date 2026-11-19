from datetime import UTC, date, datetime

from oualimp.clock import algiers_day, day_bounds_utc, now_utc


def test_algiers_day_crosses_midnight_before_utc():
    assert algiers_day(datetime(2026, 12, 31, 23, 30, tzinfo=UTC)) == date(2027, 1, 1)


def test_day_bounds_are_algiers_midnights():
    assert day_bounds_utc(date(2026, 11, 18)) == (
        datetime(2026, 11, 17, 23, 0, tzinfo=UTC),
        datetime(2026, 11, 18, 23, 0, tzinfo=UTC),
    )


def test_now_utc_follows_frozen_time(freezer):
    freezer.move_to("2026-03-04 05:06:07")
    assert now_utc() == datetime(2026, 3, 4, 5, 6, 7, tzinfo=UTC)
