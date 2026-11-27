"""Overrides (ADR 0004): the only way to confirm an Order with an unpaid remainder, which becomes Debt.
Services never commit; the caller owns the transaction.

The Cashier requests one for what is left to pay on an Order's current charge; an Admin approves or
refuses it in the À valider inbox, or grants one directly from the Order. Admins only: route guards
enforce the role. Every step is audited (requested, granted, refused; used in confirmations.py).
Lock order: order row (`current_charge`) -> override_request row -> audit."""

import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from oualimp.clock import now_utc
from oualimp.modules.accounts import balance
from oualimp.modules.audit import record_event
from oualimp.modules.cashdesk.confirmations import amount_paid, pending_request, unused_override
from oualimp.modules.cashdesk.errors import CashdeskError
from oualimp.modules.cashdesk.models import (
    Override,
    OverrideRequest,
    OverrideRequestStatus,
    RefundDecision,
    RefundDecisionStatus,
)
from oualimp.modules.concrete import Charge, current_charge
from oualimp.modules.customers import get_customer
from oualimp.modules.identity import CurrentUser
from oualimp.modules.notifications import notify_admins
from oualimp.money import to_str


@dataclass(frozen=True)
class InboxItem:
    request: OverrideRequest
    balance: Decimal

    @property
    def debt(self) -> Decimal:
        return max(Decimal("0.00"), -self.balance)


def _open(db: Session, order_id: uuid.UUID, actor: CurrentUser) -> tuple[Charge, Decimal]:
    """Lock the Order and return its current charge with what is left to pay on it."""
    charge = current_charge(db, order_id, actor)  # serialises with confirmations, requests and grants
    if get_customer(db, charge.order.customer_id).occasional:
        raise CashdeskError("occasional_override_forbidden")  # a Walk-in pays in full: no Debt
    left = charge.amount - amount_paid(db, charge.order.id, charge.increase_id)
    if left <= 0:
        raise CashdeskError("nothing_left_to_pay")
    return charge, left


def request_override(db: Session, order_id: uuid.UUID, *, actor: CurrentUser) -> OverrideRequest:
    """The Cashier asks an Admin for an Override covering what is left to pay now."""
    charge, left = _open(db, order_id, actor)
    order = charge.order
    if unused_override(db, order.id) is not None:
        raise CashdeskError("override_exists")
    if pending_request(db, order.id) is not None:
        raise CashdeskError("override_request_exists")
    req = OverrideRequest(
        order_id=order.id,
        increase_id=charge.increase_id,
        order_number=order.number,
        customer_id=order.customer_id,
        charge_ttc=charge.amount,
        paid=charge.amount - left,
        remainder=left,
        status=OverrideRequestStatus.PENDING,
        requested_by=actor.id,
        requested_by_name=actor.full_name,
        requested_at=now_utc(),
    )
    try:
        with db.begin_nested():
            db.add(req)
            db.flush()
    except IntegrityError:  # the partial unique index; unreachable while the order lock is held
        raise CashdeskError("override_request_exists") from None
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="override.requested",
        entity_type="override_request",
        entity_id=req.id,
        data={"number": order.number, "remainder": to_str(left)},
    )
    notify_admins(db, kind="override_requested", reference=order.number, plant_code=order.plant.code)
    return req


def _grant(
    db: Session, charge: Charge, left: Decimal, *, reason: str, actor: CurrentUser, req: OverrideRequest | None
) -> Override:
    order = charge.order
    if unused_override(db, order.id) is not None:
        raise CashdeskError("override_exists")
    current = balance(db, order.customer_id)  # a snapshot for the record; the confirmation re-reads it
    remainder = left if req is None else req.remainder
    override = Override(
        order_id=order.id,
        customer_id=order.customer_id,
        approved_by=actor.id,
        approved_by_name=actor.full_name,
        reason=reason,
        balance_at_grant=current,
        remainder=remainder,
        created_at=now_utc(),
    )
    try:
        with db.begin_nested():
            db.add(override)
            db.flush()
    except IntegrityError:  # the partial unique index; unreachable while the order lock is held
        raise CashdeskError("override_exists") from None
    if req is not None:
        req.decide(OverrideRequestStatus.APPROVED, by=actor.id, by_name=actor.full_name, at=now_utc(), reason=reason)
        req.override_id = override.id
        db.flush()
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="override.granted",
        entity_type="override",
        entity_id=override.id,
        data={
            "number": order.number,
            "customer_id": str(order.customer_id),
            "remainder": to_str(remainder),
            "balance": to_str(current),
            "reason": reason,
            "request_id": None if req is None else str(req.id),
        },
    )
    return override


