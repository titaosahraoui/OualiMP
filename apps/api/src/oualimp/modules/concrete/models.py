import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from oualimp.db import Base, UUIDPk
from oualimp.modules.customers import Customer
from oualimp.modules.fleet import Vehicle
from oualimp.modules.identity import Plant
from oualimp.modules.pricing import Admixture, Product
from oualimp.references import USERS, refers_to


class OrderKind(StrEnum):
    SALE = "sale"
    INTERNAL = "internal"


class OrderStatus(StrEnum):
    AWAITING_PAYMENT = "awaiting_payment"
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CLOSED_EARLY = "closed_early"


class WithdrawalStatus(StrEnum):
    CREATED = "created"
    EXITED = "exited"
    CANCELLED = "cancelled"


class IncreaseStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


def _values(e: type[StrEnum]) -> list[str]:
    return [m.value for m in e]


class Order(UUIDPk, Base):
    """A concrete Order (sale to a Customer) or Internal Order; prices are copied when it is taken.

    Its number is `CMD-<PLANT>-YYYY-NNNNNN`. Internal Orders carry no Customer and no prices."""

    __tablename__ = "concrete_order"
    __table_args__ = (
        CheckConstraint("km between 0 and 500", name="concrete_order_km_range"),
        CheckConstraint("quantity_m3 > 0", name="concrete_order_quantity_positive"),
        CheckConstraint("discount_pct between 0 and 100", name="concrete_order_discount_range"),
        CheckConstraint(
            "(kind = 'sale' and customer_id is not null and total_ttc is not null and internal_recipient is null)"
            " or (kind = 'internal' and customer_id is null and total_ttc is null"
            " and internal_recipient is not null)",
            name="concrete_order_kind_fields",
        ),
        Index("ix_concrete_order_plant_status_created", "plant_id", "status", "created_at"),
        Index("ix_concrete_order_customer", "customer_id"),
        Index("ix_concrete_order_pump_vehicle_id", "pump_vehicle_id"),
    )

    number: Mapped[str] = mapped_column(String(24), unique=True)
    plant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plant.id"))
    kind: Mapped[OrderKind] = mapped_column(Enum(OrderKind, name="order_kind", values_callable=_values))
    customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customer.id"))
    internal_recipient: Mapped[str | None] = mapped_column(String(120))
    destination: Mapped[str] = mapped_column(String(200))
    commune_code: Mapped[int | None] = mapped_column(Integer, index=True)  # official code; None before 0021
    km: Mapped[int]
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("product.id"))
    admixture_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admixture.id"))
    with_pump: Mapped[bool]
    pump_vehicle_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("vehicle.id"))
    collected: Mapped[bool]
    quantity_m3: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    # Copy of the Price List in force when the Order was taken (null for Internal Orders).
    price_list_id: Mapped[uuid.UUID | None]
    product_m3: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    admixture_m3: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    transport_km: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    pump_m3: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    pump_km: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    unit_price_ht: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    pump_travel_ht: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    total_ht: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    vat: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    total_ttc: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    discount_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal(0), server_default="0")
    vat_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    status: Mapped[OrderStatus] = mapped_column(Enum(OrderStatus, name="order_status", values_callable=_values))
    # Snapshots of who acted; no foreign keys so Orders read the same after renames/deletions.
    created_by: Mapped[uuid.UUID] = mapped_column(info=refers_to(USERS))
    created_by_name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(info=refers_to(USERS))
    confirmed_by_name: Mapped[str | None] = mapped_column(String(120))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(info=refers_to(USERS))
    cancel_reason: Mapped[str | None] = mapped_column(String(500))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    plant: Mapped[Plant] = relationship(lazy="joined")
    customer: Mapped[Customer | None] = relationship(lazy="joined")
    product: Mapped[Product] = relationship(lazy="joined")
    admixture: Mapped[Admixture | None] = relationship(lazy="joined")
    pump: Mapped[Vehicle | None] = relationship(lazy="joined")


