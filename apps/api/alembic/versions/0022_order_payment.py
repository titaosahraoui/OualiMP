"""order_payment: money received for one Order or quantity increase (ADR 0004); Orders now await payment

Revision ID: 0022
Revises: 0021
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0022"
down_revision: Union[str, Sequence[str], None] = "0021"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("alter type order_status rename value 'awaiting_confirmation' to 'awaiting_payment'")
    # A new enum value cannot be used in the transaction that adds it: commit it first.
    with op.get_context().autocommit_block():
        op.execute("alter type account_entry_kind add value if not exists 'order_payment'")
    op.create_check_constraint(
        "account_entry_order_payment_positive", "account_entry", "kind <> 'order_payment' or amount > 0"
    )

    method = postgresql.ENUM("cash", "cheque", name="order_payment_method")
    op.create_table(
        "order_payment",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("number", sa.String(20), nullable=False, unique=True),
        # No foreign keys to concrete's tables: the cash desk only knows them through concrete's charge.
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("increase_id", sa.Uuid(), nullable=True),
        sa.Column("order_number", sa.String(32), nullable=False),
        sa.Column("customer_id", sa.Uuid(), sa.ForeignKey("customer.id"), nullable=False),
        sa.Column("method", method, nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("charge_ttc", sa.Numeric(14, 2), nullable=False),
        sa.Column("left_after", sa.Numeric(14, 2), nullable=False),
        sa.Column("reference", sa.String(40), nullable=True),
        sa.Column("bank", sa.String(80), nullable=True),
        sa.Column("cashier_id", sa.Uuid(), nullable=False),
        sa.Column("cashier_name", sa.String(120), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_by", sa.Uuid(), nullable=True),
        sa.Column("cancel_reason", sa.String(500), nullable=True),
        sa.CheckConstraint("amount > 0", name="order_payment_amount_positive"),
    )
    op.create_index("ix_order_payment_order", "order_payment", ["order_id", "increase_id"])
    op.create_index("ix_order_payment_cashier_at", "order_payment", ["cashier_id", "at"])
    op.execute("grant select, insert, update, delete on order_payment to oualimp_app")


def downgrade() -> None:
    # Not supported once Order Payments exist: their append-only ledger entries would outlive them.
    # Restore the backup taken before the upgrade instead (docs/ops/runbook.md).
    if op.get_bind().execute(sa.text("select exists (select 1 from order_payment)")).scalar():
        raise RuntimeError("cannot downgrade below 0022: Order Payments exist; restore the pre-upgrade backup")
    op.drop_index("ix_order_payment_cashier_at", table_name="order_payment")
    op.drop_index("ix_order_payment_order", table_name="order_payment")
    op.drop_table("order_payment")
    op.execute("drop type order_payment_method")
    op.drop_constraint("account_entry_order_payment_positive", "account_entry")
    # PostgreSQL cannot drop an enum value; 'order_payment' stays in account_entry_kind, unused.
    op.execute("alter type order_status rename value 'awaiting_payment' to 'awaiting_confirmation'")
