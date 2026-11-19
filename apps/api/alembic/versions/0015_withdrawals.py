"""withdrawals

Revision ID: 0015
Revises: 0014
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: Union[str, Sequence[str], None] = "0014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "withdrawal",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.String(length=28), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("plant_id", sa.Uuid(), nullable=False),
        sa.Column("quantity_m3", sa.Numeric(8, 2), nullable=False),
        sa.Column("truck", sa.String(length=20), nullable=False),
        sa.Column("driver", sa.String(length=80), nullable=False),
        sa.Column(
            "status",
            sa.Enum("created", "exited", "cancelled", name="withdrawal_status"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_by_name", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("exited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("exited_by", sa.Uuid(), nullable=True),
        sa.Column("exited_by_name", sa.String(length=120), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_by", sa.Uuid(), nullable=True),
        sa.Column("cancel_reason", sa.String(length=500), nullable=True),
        sa.CheckConstraint("quantity_m3 > 0", name="withdrawal_quantity_positive"),
        sa.ForeignKeyConstraint(["order_id"], ["concrete_order.id"]),
        sa.ForeignKeyConstraint(["plant_id"], ["plant.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("number"),
    )
    op.create_index("ix_withdrawal_order_id", "withdrawal", ["order_id"])
    op.create_index("ix_withdrawal_plant_exited", "withdrawal", ["plant_id", "exited_at"])
    op.execute("grant select, insert, update, delete on withdrawal to oualimp_app")


def downgrade() -> None:
    op.drop_index("ix_withdrawal_plant_exited", table_name="withdrawal")
    op.drop_index("ix_withdrawal_order_id", table_name="withdrawal")
    op.drop_table("withdrawal")
    op.execute("drop type withdrawal_status")
