from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, Enum, Index, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column

from oualimp.db import Base, Timestamps, UUIDPk


class CustomerKind(StrEnum):
    BUSINESS = "business"
    INDIVIDUAL = "individual"


class Customer(UUIDPk, Timestamps, Base):
    __tablename__ = "customer"
    __table_args__ = (
        CheckConstraint("credit_limit >= 0", name="customer_credit_limit_non_negative"),
        CheckConstraint(
            "(kind = 'individual' and name is not null) or (kind = 'business' and company_name is not null)",
            name="customer_kind_name",
        ),
        Index("customer_nif_key", "nif", unique=True, postgresql_where=text("nif is not null")),
        Index("ix_customer_occasional_phone", "phone", postgresql_where=text("occasional")),
    )

    kind: Mapped[CustomerKind] = mapped_column(
        Enum(CustomerKind, name="customer_kind", values_callable=lambda e: [m.value for m in e])
    )
    name: Mapped[str | None] = mapped_column(String(120))
    company_name: Mapped[str | None] = mapped_column(String(160))
    phone: Mapped[str | None] = mapped_column(String(16))
    nif: Mapped[str | None] = mapped_column(String(20))
    rc: Mapped[str | None] = mapped_column(String(32))
    legacy_number: Mapped[str | None] = mapped_column(String(20), unique=True)  # number in the system used before OualiMP
    credit_limit: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0", default=Decimal("0"))
    active: Mapped[bool] = mapped_column(default=True)
    # A Walk-in Customer: created from a name when an Order is taken; credit limit stays 0 until promoted.
    occasional: Mapped[bool] = mapped_column(default=False, server_default="false")

    @property
    def display_name(self) -> str:
        return (self.company_name if self.kind is CustomerKind.BUSINESS else self.name) or ""
