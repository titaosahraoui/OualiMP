"""customer.legacy_number: the Customer's number in the system used before OualiMP

Revision ID: 0017
Revises: 0016
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: Union[str, Sequence[str], None] = "0016"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("customer", sa.Column("legacy_number", sa.String(length=20), nullable=True))
    op.create_unique_constraint("customer_legacy_number_key", "customer", ["legacy_number"])


def downgrade() -> None:
    op.drop_constraint("customer_legacy_number_key", "customer", type_="unique")
    op.drop_column("customer", "legacy_number")
