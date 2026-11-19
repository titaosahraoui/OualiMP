import re
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from oualimp.clock import algiers_day

_SERIES = re.compile(r"[A-Z]{1,8}")
_PLANT = re.compile(r"[A-Z0-9]{1,6}")

_NEXT = text(
    "insert into doc_counter (series, plant_code, year, last_value) "
    "values (:series, :plant_code, :year, 1) "
    "on conflict (series, plant_code, year) do update set last_value = doc_counter.last_value + 1 "
    "returning last_value"
)


def next_number(db: Session, series: str, *, at: datetime, plant_code: str = "") -> str:
    """Next gapless number of a series for the Algiers year of `at`.

    One statement: the row lock lasts until the caller's transaction ends, so a rolled-back
    number is reused and concurrent callers are serialised. Never commits."""
    if not _SERIES.fullmatch(series):
        raise ValueError(f"invalid series {series!r}")
    if plant_code and not _PLANT.fullmatch(plant_code):
        raise ValueError(f"invalid plant code {plant_code!r}")
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("`at` must be timezone-aware")
    year = algiers_day(at).year
    n = db.execute(_NEXT, {"series": series, "plant_code": plant_code, "year": year}).scalar_one()
    prefix = f"{series}-{plant_code}-{year}" if plant_code else f"{series}-{year}"
    return f"{prefix}-{n:06d}"
