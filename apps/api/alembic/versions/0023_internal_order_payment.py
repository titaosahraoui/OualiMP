"""order_payment: the Internal method for Internal Orders (ADR 0004): no money, no Customer

Revision ID: 0023
Revises: 0022
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: Union[str, Sequence[str], None] = "0022"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A new enum value cannot be used in the transaction that adds it: commit it first.
    with op.get_context().autocommit_block():
        op.execute("alter type order_payment_method add value if not exists 'internal'")
    op.alter_column("order_payment", "customer_id", nullable=True)
    op.add_column("order_payment", sa.Column("internal_recipient", sa.String(120), nullable=True))
    op.drop_constraint("order_payment_amount_positive", "order_payment")
    op.create_check_constraint(
        "order_payment_amount_positive", "order_payment", "amount > 0 or (method = 'internal' and amount = 0)"
    )
    # An Internal payment names the Internal Order's recipient instead of a Customer, and only it does.
    op.create_check_constraint(
        "order_payment_internal_no_customer",
        "order_payment",
        "(method = 'internal' and customer_id is null and internal_recipient is not null)"
        " or (method <> 'internal' and customer_id is not null and internal_recipient is null)",
    )


def downgrade() -> None:
    op.execute("delete from order_payment where method = 'internal'")
    op.drop_constraint("order_payment_internal_no_customer", "order_payment")
    op.drop_constraint("order_payment_amount_positive", "order_payment")
    op.create_check_constraint("order_payment_amount_positive", "order_payment", "amount > 0")
    op.drop_column("order_payment", "internal_recipient")
    op.alter_column("order_payment", "customer_id", nullable=False)
    # PostgreSQL cannot drop an enum value; 'internal' stays in order_payment_method, unused.