class Withdrawal(UUIDPk, Base):
    """A truck load of concrete withdrawn from a confirmed Order."""

    __tablename__ = "withdrawal"
    __table_args__ = (
        CheckConstraint("quantity_m3 > 0", name="withdrawal_quantity_positive"),
        Index("ix_withdrawal_order_id", "order_id"),
        Index("ix_withdrawal_plant_exited", "plant_id", "exited_at"),
        Index("ix_withdrawal_vehicle_id", "vehicle_id"),
        Index("ix_withdrawal_driver_id", "driver_id"),
    )

    number: Mapped[str] = mapped_column(String(28), unique=True)
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("concrete_order.id"))
    plant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plant.id"))
    quantity_m3: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    truck: Mapped[str] = mapped_column(String(20))
    driver: Mapped[str] = mapped_column(String(80))
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("vehicle.id"))
    driver_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("driver.id"))
    status: Mapped[WithdrawalStatus] = mapped_column(
        Enum(WithdrawalStatus, name="withdrawal_status", values_callable=_values)
    )
    created_by: Mapped[uuid.UUID] = mapped_column(info=refers_to(USERS))
    created_by_name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    exited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    exited_by: Mapped[uuid.UUID | None] = mapped_column(info=refers_to(USERS))
    exited_by_name: Mapped[str | None] = mapped_column(String(120))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(info=refers_to(USERS))
    cancel_reason: Mapped[str | None] = mapped_column(String(500))
    # A pre-printed paper Delivery Note (BLP-<PLANT>-NNNNNN) entered after an outage, created already exited.
    paper: Mapped[bool] = mapped_column(default=False, server_default=text("false"))

    order: Mapped[Order] = relationship(lazy="joined")
    plant: Mapped[Plant] = relationship(lazy="joined")


class OrderIncrease(UUIDPk, Base):
    """A requested quantity increase on an Order."""

    __tablename__ = "order_increase"
    __table_args__ = (
        CheckConstraint("quantity_m3 > 0", name="order_increase_quantity_positive"),
        CheckConstraint("status in ('pending', 'confirmed', 'cancelled')", name="order_increase_status_valid"),
        Index("ix_order_increase_order_id", "order_id"),
        Index(
            "ix_order_increase_pending_unique",
            "order_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("concrete_order.id"))
    quantity_m3: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    new_quantity_m3: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    amount_ttc: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(12))
    requested_by: Mapped[uuid.UUID] = mapped_column(info=refers_to(USERS))
    requested_by_name: Mapped[str] = mapped_column(String(120))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_by: Mapped[uuid.UUID | None] = mapped_column(info=refers_to(USERS))
    decided_by_name: Mapped[str | None] = mapped_column(String(120))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    order: Mapped[Order] = relationship(lazy="joined")


class Adjustment(UUIDPk, Base):
    """A correction recorded on an exited Withdrawal: returned concrete and/or an account credit."""

    __tablename__ = "adjustment"
    __table_args__ = (
        CheckConstraint("quantity_returned_m3 >= 0", name="adjustment_quantity_returned_non_negative"),
        CheckConstraint("credit_amount >= 0", name="adjustment_credit_amount_non_negative"),
        CheckConstraint("quantity_returned_m3 > 0 or credit_amount > 0", name="adjustment_not_empty"),
        Index("ix_adjustment_order_id", "order_id"),
        Index("ix_adjustment_withdrawal_id", "withdrawal_id"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("concrete_order.id"))
    withdrawal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("withdrawal.id"))
    quantity_returned_m3: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=Decimal(0), server_default="0")
    credit_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal(0), server_default="0")
    reason: Mapped[str] = mapped_column(String(500))
    manager_id: Mapped[uuid.UUID] = mapped_column(info=refers_to(USERS))
    manager_name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    order: Mapped[Order] = relationship(lazy="joined")
    withdrawal: Mapped[Withdrawal] = relationship(lazy="joined")
