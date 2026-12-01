"""Keyset (cursor) pagination shared by the growing lists.

A list orders its rows by a fixed tuple of key columns that is unique per row (e.g. `(created_at,
number)`), fetches `limit + 1` rows after the cursor, and hands back the last row's keys as an opaque
cursor for the next page. Clients pass the cursor back unchanged; one that does not decode answers
422 `invalid_cursor`. No total count: lists that keep growing stay cheap at any depth.

The one exception is the audit Journal, browsed by numbered page with a total (`audit.list_events`)."""

import base64
import binascii
import json
import uuid
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel
from sqlalchemy import ColumnElement, Select, tuple_

from oualimp.errors import DomainError

T = TypeVar("T")

DEFAULT_LIMIT = 50
MAX_LIMIT = 200


class PaginationError(DomainError):
    STATUS = {"invalid_cursor": 422}


class Page(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None


def encode_cursor(values: Sequence[Any]) -> str:
    plain = [v.isoformat() if isinstance(v, datetime) else str(v) if isinstance(v, uuid.UUID) else v for v in values]
    return base64.urlsafe_b64encode(json.dumps(plain, separators=(",", ":")).encode()).decode().rstrip("=")


def decode_cursor(cursor: str, keys: Sequence[ColumnElement]) -> list[Any]:
    try:
        raw = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        if not isinstance(raw, list) or len(raw) != len(keys):
            raise ValueError
        values = []
        for value, key in zip(raw, keys, strict=True):
            expected = key.type.python_type
            if expected is datetime and isinstance(value, str) and (at := datetime.fromisoformat(value)).tzinfo:
                values.append(at)
            elif expected is int and isinstance(value, int) and not isinstance(value, bool) and abs(value) < 2**63:
                values.append(value)
            elif expected is str and isinstance(value, str):
                values.append(value)
            elif expected is uuid.UUID and isinstance(value, str):
                values.append(uuid.UUID(value))
            else:
                raise ValueError
        return values
    except (ValueError, TypeError, binascii.Error, UnicodeDecodeError) as e:
        raise PaginationError("invalid_cursor") from e


def paginate(
    fetch: Callable[[Select], Iterable[T]],
    stmt: Select,
    keys: Sequence[ColumnElement],
    *,
    cursor: str | None,
    limit: int,
    descending: bool,
) -> tuple[list[T], str | None]:
    """One page of `stmt` ordered by `keys` (all in one direction) after `cursor`, and the cursor for the
    next page, if any. `fetch` runs the statement (e.g. `db.scalars`); each row it yields must expose
    the keys as attributes."""
    if cursor is not None:
        row, mark = tuple_(*keys), tuple_(*decode_cursor(cursor, keys))
        stmt = stmt.where(row < mark if descending else row > mark)
    stmt = stmt.order_by(*(k.desc() if descending else k.asc() for k in keys)).limit(limit + 1)
    rows = list(fetch(stmt))
    page = rows[:limit]
    if len(rows) <= limit:
        return page, None
    return page, encode_cursor([getattr(page[-1], k.key) for k in keys])
