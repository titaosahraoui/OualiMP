"""Override expiry marker: an Override expired by the switch to Admin-only Overrides says so (ADR 0004)

Revision ID: 0029
Revises: 0028
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: Union[str, Sequence[str], None] = "0028"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# 0025 expired the unused non-Admin Overrides by setting used_at with no debt_after, the same way a
# close voids one. A void always records an `override.voided` audit event; the expiry never did. So an
# Override closed without Debt and without that event is one 0025 expired.
BACKFILL = """
update override o set expired_at = o.used_at
where o.used_at is not null and o.debt_after is null
  and not exists (
      select 1 from audit_event e where e.action = 'override.voided' and e.entity_id = o.id
  )
"""


def upgrade() -> None:
    op.add_column("override", sa.Column("expired_at", sa.DateTime(timezone=True), nullable=True))
    op.execute(BACKFILL)


def downgrade() -> None:
    op.drop_column("override", "expired_at")
