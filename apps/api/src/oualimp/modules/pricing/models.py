import uuid
from datetime import date
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from oualimp.db import Base, Timestamps, UUIDPk
from oualimp.references import USERS, refers_to


class PriceKind(StrEnum):
    PRODUCT_M3 = "product_m3"
    ADMIXTURE_M3 = "admixture_m3"
    TRANSPORT_KM = "transport_km"
    PUMP_M3 = "pump_m3"
    PUMP_KM = "pump_km"


class Product(UUIDPk, Timestamps, Base):
    __tablename__ = "product"
    __table_args__ = (CheckConstraint("code ~ '^[A-Z0-9-]{1,10}$'", name="product_code_format"),)

    code: Mapped[str] = mapped_column(String(10), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(default=True, server_default="true")


class Admixture(UUIDPk, Timestamps, Base):
    __tablename__ = "admixture"

    name: Mapped[str] = mapped_column(String(120), unique=True)
    dosage: Mapped[str | None] = mapped_column(String(60))
    active: Mapped[bool] = mapped_column(default=True, server_default="true")


class PriceList(UUIDPk, Timestamps, Base):
    """Immutable, dated set of prices of one Plant (append-only in the database)."""

    __tablename__ = "price_list"
    __table_args__ = (Index("price_list_plant_day_idx", "plant_id", "valid_from", "created_at"),)

    plant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plant.id"))
    valid_from: Mapped[date] = mapped_column(Date)
    # Snapshot of the creator; no foreign key so lists read the same after renames/deletions.
    created_by: Mapped[uuid.UUID] = mapped_column(info=refers_to(USERS))
    created_by_name: Mapped[str] = mapped_column(String(120))


class PriceItem(UUIDPk, Base):
    __tablename__ = "price_item"
    __table_args__ = (
        CheckConstraint("amount >= 0", name="price_item_amount_non_negative"),
        UniqueConstraint(
            "price_list_id", "kind", "ref_id", name="price_item_list_kind_ref_key", postgresql_nulls_not_distinct=True
        ),
    )

    price_list_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("price_list.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(String(16))
    ref_id: Mapped[uuid.UUID | None]  # product / admixture id; null for transport and pump prices
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
