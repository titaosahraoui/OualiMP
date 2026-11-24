"""order_payment_method: account_debit, an Order Payment from the Customer Account's available balance (ADR 0004)

Revision ID: 0023
Revises: 0022
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0023"
down_revision: Union[str, Sequence[str], None] = "0022"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("alter type order_payment_method add value if not exists 'account_debit'")


def downgrade() -> None:
    # PostgreSQL cannot drop an enum value; 'account_debit' stays in order_payment_method, unused.
    pass
