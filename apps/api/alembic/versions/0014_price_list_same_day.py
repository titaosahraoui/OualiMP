"""price lists: several per Plant per day (same-day correction, newest created wins)

Revision ID: 0014
Revises: 0013
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0014"
down_revision: Union[str, Sequence[str], None] = "0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("price_list_plant_day_key", "price_list", type_="unique")
    op.create_index("price_list_plant_day_idx", "price_list", ["plant_id", "valid_from", "created_at"])


def downgrade() -> None:
    op.drop_index("price_list_plant_day_idx", table_name="price_list")
    # Fails if a Plant already has two lists on the same day (rows are append-only; resolve by hand first).
    op.create_unique_constraint("price_list_plant_day_key", "price_list", ["plant_id", "valid_from"])
