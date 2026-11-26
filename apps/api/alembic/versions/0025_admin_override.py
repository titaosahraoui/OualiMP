"""Debt only via an Admin Override (ADR 0004): no Credit Limit, Override requests, Override remainder

Revision ID: 0025
Revises: 0024
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0025"
down_revision: Union[str, Sequence[str], None] = "0024"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # No more standing Credit Limit nor per-role ceilings for it; existing negative balances stay as Debt.
    op.drop_constraint("customer_credit_limit_non_negative", "customer")
    op.drop_column("customer", "credit_limit")
    op.drop_constraint("role_ceiling_credit_non_negative", "role_ceiling")
    op.drop_column("role_ceiling", "credit_limit_max")

    # What an Override covers; null on Overrides granted before this revision.
    op.add_column("override", sa.Column("remainder", sa.Numeric(14, 2), nullable=True))
    # Managers lose the right (spec #47): unused Overrides granted by anyone but an Admin expire (kept as
    # history); the Cashier asks an Admin again if the Order still needs one. Admin Overrides stay valid.
    op.execute(
        "update override set used_at = now(), debt_after = null where used_at is null"
        " and approved_by not in (select id from app_user where role = 'admin')"
    )

    status = postgresql.ENUM("pending", "approved", "refused", "voided", name="override_request_status")
    op.create_table(
        "override_request",
        sa.Column("id", sa.Uuid(), primary_key=True),
        # No foreign keys to concrete's tables: the cash desk only knows them through concrete's charge.
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("increase_id", sa.Uuid(), nullable=True),
        sa.Column("order_number", sa.String(32), nullable=False),
        sa.Column("customer_id", sa.Uuid(), sa.ForeignKey("customer.id"), nullable=False),
        sa.Column("charge_ttc", sa.Numeric(14, 2), nullable=False),
        sa.Column("paid", sa.Numeric(14, 2), nullable=False),
        sa.Column("remainder", sa.Numeric(14, 2), nullable=False),
        sa.Column("status", status, nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("requested_by_name", sa.String(120), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("decided_by_name", sa.String(120), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.String(500), nullable=True),
        sa.Column("override_id", sa.Uuid(), sa.ForeignKey("override.id"), nullable=True),
        sa.CheckConstraint("remainder > 0", name="override_request_remainder_positive"),
    )
    # At most one pending request per Order.
    op.create_index(
        "override_request_order_pending_key",
        "override_request",
        ["order_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.execute("grant select, insert, update, delete on override_request to oualimp_app")


def downgrade() -> None:
    op.drop_index("override_request_order_pending_key", table_name="override_request")
    op.drop_table("override_request")
    op.execute("drop type override_request_status")
    op.drop_column("override", "remainder")
    op.add_column("role_ceiling", sa.Column("credit_limit_max", sa.Numeric(14, 2), nullable=True))
    op.execute("update role_ceiling set credit_limit_max = 0 where role <> 'admin'")
    op.create_check_constraint("role_ceiling_credit_non_negative", "role_ceiling", "credit_limit_max >= 0")
    op.add_column("customer", sa.Column("credit_limit", sa.Numeric(14, 2), server_default="0", nullable=False))
    op.create_check_constraint("customer_credit_limit_non_negative", "customer", "credit_limit >= 0")
