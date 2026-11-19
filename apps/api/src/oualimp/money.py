"""Money in and out of the API: decimal strings with exactly two places, never floats."""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Annotated, Any

from pydantic import BeforeValidator, Field, PlainSerializer

MAX_AMOUNT = Decimal("999999999999.99")  # numeric(14,2)
MAX_QUANTITY = Decimal("9999.99")  # numeric(8,2) cubic metres
CENTS = Decimal("0.01")


def to_str(value: Decimal) -> str:
    """Two decimals, and never '-0.00' (`+ 0` turns a signed zero into 0)."""
    return f"{value.quantize(CENTS) + 0:.2f}"


def round_cents(value: Decimal) -> Decimal:
    """Round half up to 2 places; `+ 0` turns a signed zero into 0."""
    return value.quantize(CENTS, rounding=ROUND_HALF_UP) + 0


def _at_most_two_places(value: Any) -> Any:
    """Refuse input written with more than 2 fractional digits, even '150.000'.

    Such a value is usually a thousands separator typed by mistake; accepting it would silently
    store 150 for 150 000. Runs on the raw input, before Decimal normalisation drops zeros.
    """
    if isinstance(value, (str, Decimal)):
        try:
            exponent = Decimal(value).as_tuple().exponent
        except InvalidOperation:
            return value  # pydantic reports it
        if isinstance(exponent, int) and exponent < -2:
            raise ValueError("at most 2 decimal places")
    return value


_as_string = PlainSerializer(to_str, return_type=str)
_input = BeforeValidator(_at_most_two_places)

Money = Annotated[Decimal, Field(ge=0, le=MAX_AMOUNT, decimal_places=2), _input, _as_string]
PositiveMoney = Annotated[Decimal, Field(gt=0, le=MAX_AMOUNT, decimal_places=2), _input, _as_string]
SignedMoney = Annotated[Decimal, Field(ge=-MAX_AMOUNT, le=MAX_AMOUNT, decimal_places=2), _input, _as_string]
Percent = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2), _input, _as_string]
Quantity = Annotated[Decimal, Field(gt=0, le=MAX_QUANTITY, decimal_places=2), _input, _as_string]
NonNegativeQuantity = Annotated[Decimal, Field(ge=0, le=MAX_QUANTITY, decimal_places=2), _input, _as_string]
"""Cubic metres: a 2-decimal string, > 0 and <= 9999.99."""
