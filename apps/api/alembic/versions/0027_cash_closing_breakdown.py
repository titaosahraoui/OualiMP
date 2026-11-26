"""cash_closing breakdown: cash Top-ups + cash Order Payments - cash Refunds, cheques apart (ADR 0004)

Revision ID: 0027
Revises: 0026
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: Union[str, Sequence[str], None] = "0026"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

MONEY = ("cash_top_ups", "cash_order_payments", "cash_refunds", "cheque_total")

# Earlier closings' cheques, recomputed from that Cashier's non-cancelled cheque Top-ups and Order Payments
# of that Algiers day.
BACKFILL_CHEQUES = """
update cash_closing c set cheque_count = s.n, cheque_total = s.total
from (
    select c2.id, count(m.amount) as n, coalesce(sum(m.amount), 0) as total
    from cash_closing c2
    join (
        select cashier_id, at, amount from deposit where method = 'cheque' and cancelled_at is null
        union all
        select cashier_id, at, amount from order_payment where method = 'cheque' and cancelled_at is null
    ) m on m.cashier_id = c2.cashier_id and (m.at at time zone 'Africa/Algiers')::date = c2.day
    group by c2.id
) s
where c.id = s.id
"""


def upgrade() -> None:
    for name in MONEY:
        op.add_column("cash_closing", sa.Column(name, sa.Numeric(14, 2), nullable=False, server_default="0"))
    op.add_column("cash_closing", sa.Column("cheque_count", sa.Integer(), nullable=False, server_default="0"))
    # Earlier closings only counted cash Account Top-ups.
    op.execute("update cash_closing set cash_top_ups = expected_cash")
    op.execute(BACKFILL_CHEQUES)
    for name in (*MONEY, "cheque_count"):
        op.alter_column("cash_closing", name, server_default=None)


def downgrade() -> None:
    for name in (*MONEY, "cheque_count"):
        op.drop_column("cash_closing", name)
