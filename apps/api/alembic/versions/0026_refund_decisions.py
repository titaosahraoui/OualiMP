"""refund_decision and refund: hold returned money until Admin decides credit or cash Refund (ADR 0004)

Revision ID: 0026
Revises: 0025
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0026"
down_revision: Union[str, Sequence[str], None] = "0025"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("alter type account_entry_kind add value if not exists 'refund'")
    op.create_check_constraint("account_entry_refund_negative", "account_entry", "kind <> 'refund' or amount < 0")

    source = postgresql.ENUM("reduction", "close_early", "cancellation", "adjustment", name="refund_source")
    status = postgresql.ENUM("pending", "account_credit", "cash_refund", name="refund_decision_status")
    op.create_table(
        "refund_decision",
        sa.Column("id", sa.Uuid(), primary_key=True),
        # No foreign keys to concrete's tables: cashdesk keeps module boundaries (ADR 0001).
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("order_number", sa.String(32), nullable=False),
        sa.Column("customer_id", sa.Uuid(), sa.ForeignKey("customer.id"), nullable=False),
        sa.Column("source", source, nullable=False),
        sa.Column("ref_type", sa.String(32), nullable=True),
        sa.Column("ref_id", sa.Uuid(), nullable=True),
        sa.Column("label", sa.String(32), nullable=True),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("status", status, nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_by_name", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("decided_by_name", sa.String(120), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("amount > 0", name="refund_decision_amount_positive"),
    )
    op.create_index("ix_refund_decision_customer_status", "refund_decision", ["customer_id", "status"])
    op.execute("grant select, insert, update, delete on refund_decision to oualimp_app")

    op.create_table(
        "refund",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("decision_id", sa.Uuid(), sa.ForeignKey("refund_decision.id"), nullable=False, unique=True),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("order_number", sa.String(32), nullable=False),
        sa.Column("customer_id", sa.Uuid(), sa.ForeignKey("customer.id"), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("number", sa.String(20), nullable=True, unique=True),
        sa.Column("cashier_id", sa.Uuid(), nullable=True),
        sa.Column("cashier_name", sa.String(120), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0", name="refund_amount_positive"),
    )
    op.create_index("ix_refund_paid_at", "refund", ["paid_at"])
    op.create_index("ix_refund_customer_paid", "refund", ["customer_id", "paid_at"])
    op.execute("grant select, insert, update, delete on refund to oualimp_app")


def downgrade() -> None:
    op.drop_index("ix_refund_customer_paid", table_name="refund")
    op.drop_index("ix_refund_paid_at", table_name="refund")
    op.drop_table("refund")
    op.drop_index("ix_refund_decision_customer_status", table_name="refund_decision")
    op.drop_table("refund_decision")
    op.execute("drop type refund_decision_status")
    op.execute("drop type refund_source")
    op.drop_constraint("account_entry_refund_negative", "account_entry")
    # PostgreSQL cannot drop an enum value; 'refund' stays in account_entry_kind, unused.
