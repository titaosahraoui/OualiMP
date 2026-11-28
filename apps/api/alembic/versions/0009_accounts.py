"""accounts

Revision ID: 0009
Revises: 0008
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0009"
down_revision: Union[str, Sequence[str], None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "account_entry",
        sa.Column("seq", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "opening_balance",
                "deposit",
                "order_charge",
                "order_credit",
                "adjustment",
                "reversal",
                name="account_entry_kind",
            ),
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("label", sa.String(length=32), nullable=True),
        sa.Column("ref_type", sa.String(length=32), nullable=True),
        sa.Column("ref_id", sa.Uuid(), nullable=True),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("actor_name", sa.String(length=64), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("amount <> 0", name="account_entry_amount_non_zero"),
        sa.CheckConstraint("kind <> 'deposit' or amount > 0", name="account_entry_deposit_positive"),
        sa.CheckConstraint("kind <> 'order_charge' or amount < 0", name="account_entry_charge_negative"),
        sa.ForeignKeyConstraint(["customer_id"], ["customer.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("seq"),
    )
    op.create_index("ix_account_entry_customer_seq", "account_entry", ["customer_id", "seq"])

    # Append-only: the database itself refuses to change or remove ledger entries.
    op.execute("""
        create function account_entry_append_only() returns trigger language plpgsql as $$
        begin
            raise exception 'account_entry is append-only (% refused)', tg_op;
        end $$;
    """)
    op.execute("""
        create trigger account_entry_no_update_delete before update or delete on account_entry
        for each row execute function account_entry_append_only();
    """)
    op.execute("""
        create trigger account_entry_no_truncate before truncate on account_entry
        for each statement execute function account_entry_append_only();
    """)
    op.execute("revoke update, delete, truncate on account_entry from oualimp_app")


def downgrade() -> None:
    op.execute("drop trigger account_entry_no_truncate on account_entry")
    op.execute("drop trigger account_entry_no_update_delete on account_entry")
    op.execute("drop function account_entry_append_only()")
    op.drop_index("ix_account_entry_customer_seq", table_name="account_entry")
    op.drop_table("account_entry")
    op.execute("drop type account_entry_kind")
