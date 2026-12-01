import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from oualimp.db import Base, UUIDPk
from oualimp.modules.customers import Customer
from oualimp.references import USERS, refers_to


class DepositMethod(StrEnum):
    CASH = "cash"
    CHEQUE = "cheque"
    TRANSFER = "transfer"
    CARD = "card"
    BANK_DEPOSIT = "bank_deposit"


class Deposit(UUIDPk, Base):
    """Money received from a Customer at the cash desk; its Receipt number is `number` (RC-YYYY-NNNNNN)."""

    __tablename__ = "deposit"
    __table_args__ = (
        CheckConstraint("amount > 0", name="deposit_amount_positive"),
        Index("ix_deposit_cashier_at", "cashier_id", "at"),
    )

    number: Mapped[str] = mapped_column(String(20), unique=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customer.id"))
    method: Mapped[DepositMethod] = mapped_column(
        Enum(DepositMethod, name="deposit_method", values_callable=lambda e: [m.value for m in e])
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    reference: Mapped[str | None] = mapped_column(String(40))
    bank: Mapped[str | None] = mapped_column(String(80))
    note: Mapped[str | None] = mapped_column(String(500))
    # Snapshot of the Cashier; no foreign key so Receipts read the same after renames/deletions.
    cashier_id: Mapped[uuid.UUID] = mapped_column(info=refers_to(USERS))
    cashier_name: Mapped[str] = mapped_column(String(120))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(info=refers_to(USERS))
    cancel_reason: Mapped[str | None] = mapped_column(String(500))

    customer: Mapped[Customer] = relationship(lazy="joined")


class OrderPaymentMethod(StrEnum):
    CASH = "cash"
    CHEQUE = "cheque"
    INTERNAL = "internal"  # Internal Orders only: amount 0, no Customer, no ledger entry
    ACCOUNT_DEBIT = "account_debit"  # from the available balance; posts no ledger entry


class OrderPayment(UUIDPk, Base):
    """Money received for one Order awaiting payment, or one pending quantity increase (`increase_id`).
    Shares the Receipt series with Deposits (`number`). The payment that leaves nothing to pay confirms
    the Order. No foreign key to concrete's tables (see Override)."""

    __tablename__ = "order_payment"
    __table_args__ = (
        CheckConstraint("amount > 0 or (method = 'internal' and amount = 0)", name="order_payment_amount_positive"),
        CheckConstraint(
            "(method = 'internal' and customer_id is null and internal_recipient is not null)"
            " or (method <> 'internal' and customer_id is not null and internal_recipient is null)",
            name="order_payment_internal_no_customer",
        ),
        Index("ix_order_payment_order", "order_id", "increase_id"),
        Index("ix_order_payment_cashier_at", "cashier_id", "at"),
    )

    number: Mapped[str] = mapped_column(String(20), unique=True)
    order_id: Mapped[uuid.UUID]
    increase_id: Mapped[uuid.UUID | None]
    order_number: Mapped[str] = mapped_column(String(32))
    customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customer.id"))
    internal_recipient: Mapped[str | None] = mapped_column(String(120))  # snapshot, Internal payments only
    method: Mapped[OrderPaymentMethod] = mapped_column(
        Enum(OrderPaymentMethod, name="order_payment_method", values_callable=lambda e: [m.value for m in e])
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    # Snapshots for the Receipt: what was payable and what was left after this payment.
    charge_ttc: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    left_after: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    reference: Mapped[str | None] = mapped_column(String(40))
    bank: Mapped[str | None] = mapped_column(String(80))
    cashier_id: Mapped[uuid.UUID] = mapped_column(info=refers_to(USERS))
    cashier_name: Mapped[str] = mapped_column(String(120))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(info=refers_to(USERS))
    cancel_reason: Mapped[str | None] = mapped_column(String(500))

    customer: Mapped[Customer | None] = relationship(lazy="joined")

    @property
    def payer_name(self) -> str:
        """The Customer, or the Internal Order's recipient."""
        return self.customer.display_name if self.customer is not None else self.internal_recipient or ""


class CashClosing(UUIDPk, Base):
    """A Cashier's end-of-day count; final for that Cashier and Algiers day."""

    __tablename__ = "cash_closing"
    __table_args__ = (UniqueConstraint("cashier_id", "day", name="cash_closing_cashier_day_key"),)

    cashier_id: Mapped[uuid.UUID] = mapped_column(info=refers_to(USERS))
    cashier_name: Mapped[str] = mapped_column(String(120))
    day: Mapped[date] = mapped_column(Date)
    expected_cash: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    # What expected_cash is made of (ADR 0004): cash Top-ups + cash Order Payments - cash Refunds paid.
    cash_top_ups: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    cash_order_payments: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    cash_refunds: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    # Cheques (Top-ups and Order Payments) are taken to the bank, not counted in the drawer.
    cheque_count: Mapped[int]
    cheque_total: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    counted_cash: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    difference: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    note: Mapped[str | None] = mapped_column(String(500))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Override(UUIDPk, Base):
    """An Admin's one-off approval letting one Order be confirmed with an unpaid remainder (at most
    `remainder`), which becomes Debt. The next confirmation of that Order consumes it (`used_at`).

    No foreign key to `concrete_order`: cashdesk never reads concrete's tables; the id comes from concrete's
    pending charge (`current_charge`)."""

    __tablename__ = "override"
    __table_args__ = (
        Index("override_order_unused_key", "order_id", unique=True, postgresql_where=text("used_at is null")),
    )

    order_id: Mapped[uuid.UUID]
    customer_id: Mapped[uuid.UUID]
    # Snapshot of the approver; no foreign key so the record reads the same after renames/deletions.
    approved_by: Mapped[uuid.UUID] = mapped_column(info=refers_to(USERS))
    approved_by_name: Mapped[str] = mapped_column(String(120))
    reason: Mapped[str] = mapped_column(String(500))
    balance_at_grant: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    # What is left to pay that it covers; None on Overrides granted before Override requests existed.
    remainder: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    debt_after: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    # Set when the Override expired unused because Overrides became Admin-only (migrations 0025/0029);
    # an Override voided by a close or cancel has `used_at` with neither `debt_after` nor this.
    expired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OverrideRequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REFUSED = "refused"
    VOIDED = "voided"  # the Order was confirmed, cancelled or closed before an Admin decided


class OverrideRequest(UUIDPk, Base):
    """A Cashier's request for an Override covering what is left to pay on one Order's current charge
    (the Order itself or its pending increase), decided by an Admin in the À valider inbox.
    No foreign key to concrete's tables (see Override)."""

    __tablename__ = "override_request"
    __table_args__ = (
        CheckConstraint("remainder > 0", name="override_request_remainder_positive"),
        Index(
            "override_request_order_pending_key",
            "order_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    order_id: Mapped[uuid.UUID]
    increase_id: Mapped[uuid.UUID | None]
    order_number: Mapped[str] = mapped_column(String(32))
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customer.id"))
    # Snapshots at request time: what was payable, already paid, and left to pay.
    charge_ttc: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    paid: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    remainder: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    status: Mapped[OverrideRequestStatus] = mapped_column(
        Enum(OverrideRequestStatus, name="override_request_status", values_callable=lambda e: [m.value for m in e])
    )
    requested_by: Mapped[uuid.UUID] = mapped_column(info=refers_to(USERS))
    requested_by_name: Mapped[str] = mapped_column(String(120))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(info=refers_to(USERS))
    decided_by_name: Mapped[str | None] = mapped_column(String(120))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_reason: Mapped[str | None] = mapped_column(String(500))
    override_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("override.id"))

    customer: Mapped[Customer] = relationship(lazy="joined")

    def decide(
        self, status: OverrideRequestStatus, *, by: uuid.UUID, by_name: str, at: datetime, reason: str | None = None
    ) -> None:
        """Close the request (approved, refused or voided), recording who and when."""
        self.status = status
        self.decided_by = by
        self.decided_by_name = by_name
        self.decided_at = at
        self.decision_reason = reason


class RefundSource(StrEnum):
    REDUCTION = "reduction"
    CLOSE_EARLY = "close_early"
    CANCELLATION = "cancellation"
    ADJUSTMENT = "adjustment"


class RefundDecisionStatus(StrEnum):
    PENDING = "pending"
    ACCOUNT_CREDIT = "account_credit"
    CASH_REFUND = "cash_refund"


class RefundDecision(UUIDPk, Base):
    """Money going back to a Customer (reduction, early close, cancellation of paid Order, or adjustment)
    held until an Admin chooses credit to the Customer Account or a cash Refund (ADR 0004)."""

    __tablename__ = "refund_decision"
    __table_args__ = (
        CheckConstraint("amount > 0", name="refund_decision_amount_positive"),
        Index("ix_refund_decision_customer_status", "customer_id", "status"),
    )

    order_id: Mapped[uuid.UUID]
    order_number: Mapped[str] = mapped_column(String(32))
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customer.id"))
    source: Mapped[RefundSource] = mapped_column(
        Enum(RefundSource, name="refund_source", values_callable=lambda e: [m.value for m in e])
    )
    ref_type: Mapped[str | None] = mapped_column(String(32))
    ref_id: Mapped[uuid.UUID | None]
    label: Mapped[str | None] = mapped_column(String(32))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[RefundDecisionStatus] = mapped_column(
        Enum(RefundDecisionStatus, name="refund_decision_status", values_callable=lambda e: [m.value for m in e])
    )
    created_by: Mapped[uuid.UUID] = mapped_column(info=refers_to(USERS))
    created_by_name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(info=refers_to(USERS))
    decided_by_name: Mapped[str | None] = mapped_column(String(120))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    customer: Mapped[Customer] = relationship(lazy="joined")

    def decide(self, status: RefundDecisionStatus, *, by: uuid.UUID, by_name: str, at: datetime) -> None:
        """Record the Admin's decision on this Refund Decision."""
        self.status = status
        self.decided_by = by
        self.decided_by_name = by_name
        self.decided_at = at


class Refund(UUIDPk, Base):
    """Cash Refund queued for payout by a Cashier after an Admin's Refund Decision (ADR 0004)."""

    __tablename__ = "refund"
    __table_args__ = (
        CheckConstraint("amount > 0", name="refund_amount_positive"),
        Index("ix_refund_paid_at", "paid_at"),
        Index("ix_refund_customer_paid", "customer_id", "paid_at"),
    )

    decision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("refund_decision.id"), unique=True)
    order_id: Mapped[uuid.UUID]
    order_number: Mapped[str] = mapped_column(String(32))
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customer.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    number: Mapped[str | None] = mapped_column(String(20), unique=True)
    cashier_id: Mapped[uuid.UUID | None] = mapped_column(info=refers_to(USERS))
    cashier_name: Mapped[str | None] = mapped_column(String(120))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    customer: Mapped[Customer] = relationship(lazy="joined")
    decision: Mapped[RefundDecision] = relationship(lazy="joined")
