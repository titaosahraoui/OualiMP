"""numbering

Revision ID: 0007
Revises: 0006
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0007"
down_revision: Union[str, Sequence[str], None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "doc_counter",
        sa.Column("series", sa.String(length=8), nullable=False),
        sa.Column("plant_code", sa.String(length=6), server_default="", nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("last_value", sa.Integer(), nullable=False),
        sa.CheckConstraint("last_value >= 0", name="doc_counter_last_value_positive"),
        sa.PrimaryKeyConstraint("series", "plant_code", "year"),
    )


def downgrade() -> None:
    op.drop_table("doc_counter")
