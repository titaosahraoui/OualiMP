"""Free-text input hygiene shared by modules: trimmed, empty -> None, no control characters."""

import re
from typing import Annotated

from pydantic import AfterValidator, StringConstraints

CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


def clean(value: str | None) -> str | None:
    """Empty -> None; control characters are refused (trimming is done by the type)."""
    if value is None or value == "":
        return None
    if CONTROL_CHARS.search(value):
        raise ValueError("control characters")
    return value


def optional_text(max_length: int):
    """`str | None`, stripped, at most `max_length`, empty -> None, control characters refused."""
    return Annotated[
        str | None, StringConstraints(strip_whitespace=True, max_length=max_length), AfterValidator(clean)
    ]


def required_text(min_length: int, max_length: int):
    """Stripped `str` of `min_length`..`max_length` characters without control characters."""
    return Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length),
        AfterValidator(clean),
    ]
