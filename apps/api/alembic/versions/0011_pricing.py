"""pricing

Revision ID: 0011
Revises: 0010
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0011"
down_revision: Union[str, Sequence[str], None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APPEND_ONLY = ("price_list", "price_item")


def upgrade() -> None:
    op.create_table(
        "product",
        sa.Column("code", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("code ~ '^[A-Z0-9-]{1,10}$'", name="product_code_format"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "admixture",
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("dosage", sa.String(length=60), nullable=True),
        sa.Column("active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "price_list",
        sa.Column("plant_id", sa.Uuid(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_by_name", sa.String(length=120), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["plant_id"], ["plant.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("plant_id", "valid_from", name="price_list_plant_day_key"),
    )
    op.create_table(
        "price_item",
        sa.Column("price_list_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("ref_id", sa.Uuid(), nullable=True),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("amount >= 0", name="price_item_amount_non_negative"),
        sa.ForeignKeyConstraint(["price_list_id"], ["price_list.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "price_list_id", "kind", "ref_id", name="price_item_list_kind_ref_key", postgresql_nulls_not_distinct=True
        ),
    )

    # Append-only: the database itself refuses to change or remove price lists.
    op.execute("""
        create function price_append_only() returns trigger language plpgsql as $$
        begin
            raise exception '% is append-only (% refused)', tg_table_name, tg_op;
        end $$;
    """)
    for table in APPEND_ONLY:
        op.execute(f"""
            create trigger {table}_no_update_delete before update or delete on {table}
            for each row execute function price_append_only();
        """)
        op.execute(f"""
            create trigger {table}_no_truncate before truncate on {table}
            for each statement execute function price_append_only();
        """)
        op.execute(f"revoke update, delete, truncate on {table} from oualimp_app")


def downgrade() -> None:
    for table in reversed(APPEND_ONLY):
        op.execute(f"drop trigger {table}_no_truncate on {table}")
        op.execute(f"drop trigger {table}_no_update_delete on {table}")
    op.execute("drop function price_append_only()")
    op.drop_table("price_item")
    op.drop_table("price_list")
    op.drop_table("admixture")
    op.drop_table("product")
