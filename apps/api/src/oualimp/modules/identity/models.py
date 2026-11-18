from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, Column, DateTime, Enum, ForeignKey, Numeric, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from oualimp.db import Base, Timestamps, UUIDPk


class Role(StrEnum):
    COMMERCIAL_AGENT = "commercial_agent"
    CASHIER = "cashier"
    GATE_GUARD = "gate_guard"
    MANAGER = "manager"
    ADMIN = "admin"


user_plant = Table(
    "user_plant",
    Base.metadata,
    Column("user_id", ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True),
    Column("plant_id", ForeignKey("plant.id", ondelete="RESTRICT"), primary_key=True),
)


class Plant(UUIDPk, Timestamps, Base):
    __tablename__ = "plant"
    __table_args__ = (CheckConstraint("code ~ '^[A-Z0-9]{1,6}$'", name="plant_code_format"),)

    code: Mapped[str] = mapped_column(String(6), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(default=True)


class User(UUIDPk, Timestamps, Base):
    __tablename__ = "app_user"

    username: Mapped[str] = mapped_column(String(64), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(
        Enum(Role, name="role", values_callable=lambda e: [m.value for m in e])
    )
    active: Mapped[bool] = mapped_column(default=True)
    failed_logins: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    plants: Mapped[list[Plant]] = relationship(secondary=user_plant, order_by=Plant.code)


class RoleCeiling(Base):
    """What each role may grant: the highest Credit Limit (DZD) and the highest discount (%).
    NULL means unlimited (the Admin row)."""

    __tablename__ = "role_ceiling"

    role: Mapped[Role] = mapped_column(
        Enum(Role, name="role", values_callable=lambda e: [m.value for m in e], create_type=False),
        primary_key=True,
    )
    credit_limit_max: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    discount_max_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
