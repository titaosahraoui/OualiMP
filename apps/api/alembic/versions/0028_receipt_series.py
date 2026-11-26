"""Receipt series: the shared RC counter continues after the highest Receipt number issued (ADR 0004)

Revision ID: 0028
Revises: 0027
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0028"
down_revision: Union[str, Sequence[str], None] = "0027"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Top-ups, Order Payments and Refunds share RC-YYYY-NNNNNN. Raise each year's counter to the highest number
# already issued in any of them, so a Receipt recorded before the shared series never gets its number reused.
CATCH_UP_RC = """
insert into doc_counter (series, plant_code, year, last_value)
select 'RC', '', split_part(number, '-', 2)::int, max(split_part(number, '-', 3)::int)
from (
    select number from deposit
    union all select number from order_payment
    union all select number from refund where number is not null
) r
where number ~ '^RC-[0-9]{4}-[0-9]+$'
group by split_part(number, '-', 2)
on conflict (series, plant_code, year) do update
    set last_value = greatest(doc_counter.last_value, excluded.last_value)
"""


def upgrade() -> None:
    op.execute(CATCH_UP_RC)


def downgrade() -> None:
    # The counter only moved forward; leaving it there never reuses a number.
    pass
