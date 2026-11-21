"""fleet: lessor, vehicle, driver; vehicle/driver links on withdrawal and pump on concrete_order

Revision ID: 0019
Revises: 0018
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: Union[str, Sequence[str], None] = "0018"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NOW = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "lessor",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute("create unique index lessor_name_lower_key on lessor (lower(name))")

    op.create_table(
        "vehicle",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Enum("mixer_truck", "pump", name="vehicle_kind"), nullable=False),
        sa.Column("ownership", sa.Enum("owned", "rented", name="vehicle_ownership"), nullable=False),
        sa.Column("lessor_id", sa.Uuid(), nullable=True),
        sa.Column("plate", sa.String(length=20), nullable=False),
        sa.Column("plate_key", sa.String(length=20), nullable=False),
        sa.Column("label", sa.String(length=40), nullable=False),
        sa.Column("capacity_m3", sa.Numeric(8, 2), nullable=True),
        sa.Column("home_plant_id", sa.Uuid(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("out_of_service_since", sa.DateTime(timezone=True), nullable=True),
        sa.Column("out_of_service_reason", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.CheckConstraint("(ownership = 'rented') = (lessor_id IS NOT NULL)", name="vehicle_lessor_matches_ownership"),
        sa.CheckConstraint("(kind = 'mixer_truck') = (capacity_m3 IS NOT NULL)", name="vehicle_capacity_matches_kind"),
        sa.CheckConstraint("capacity_m3 > 0", name="vehicle_capacity_positive"),
        sa.ForeignKeyConstraint(["lessor_id"], ["lessor.id"]),
        sa.ForeignKeyConstraint(["home_plant_id"], ["plant.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("plate_key"),
    )
    op.create_index("ix_vehicle_home_plant_id", "vehicle", ["home_plant_id"])

    op.create_table(
        "driver",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(length=80), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("home_plant_id", sa.Uuid(), nullable=False),
        sa.Column("lessor_id", sa.Uuid(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(["home_plant_id"], ["plant.id"]),
        sa.ForeignKeyConstraint(["lessor_id"], ["lessor.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_driver_home_plant_id", "driver", ["home_plant_id"])
    for table in ("lessor", "vehicle", "driver"):
        op.execute(f"grant select, insert, update, delete on {table} to oualimp_app")

    op.add_column("withdrawal", sa.Column("vehicle_id", sa.Uuid(), nullable=True))
    op.add_column("withdrawal", sa.Column("driver_id", sa.Uuid(), nullable=True))
    op.add_column("concrete_order", sa.Column("pump_vehicle_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("withdrawal_vehicle_id_fkey", "withdrawal", "vehicle", ["vehicle_id"], ["id"])
    op.create_foreign_key("withdrawal_driver_id_fkey", "withdrawal", "driver", ["driver_id"], ["id"])
    op.create_foreign_key(
        "concrete_order_pump_vehicle_id_fkey", "concrete_order", "vehicle", ["pump_vehicle_id"], ["id"]
    )
    op.create_index("ix_withdrawal_vehicle_id", "withdrawal", ["vehicle_id"])
    op.create_index("ix_withdrawal_driver_id", "withdrawal", ["driver_id"])
    op.create_index("ix_concrete_order_pump_vehicle_id", "concrete_order", ["pump_vehicle_id"])


def downgrade() -> None:
    op.drop_index("ix_concrete_order_pump_vehicle_id", table_name="concrete_order")
    op.drop_index("ix_withdrawal_driver_id", table_name="withdrawal")
    op.drop_index("ix_withdrawal_vehicle_id", table_name="withdrawal")
    op.drop_constraint("concrete_order_pump_vehicle_id_fkey", "concrete_order", type_="foreignkey")
    op.drop_constraint("withdrawal_driver_id_fkey", "withdrawal", type_="foreignkey")
    op.drop_constraint("withdrawal_vehicle_id_fkey", "withdrawal", type_="foreignkey")
    op.drop_column("concrete_order", "pump_vehicle_id")
    op.drop_column("withdrawal", "driver_id")
    op.drop_column("withdrawal", "vehicle_id")
    op.drop_index("ix_driver_home_plant_id", table_name="driver")
    op.drop_table("driver")
    op.drop_index("ix_vehicle_home_plant_id", table_name="vehicle")
    op.drop_table("vehicle")
    op.drop_index("lessor_name_lower_key", table_name="lessor")
    op.drop_table("lessor")
    op.execute("drop type vehicle_ownership")
    op.execute("drop type vehicle_kind")
