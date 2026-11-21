import re
import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from oualimp.db import Base, Timestamps, UUIDPk
from oualimp.modules.identity import Plant

PLATE_SEPARATORS = re.compile(r"[\s\-./]")


def plate_key(plate: str) -> str:
    """What makes two plate spellings the same plate: no spaces, dashes, dots or slashes; upper case."""
    return PLATE_SEPARATORS.sub("", plate).upper()


class VehicleKind(StrEnum):
    MIXER_TRUCK = "mixer_truck"
    PUMP = "pump"


class Ownership(StrEnum):
    OWNED = "owned"
    RENTED = "rented"


class Updated:
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Lessor(UUIDPk, Timestamps, Updated, Base):
    __tablename__ = "lessor"

    name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(20))
    active: Mapped[bool] = mapped_column(default=True)


Index("lessor_name_lower_key", func.lower(Lessor.name), unique=True)


class Vehicle(UUIDPk, Timestamps, Updated, Base):
    __tablename__ = "vehicle"
    __table_args__ = (
        CheckConstraint("(ownership = 'rented') = (lessor_id IS NOT NULL)", name="vehicle_lessor_matches_ownership"),
        CheckConstraint("(kind = 'mixer_truck') = (capacity_m3 IS NOT NULL)", name="vehicle_capacity_matches_kind"),
        CheckConstraint("capacity_m3 > 0", name="vehicle_capacity_positive"),
    )

    kind: Mapped[VehicleKind] = mapped_column(
        Enum(VehicleKind, name="vehicle_kind", values_callable=lambda e: [m.value for m in e])
    )
    ownership: Mapped[Ownership] = mapped_column(
        Enum(Ownership, name="vehicle_ownership", values_callable=lambda e: [m.value for m in e])
    )
    lessor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lessor.id"))
    plate: Mapped[str] = mapped_column(String(20))
    plate_key: Mapped[str] = mapped_column(String(20), unique=True)
    label: Mapped[str] = mapped_column(String(40))
    capacity_m3: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    home_plant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plant.id"), index=True)
    active: Mapped[bool] = mapped_column(default=True)
    out_of_service_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    out_of_service_reason: Mapped[str | None] = mapped_column(String(500))

    lessor: Mapped[Lessor | None] = relationship(lazy="joined")
    home_plant: Mapped[Plant] = relationship(lazy="joined")


class Driver(UUIDPk, Timestamps, Updated, Base):
    __tablename__ = "driver"

    full_name: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str | None] = mapped_column(String(20))
    home_plant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plant.id"), index=True)
    lessor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lessor.id"))
    active: Mapped[bool] = mapped_column(default=True)

    lessor: Mapped[Lessor | None] = relationship(lazy="joined")
    home_plant: Mapped[Plant] = relationship(lazy="joined")
