from datetime import UTC, datetime

import pytest

from oualimp.modules.numbering import next_number


def test_numbers_are_consecutive_per_series_and_year(db):
    at = datetime(2026, 5, 1, 10, tzinfo=UTC)
    assert [next_number(db, "RC", at=at) for _ in range(2)] == ["RC-2026-000001", "RC-2026-000002"]
    assert next_number(db, "RC", at=datetime(2027, 1, 2, tzinfo=UTC)) == "RC-2027-000001"


def test_plant_series_are_independent(db):
    at = datetime(2026, 5, 1, tzinfo=UTC)
    assert next_number(db, "BL", at=at, plant_code="P1") == "BL-P1-2026-000001"
    assert next_number(db, "BL", at=at, plant_code="P2") == "BL-P2-2026-000001"


def test_year_follows_algiers_time(db):
    assert next_number(db, "RC", at=datetime(2026, 12, 31, 23, 30, tzinfo=UTC)) == "RC-2027-000001"


def test_rolled_back_number_is_reused(db):
    at = datetime(2026, 5, 1, tzinfo=UTC)
    next_number(db, "RC", at=at)
    sp = db.begin_nested()
    next_number(db, "RC", at=at)
    sp.rollback()
    assert next_number(db, "RC", at=at) == "RC-2026-000002"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"series": "rc"},
        {"series": ""},
        {"series": "TOOLONGXX"},
        {"series": "RC", "plant_code": "p1"},
        {"series": "RC", "plant_code": "TOOLONG"},
        {"series": "RC", "at": datetime(2026, 5, 1)},
    ],
)
def test_invalid_input_is_refused(db, kwargs):
    args = {"at": datetime(2026, 5, 1, tzinfo=UTC), **kwargs}
    with pytest.raises(ValueError):
        next_number(db, **args)
