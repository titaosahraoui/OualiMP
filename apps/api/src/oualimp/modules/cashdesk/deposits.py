"""Deposits at the cash desk. Services never commit; the caller owns the transaction."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, day_bounds_utc, now_utc
from oualimp.modules.accounts import AccountEntry, EntryKind, balance, lock_account, post_entry
from oualimp.modules.audit import record_event
from oualimp.modules.cashdesk.available import ZERO, free_money, is_free
from oualimp.modules.cashdesk.closings import is_closed, lock_cashier
from oualimp.modules.cashdesk.errors import CashdeskError
from oualimp.modules.cashdesk.models import Deposit, DepositMethod
from oualimp.modules.customers import get_customer
from oualimp.modules.identity import CurrentUser, Role
from oualimp.modules.numbering import next_number
from oualimp.money import to_str

# Lock order for every path that touches money (Deposits here, Payment Confirmation in confirmations.py,
# Orders in concrete), to avoid deadlocks: cashier (`lock_cashier`) -> order row (concrete `open_charge`) ->
# Customer account (`lock_account`) -> number counter (`next_number`) -> audit; a row of the cash desk's own
# (Order Payment, Refund) comes after the order row and before the account. Never lock an Order after
# an account. The account lock comes before the company-wide number counter so a slow account holder
# never stalls Receipt numbering for everyone.

NEEDS_REFERENCE = {DepositMethod.CHEQUE, DepositMethod.TRANSFER, DepositMethod.BANK_DEPOSIT}
NEEDS_BANK = {DepositMethod.CHEQUE, DepositMethod.BANK_DEPOSIT}


def sees_all(actor: CurrentUser) -> bool:
    """Everyone but a Cashier (Manager, Admin) sees every Cashier's Deposits."""
    return actor.role is not Role.CASHIER


def record_deposit(
    db: Session,
    *,
    customer_id: uuid.UUID,
    method: DepositMethod,
    amount: Decimal,
    reference: str | None,
    bank: str | None,
    note: str | None,
    actor: CurrentUser,
) -> Deposit:
    # Validate everything before taking a number, so a refusal never leaves a gap.
    customer = get_customer(db, customer_id)  # raises CustomerError("customer_not_found")
    if not customer.active:
        raise CashdeskError("customer_inactive")
    if method in NEEDS_REFERENCE and reference is None:
        raise CashdeskError("reference_required")
    if method in NEEDS_BANK and bank is None:
        raise CashdeskError("bank_required")

    at = now_utc()
    lock_cashier(db, actor.id)  # serialise with close_cash_desk
    lock_account(db, customer.id)  # before the number counter: see the lock order above
    if is_closed(db, actor.id, algiers_day(at)):
        raise CashdeskError("cash_desk_closed")
    deposit = Deposit(
        number=next_number(db, "RC", at=at),
        customer_id=customer.id,
        method=method,
        amount=amount,
        reference=reference,
        bank=bank,
        note=note,
        cashier_id=actor.id,
        cashier_name=actor.full_name,
        at=at,
    )
    db.add(deposit)
    db.flush()
    post_entry(
        db,
        customer_id=customer.id,
        kind=EntryKind.DEPOSIT,
        amount=amount,
        actor=actor,
        label=deposit.number,
        ref_type="deposit",
        ref_id=deposit.id,
    )
    return deposit


def _can_take_back(db: Session, deposit: Deposit, actor: CurrentUser) -> bool:
    """A top-up is cancelled only while its money is still free (`is_free`). An Admin may also cancel one
    whose money went against a Debt: the Customer goes back to the Debt they had just before the top-up,
    and no further. So the balance does not end below what it was then, and the free money (balance less
    payments toward unconfirmed charges and held money) does not end below that Debt either: money
    committed to an Order or held for the Customer (a Refund Decision, a queued cash Refund) is never
    taken back (issue #101). Without a Debt before the top-up this is `is_free` again."""
    if is_free(db, deposit.customer_id, deposit.amount):
        return True
    if actor.role is not Role.ADMIN:
        return False
    entry_seq = db.scalar(
        select(AccountEntry.seq).where(
            AccountEntry.kind == EntryKind.DEPOSIT,
            AccountEntry.ref_type == "deposit",
            AccountEntry.ref_id == deposit.id,
        )
    )
    after = balance(db, deposit.customer_id) - deposit.amount
    prior = balance(db, deposit.customer_id, before=entry_seq)
    debt_before = min(prior, ZERO)
    return after >= prior and free_money(db, deposit.customer_id) - deposit.amount >= debt_before


def get_deposit(db: Session, deposit_id: uuid.UUID, actor: CurrentUser) -> Deposit:
    """A Cashier only sees their own Deposits; another's is reported as not found."""
    deposit = db.get(Deposit, deposit_id)
    if deposit is None or (not sees_all(actor) and deposit.cashier_id != actor.id):
        raise CashdeskError("deposit_not_found")
    return deposit


def list_deposits(db: Session, actor: CurrentUser, *, day: date, customer_id: uuid.UUID | None = None) -> list[Deposit]:
    start, end = day_bounds_utc(day)
    stmt = select(Deposit).where(Deposit.at >= start, Deposit.at < end)
    if not sees_all(actor):
        stmt = stmt.where(Deposit.cashier_id == actor.id)
    if customer_id is not None:
        stmt = stmt.where(Deposit.customer_id == customer_id)
    return list(db.scalars(stmt.order_by(Deposit.at, Deposit.number)))


def cancel_deposit(db: Session, deposit_id: uuid.UUID, *, reason: str, actor: CurrentUser) -> Deposit:
    """Cancel by reversal: the Deposit stays, its number is never reused, the ledger gets a negative entry."""
    if actor.role is Role.CASHIER:
        lock_cashier(db, actor.id)  # first in the lock order; serialises with close_cash_desk
    deposit = db.scalar(select(Deposit).where(Deposit.id == deposit_id).with_for_update(of=Deposit))
    if deposit is None or (actor.role is Role.CASHIER and deposit.cashier_id != actor.id):
        raise CashdeskError("deposit_not_found")  # another Cashier's Deposit is not revealed, as for the Receipt
    lock_account(db, deposit.customer_id)
    if actor.role is Role.CASHIER:
        today = algiers_day(now_utc())
        if algiers_day(deposit.at) != today or is_closed(db, actor.id, today):
            raise CashdeskError("cancel_not_allowed")
    if deposit.cancelled_at is not None:
        raise CashdeskError("already_cancelled")
    if not _can_take_back(db, deposit, actor):  # under the account lock above
        raise CashdeskError("top_up_in_use")

    deposit.cancelled_at = now_utc()
    deposit.cancelled_by = actor.id
    deposit.cancel_reason = reason
    db.flush()
    post_entry(
        db,
        customer_id=deposit.customer_id,
        kind=EntryKind.REVERSAL,
        amount=-deposit.amount,
        actor=actor,
        label=deposit.number,
        ref_type="deposit",
        ref_id=deposit.id,
        note=reason,
    )
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="deposit.cancelled",
        entity_type="deposit",
        entity_id=deposit.id,
        data={
            "number": deposit.number,
            "amount": to_str(deposit.amount),
            "method": deposit.method.value,
            "customer_id": str(deposit.customer_id),
            "reason": reason,
        },
    )
    return deposit
