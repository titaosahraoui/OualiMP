"""overrides

Revision ID: 0013
Revises: 0012
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0013"
down_revision: Union[str, Sequence[str], None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # No foreign key to concrete_order: cashdesk never reads concrete's tables.
    op.create_table(
        "override",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=False),
        sa.Column("approved_by_name", sa.String(length=120), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("balance_at_grant", sa.Numeric(14, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("debt_after", sa.Numeric(14, 2), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    # At most one unused Override per Order.
    op.create_index(
        "override_order_unused_key", "override", ["order_id"], unique=True, postgresql_where=sa.text("used_at is null")
    )
    # The default privileges of 0006 cover new tables; repeated here so the grant is explicit.
    op.execute("grant select, insert, update, delete on override to oualimp_app")


def downgrade() -> None:
    op.drop_index("override_order_unused_key", table_name="override")
    op.drop_table("override")
