"""customers

Revision ID: 0008
Revises: 0007
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0008"
down_revision: Union[str, Sequence[str], None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "customer",
        sa.Column("kind", sa.Enum("business", "individual", name="customer_kind"), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=True),
        sa.Column("company_name", sa.String(length=160), nullable=True),
        sa.Column("phone", sa.String(length=16), nullable=True),
        sa.Column("nif", sa.String(length=20), nullable=True),
        sa.Column("rc", sa.String(length=32), nullable=True),
        sa.Column("credit_limit", sa.Numeric(14, 2), server_default="0", nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("credit_limit >= 0", name="customer_credit_limit_non_negative"),
        sa.CheckConstraint(
            "(kind = 'individual' and name is not null) or (kind = 'business' and company_name is not null)",
            name="customer_kind_name",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "customer_nif_key", "customer", ["nif"], unique=True, postgresql_where=sa.text("nif is not null")
    )


def downgrade() -> None:
    op.drop_index("customer_nif_key", table_name="customer", postgresql_where=sa.text("nif is not null"))
    op.drop_table("customer")
    op.execute("drop type customer_kind")
