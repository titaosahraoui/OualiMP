"""A user may be hard-deleted only if nothing on record names them; the columns that do must be findable."""

import re

from sqlalchemy import Uuid

import oualimp.all_models  # noqa: F401
from oualimp.db import Base
from oualimp.references import USERS, referencing_columns

# Column names that, by this codebase's convention, hold the id of the user who did something.
WHO = re.compile(r"^(\w+_by|actor_id|cashier_id|manager_id|user_id)$")


def test_every_who_did_it_column_counts_as_a_reference_to_the_user():
    found = {f"{c.table.name}.{c.name}" for c in referencing_columns(USERS)}
    who = {
        f"{t.name}.{c.name}"
        for t in Base.metadata.sorted_tables
        for c in t.columns
        if isinstance(c.type, Uuid) and WHO.match(c.name) and not any(fk.ondelete == "CASCADE" for fk in c.foreign_keys)
    }
    assert who - found == set(), "tag these with mapped_column(info=refers_to(USERS))"
    assert {"audit_event.actor_id", "concrete_order.created_by", "order_payment.cashier_id"} <= found


def test_owned_rows_are_not_references():
    found = {f"{c.table.name}.{c.name}" for c in referencing_columns(USERS)}
    assert "user_session.user_id" not in found  # sessions go with the account (ON DELETE CASCADE)
