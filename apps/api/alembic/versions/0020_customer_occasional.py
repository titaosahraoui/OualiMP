"""customer.occasional: Walk-in Customers created from a name when an Order is taken

Revision ID: 0020
Revises: 0019
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: Union[str, Sequence[str], None] = "0019"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("customer", sa.Column("occasional", sa.Boolean(), server_default="false", nullable=False))
    op.create_index(
        "ix_customer_occasional_phone", "customer", ["phone"], postgresql_where=sa.text("occasional")
    )


def downgrade() -> None:
    op.drop_index("ix_customer_occasional_phone", table_name="customer")
    op.drop_column("customer", "occasional")
