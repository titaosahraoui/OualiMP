import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Enum, ForeignKey, Identity, Index, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from oualimp.db import Base, UUIDPk
from oualimp.references import USERS, refers_to


class EntryKind(StrEnum):
    OPENING_BALANCE = "opening_balance"
    DEPOSIT = "deposit"
    ORDER_CHARGE = "order_charge"
    ORDER_CREDIT = "order_credit"
    ORDER_PAYMENT = "order_payment"
    ADJUSTMENT = "adjustment"
    REFUND = "refund"
    REVERSAL = "reversal"


class AccountEntry(UUIDPk, Base):
    """One immutable line of a Customer Account (ADR 0004). Append-only, enforced by a DB trigger."""

    __tablename__ = "account_entry"
    __table_args__ = (
        CheckConstraint("amount <> 0", name="account_entry_amount_non_zero"),
        CheckConstraint("kind <> 'deposit' or amount > 0", name="account_entry_deposit_positive"),
        CheckConstraint("kind <> 'order_charge' or amount < 0", name="account_entry_charge_negative"),
        CheckConstraint("kind <> 'order_credit' or amount > 0", name="account_entry_credit_positive"),
        CheckConstraint("kind <> 'order_payment' or amount > 0", name="account_entry_order_payment_positive"),
        CheckConstraint("kind <> 'refund' or amount < 0", name="account_entry_refund_negative"),
        Index("ix_account_entry_customer_seq", "customer_id", "seq"),
    )

    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=True), unique=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customer.id"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    kind: Mapped[EntryKind] = mapped_column(
        Enum(EntryKind, name="account_entry_kind", values_callable=lambda e: [m.value for m in e])
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    label: Mapped[str | None] = mapped_column(String(32))
    ref_type: Mapped[str | None] = mapped_column(String(32))
    ref_id: Mapped[uuid.UUID | None]
    # Snapshot of who acted; no foreign key so the ledger reads the same after renames/deletions.
    actor_id: Mapped[uuid.UUID | None] = mapped_column(info=refers_to(USERS))
    actor_name: Mapped[str | None] = mapped_column(String(64))
    note: Mapped[str | None] = mapped_column(String(500))
