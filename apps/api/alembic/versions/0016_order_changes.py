"""order_changes: order_increase, adjustment, account_entry_credit_positive

Revision ID: 0016
Revises: 0015
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: Union[str, Sequence[str], None] = "0015"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "order_increase",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("quantity_m3", sa.Numeric(8, 2), nullable=False),
        sa.Column("new_quantity_m3", sa.Numeric(8, 2), nullable=False),
        sa.Column("amount_ttc", sa.Numeric(14, 2), nullable=True),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("requested_by_name", sa.String(length=120), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("decided_by_name", sa.String(length=120), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("quantity_m3 > 0", name="order_increase_quantity_positive"),
        sa.CheckConstraint("status in ('pending', 'confirmed', 'cancelled')", name="order_increase_status_valid"),
        sa.ForeignKeyConstraint(["order_id"], ["concrete_order.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_order_increase_order_id", "order_increase", ["order_id"])
    op.create_index(
        "ix_order_increase_pending_unique",
        "order_increase",
        ["order_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.execute("grant select, insert, update, delete on order_increase to oualimp_app")

    op.create_table(
        "adjustment",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("withdrawal_id", sa.Uuid(), nullable=False),
        sa.Column("quantity_returned_m3", sa.Numeric(8, 2), server_default="0", nullable=False),
        sa.Column("credit_amount", sa.Numeric(14, 2), server_default="0", nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("manager_id", sa.Uuid(), nullable=False),
        sa.Column("manager_name", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("quantity_returned_m3 >= 0", name="adjustment_quantity_returned_non_negative"),
        sa.CheckConstraint("credit_amount >= 0", name="adjustment_credit_amount_non_negative"),
        sa.CheckConstraint("quantity_returned_m3 > 0 or credit_amount > 0", name="adjustment_not_empty"),
        sa.ForeignKeyConstraint(["order_id"], ["concrete_order.id"]),
        sa.ForeignKeyConstraint(["withdrawal_id"], ["withdrawal.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_adjustment_order_id", "adjustment", ["order_id"])
    op.create_index("ix_adjustment_withdrawal_id", "adjustment", ["withdrawal_id"])
    op.execute("grant select, insert, update, delete on adjustment to oualimp_app")

    op.create_check_constraint(
        "account_entry_credit_positive",
        "account_entry",
        "kind <> 'order_credit' or amount > 0",
    )


def downgrade() -> None:
    op.drop_constraint("account_entry_credit_positive", "account_entry", type_="check")
    op.drop_index("ix_adjustment_withdrawal_id", table_name="adjustment")
    op.drop_index("ix_adjustment_order_id", table_name="adjustment")
    op.drop_table("adjustment")
    op.drop_index("ix_order_increase_pending_unique", table_name="order_increase")
    op.drop_index("ix_order_increase_order_id", table_name="order_increase")
    op.drop_table("order_increase")
