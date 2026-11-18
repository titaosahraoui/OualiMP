"""Money in and out of the API: decimal strings with exactly two places, never floats."""

from decimal import Decimal
from typing import Annotated

from pydantic import Field, PlainSerializer

MAX_AMOUNT = Decimal("999999999999.99")  # numeric(14,2)
CENTS = Decimal("0.01")


def to_str(value: Decimal) -> str:
    """Two decimals, and never '-0.00' (`+ 0` turns a signed zero into 0)."""
    return f"{value.quantize(CENTS) + 0:.2f}"


_as_string = PlainSerializer(to_str, return_type=str)

Money = Annotated[Decimal, Field(ge=0, le=MAX_AMOUNT, decimal_places=2), _as_string]
PositiveMoney = Annotated[Decimal, Field(gt=0, le=MAX_AMOUNT, decimal_places=2), _as_string]
SignedMoney = Annotated[Decimal, Field(ge=-MAX_AMOUNT, le=MAX_AMOUNT, decimal_places=2), _as_string]
