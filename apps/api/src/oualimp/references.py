"""Which rows other records still point at, so a row is hard-deleted only while nothing refers to it.

A reference is any column that holds another table's id: a foreign key, or a column kept without one
on purpose (actor snapshots, `created_by`, ...) and tagged `info={"refers_to": "<table>"}` by the
module that owns it. Foreign keys with ON DELETE CASCADE are not references: they point at data that
belongs to the row (a user's sessions) and goes with it.

The schema is read from `Base.metadata`, so a module adding a reference needs no change here, and
lower modules (identity, fleet) learn about higher ones (concrete, cashdesk) without importing them.
"""

import uuid
from collections.abc import Collection

from sqlalchemy import Column, select, union
from sqlalchemy.orm import Session

from oualimp.db import Base

REFERS_TO = "refers_to"
USERS = "app_user"


def refers_to(table: str) -> dict[str, str]:
    """`info` for a column that holds `table`'s id without a foreign key: `mapped_column(info=refers_to(USERS))`."""
    return {REFERS_TO: table}


def _refers_to(column: Column, table: str) -> bool:
    if column.info.get(REFERS_TO) == table:
        return True
    return any(fk.column.table.name == table and (fk.ondelete or "").upper() != "CASCADE" for fk in column.foreign_keys)


def referencing_columns(table: str) -> list[Column]:
    import oualimp.all_models  # noqa: F401  (every module's tables must be in the metadata)

    return [c for t in Base.metadata.sorted_tables for c in t.columns if _refers_to(c, table)]


def referenced_ids(db: Session, table: str, ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    """The ids among `ids` that some other record refers to: one query whatever the number of ids."""
    if not ids:
        return set()
    wanted = list(ids)
    queries = [select(c.label("id")).where(c.in_(wanted)) for c in referencing_columns(table)]
    if not queries:
        return set()
    return set(db.scalars(union(*queries)))


def is_referenced(db: Session, table: str, row_id: uuid.UUID) -> bool:
    return bool(referenced_ids(db, table, [row_id]))