def grant_override(db: Session, order_id: uuid.UUID, *, reason: str, actor: CurrentUser) -> Override:
    """An Admin's direct Override for what is left to pay now; settles the Order's pending request."""
    charge, left = _open(db, order_id, actor)
    return _grant(db, charge, left, reason=reason, actor=actor, req=pending_request(db, charge.order.id))


def _lock_request(db: Session, request_id: uuid.UUID) -> OverrideRequest | None:
    stmt = select(OverrideRequest).where(OverrideRequest.id == request_id).with_for_update(of=OverrideRequest)
    return db.scalar(stmt.execution_options(populate_existing=True))


def _pending(db: Session, request_id: uuid.UUID, actor: CurrentUser) -> tuple[OverrideRequest, Charge, Decimal]:
    req = db.get(OverrideRequest, request_id)
    if req is None:
        raise CashdeskError("override_request_not_found")
    if req.status is not OverrideRequestStatus.PENDING:  # decided, or its Order no longer waits
        raise CashdeskError("override_request_not_pending")
    charge, left = _open(db, req.order_id, actor)  # the Order lock first, then re-read the request
    req = _lock_request(db, request_id)
    if req.status is not OverrideRequestStatus.PENDING:
        raise CashdeskError("override_request_not_pending")
    if left > req.remainder:  # e.g. a payment cancelled since: refuse it, the Cashier asks again
        raise CashdeskError("override_request_outdated")
    return req, charge, left


def approve_request(db: Session, request_id: uuid.UUID, *, reason: str, actor: CurrentUser) -> Override:
    req, charge, left = _pending(db, request_id, actor)
    return _grant(db, charge, left, reason=reason, actor=actor, req=req)


def refuse_request(db: Session, request_id: uuid.UUID, *, reason: str, actor: CurrentUser) -> OverrideRequest:
    req = _lock_request(db, request_id)
    if req is None:
        raise CashdeskError("override_request_not_found")
    if req.status is not OverrideRequestStatus.PENDING:
        raise CashdeskError("override_request_not_pending")
    req.decide(OverrideRequestStatus.REFUSED, by=actor.id, by_name=actor.full_name, at=now_utc(), reason=reason)
    db.flush()
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="override.refused",
        entity_type="override_request",
        entity_id=req.id,
        data={"number": req.order_number, "reason": reason},
    )
    return req


def inbox(db: Session) -> list[InboxItem]:
    """Pending Override requests, oldest first, with each Customer's balance now."""
    stmt = (
        select(OverrideRequest)
        .where(OverrideRequest.status == OverrideRequestStatus.PENDING)
        .order_by(OverrideRequest.requested_at)
    )
    return [InboxItem(request=r, balance=balance(db, r.customer_id)) for r in db.scalars(stmt)]


def pending_approvals_count(db: Session) -> int:
    """What waits in the Admin's À valider inbox: pending Override requests (`inbox`) plus pending Refund
    Decisions (`list_pending_decisions`), counted the same way."""
    requests = select(func.count()).where(OverrideRequest.status == OverrideRequestStatus.PENDING)
    decisions = select(func.count()).where(RefundDecision.status == RefundDecisionStatus.PENDING)
    return db.scalar(requests.select_from(OverrideRequest)) + db.scalar(decisions.select_from(RefundDecision))
