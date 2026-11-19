"""concrete

Revision ID: 0012
Revises: 0011
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0012"
down_revision: Union[str, Sequence[str], None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

MONEY = (
    "product_m3",
    "admixture_m3",
    "transport_km",
    "pump_m3",
    "pump_km",
    "unit_price_ht",
    "pump_travel_ht",
    "total_ht",
    "vat",
    "total_ttc",
)


def upgrade() -> None:
    op.create_table(
        "concrete_order",
        sa.Column("number", sa.String(length=24), nullable=False),
        sa.Column("plant_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Enum("sale", "internal", name="order_kind"), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=True),
        sa.Column("internal_recipient", sa.String(length=120), nullable=True),
        sa.Column("destination", sa.String(length=200), nullable=False),
        sa.Column("km", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("admixture_id", sa.Uuid(), nullable=True),
        sa.Column("with_pump", sa.Boolean(), nullable=False),
        sa.Column("collected", sa.Boolean(), nullable=False),
        sa.Column("quantity_m3", sa.Numeric(8, 2), nullable=False),
        sa.Column("price_list_id", sa.Uuid(), nullable=True),
        *(sa.Column(name, sa.Numeric(14, 2), nullable=True) for name in MONEY),
        sa.Column("discount_pct", sa.Numeric(5, 2), server_default="0", nullable=False),
        sa.Column("vat_rate", sa.Numeric(5, 2), nullable=True),
        sa.Column(
            "status",
            sa.Enum("awaiting_confirmation", "open", "in_progress", "completed", "closed_early", name="order_status"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_by_name", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("confirmed_by", sa.Uuid(), nullable=True),
        sa.Column("confirmed_by_name", sa.String(length=120), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_by", sa.Uuid(), nullable=True),
        sa.Column("cancel_reason", sa.String(length=500), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("km between 0 and 500", name="concrete_order_km_range"),
        sa.CheckConstraint("quantity_m3 > 0", name="concrete_order_quantity_positive"),
        sa.CheckConstraint("discount_pct between 0 and 100", name="concrete_order_discount_range"),
        sa.CheckConstraint(
            "(kind = 'sale' and customer_id is not null and total_ttc is not null and internal_recipient is null)"
            " or (kind = 'internal' and customer_id is null and total_ttc is null"
            " and internal_recipient is not null)",
            name="concrete_order_kind_fields",
        ),
        sa.ForeignKeyConstraint(["plant_id"], ["plant.id"]),
        sa.ForeignKeyConstraint(["customer_id"], ["customer.id"]),
        sa.ForeignKeyConstraint(["product_id"], ["product.id"]),
        sa.ForeignKeyConstraint(["admixture_id"], ["admixture.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("number"),
    )
    op.create_index("ix_concrete_order_plant_status_created", "concrete_order", ["plant_id", "status", "created_at"])
    op.create_index("ix_concrete_order_customer", "concrete_order", ["customer_id"])


def downgrade() -> None:
    op.drop_index("ix_concrete_order_customer", table_name="concrete_order")
    op.drop_index("ix_concrete_order_plant_status_created", table_name="concrete_order")
    op.drop_table("concrete_order")
    op.execute("drop type order_status")
    op.execute("drop type order_kind")
