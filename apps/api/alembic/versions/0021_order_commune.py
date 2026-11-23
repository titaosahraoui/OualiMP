"""concrete_order.commune_code: the destination's commune (official code), for Orders taken on the picker

Revision ID: 0021
Revises: 0020
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: Union[str, Sequence[str], None] = "0020"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("concrete_order", sa.Column("commune_code", sa.Integer(), nullable=True))
    op.create_index("ix_concrete_order_commune_code", "concrete_order", ["commune_code"])


def downgrade() -> None:
    op.drop_index("ix_concrete_order_commune_code", table_name="concrete_order")
    op.drop_column("concrete_order", "commune_code")
