import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, now_utc
from oualimp.db import get_db
from oualimp.modules.accounts import balance
from oualimp.modules.cashdesk import closings, confirmations, deposits as service
from oualimp.modules.cashdesk.deposits import CashdeskError
from oualimp.modules.cashdesk.models import CashClosing, Deposit, Override
from oualimp.modules.cashdesk.schemas import (
    CancelIn,
    ClosingIn,
    ClosingOut,
    ClosingPreviewOut,
    ConfirmationOut,
    DepositIn,
    DepositOut,
    OverrideIn,
    OverrideOut,
    PaymentPreviewOut,
    ReceiptCustomer,
    ReceiptOut,
)
from oualimp.modules.concrete import ConcreteError, OrderIncrease
from oualimp.modules.customers import CustomerError
from oualimp.modules.identity import CurrentUser, Role, require_roles
from oualimp.money import to_str

deposits_router = APIRouter(prefix="/deposits", tags=["cashdesk"])
closings_router = APIRouter(prefix="/cash-closings", tags=["cashdesk"])
orders_router = APIRouter(prefix="/orders", tags=["cashdesk"])
increases_router = APIRouter(prefix="/order-increases", tags=["cashdesk"])
router = APIRouter()
router.include_router(deposits_router)
router.include_router(closings_router)
router.include_router(orders_router)
router.include_router(increases_router)

STATUS = {
    "customer_not_found": 404,
    "deposit_not_found": 404,
    "already_cancelled": 409,
    "cash_desk_closed": 409,
    "cancel_not_allowed": 403,
    "already_closed": 409,
    "order_not_found": 404,  # concrete's, surfaced unchanged
    "order_not_awaiting_confirmation": 409,
    "override_exists": 409,
    "credit_limit_exceeded": 409,
    "increase_not_found": 404,
    "increase_not_pending": 409,
    "not_sale": 422,
}

CASHIER = Depends(require_roles(Role.CASHIER))
DESK = Depends(require_roles(Role.CASHIER, Role.MANAGER))
MANAGERS = Depends(require_roles(Role.MANAGER))


def http_error(e: CashdeskError | CustomerError | ConcreteError) -> HTTPException:
    return HTTPException(STATUS.get(e.code, 422), e.code)


def out(d: Deposit, *, balance_after: Decimal | None = None) -> DepositOut:
    return DepositOut(
        id=d.id,
        number=d.number,
        at=d.at,
        customer_id=d.customer_id,
        customer_name=d.customer.display_name,
        method=d.method,
        amount=d.amount,
        reference=d.reference,
        bank=d.bank,
        note=d.note,
        cashier_name=d.cashier_name,
        cancelled_at=d.cancelled_at,
        cancel_reason=d.cancel_reason,
        balance_after=None if balance_after is None else to_str(balance_after),
    )


@deposits_router.post("", status_code=201, responses={403: {}, 404: {}, 409: {}, 422: {}})
def record_deposit(body: DepositIn, db: Session = Depends(get_db), me: CurrentUser = CASHIER) -> DepositOut:
    try:
        deposit = service.record_deposit(db, **body.model_dump(), actor=me)
    except (CashdeskError, CustomerError) as e:
        raise http_error(e) from None
    current = balance(db, deposit.customer_id)
    db.commit()
    return out(deposit, balance_after=current)


@deposits_router.get("", responses={403: {}, 422: {}})
def list_deposits(
    day: date | None = None,
    customer_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
    me: CurrentUser = DESK,
) -> list[DepositOut]:
    rows = service.list_deposits(db, me, day=day or algiers_day(now_utc()), customer_id=customer_id)
    return [out(d) for d in rows]


@deposits_router.get("/{deposit_id}/receipt", responses={404: {}})
def receipt(
    deposit_id: uuid.UUID, request: Request, db: Session = Depends(get_db), me: CurrentUser = DESK
) -> ReceiptOut:
    try:
        d = service.get_deposit(db, deposit_id, me)
    except CashdeskError as e:
        raise http_error(e) from None
    c = d.customer
    return ReceiptOut(
        company_name=request.app.state.settings.company_name,
        number=d.number,
        at=d.at,
        customer=ReceiptCustomer(display_name=c.display_name, phone=c.phone, nif=c.nif),
        method=d.method,
        amount=d.amount,
        reference=d.reference,
        bank=d.bank,
        cashier_name=d.cashier_name,
        cancelled_at=d.cancelled_at,
    )


@deposits_router.post("/{deposit_id}/cancel", responses={403: {}, 404: {}, 409: {}, 422: {}})
def cancel_deposit(
    deposit_id: uuid.UUID, body: CancelIn, db: Session = Depends(get_db), me: CurrentUser = DESK
) -> DepositOut:
    try:
        deposit = service.cancel_deposit(db, deposit_id, reason=body.reason, actor=me)
    except CashdeskError as e:
        raise http_error(e) from None
    current = balance(db, deposit.customer_id)
    db.commit()
    return out(deposit, balance_after=current)


def closing_out(c: CashClosing) -> ClosingOut:
    return ClosingOut.model_validate(c, from_attributes=True)


@closings_router.get("/preview", responses={403: {}, 422: {}})
def preview_closing(
    day: date | None = None, db: Session = Depends(get_db), me: CurrentUser = CASHIER
) -> ClosingPreviewOut:
    day = day or algiers_day(now_utc())
    try:
        closings.check_day(day)
    except CashdeskError as e:
        raise http_error(e) from None
    expected, count = closings.expected_cash(db, me.id, day)
    existing = closings.get_closing(db, me.id, day)
    return ClosingPreviewOut(
        day=day,
        expected_cash=expected,
        cash_deposit_count=count,
        closed=None if existing is None else closing_out(existing),
    )


@closings_router.post("", status_code=201, responses={403: {}, 409: {}, 422: {}})
def close_cash_desk(body: ClosingIn, db: Session = Depends(get_db), me: CurrentUser = CASHIER) -> ClosingOut:
    try:
        closing = closings.close_cash_desk(
            db,
            day=body.day or algiers_day(now_utc()),
            counted_cash=body.counted_cash,
            note=body.note,
            actor=me,
        )
    except CashdeskError as e:
        raise http_error(e) from None
    db.commit()
    return closing_out(closing)


@closings_router.get("", responses={403: {}, 422: {}})
def list_closings(day: date | None = None, db: Session = Depends(get_db), me: CurrentUser = DESK) -> list[ClosingOut]:
    return [closing_out(c) for c in closings.list_closings(db, me, day=day or algiers_day(now_utc()))]


def override_out(o: Override) -> OverrideOut:
    return OverrideOut.model_validate(o, from_attributes=True)


def payment_preview_out(p: confirmations.PaymentPreview) -> PaymentPreviewOut:
    return PaymentPreviewOut(
        order_id=p.order_id,
        number=p.number,
        customer_id=p.customer_id,
        customer_name=p.customer_name,
        total_ttc=p.total_ttc,
        balance=p.balance,
        credit_limit=p.credit_limit,
        balance_after=p.balance_after,
        within_limit=p.within_limit,
        override=None if p.override is None else override_out(p.override),
    )


@orders_router.get("/{order_id}/payment", responses={403: {}, 404: {}, 409: {}})
def payment_preview(order_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = DESK) -> PaymentPreviewOut:
    try:
        p = confirmations.payment_preview(db, order_id, me)
    except (CashdeskError, ConcreteError) as e:
        raise http_error(e) from None
    return payment_preview_out(p)


@orders_router.post("/{order_id}/confirm-payment", responses={403: {}, 404: {}, 409: {}, 422: {}})
def confirm_payment(order_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = CASHIER) -> ConfirmationOut:
    try:
        result = confirmations.confirm_payment(db, order_id, me)
    except (CashdeskError, ConcreteError) as e:
        raise http_error(e) from None
    o = result.order
    out = ConfirmationOut(
        order_id=o.id,
        number=o.number,
        status=o.status,
        total_ttc=o.total_ttc,
        balance_after=result.balance_after,
        override_used=result.override_used,
    )
    db.commit()
    return out


@orders_router.post("/{order_id}/override", status_code=201, responses={403: {}, 404: {}, 409: {}, 422: {}})
def grant_override(
    order_id: uuid.UUID, body: OverrideIn, db: Session = Depends(get_db), me: CurrentUser = MANAGERS
) -> OverrideOut:
    try:
        override = confirmations.grant_override(db, order_id, reason=body.reason, actor=me)
    except (CashdeskError, ConcreteError) as e:
        raise http_error(e) from None
    out = override_out(override)
    db.commit()
    return out


@increases_router.get("/{id}/payment", responses={403: {}, 404: {}, 409: {}, 422: {}})
def increase_payment_preview(
    id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = DESK
) -> PaymentPreviewOut:
    try:
        p = confirmations.increase_preview(db, id, me)
    except (CashdeskError, ConcreteError) as e:
        raise http_error(e) from None
    return payment_preview_out(p)


@increases_router.post("/{id}/confirm-payment", responses={403: {}, 404: {}, 409: {}, 422: {}})
def confirm_increase(
    id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = CASHIER
) -> ConfirmationOut:
    try:
        result = confirmations.confirm_increase(db, id, me)
    except (CashdeskError, ConcreteError) as e:
        raise http_error(e) from None
    o = result.order
    inc = db.get(OrderIncrease, id)
    amount = inc.amount_ttc if inc is not None and inc.amount_ttc is not None else Decimal("0.00")
    out = ConfirmationOut(
        order_id=o.id,
        number=o.number,
        status=o.status,
        total_ttc=amount,
        balance_after=result.balance_after,
        override_used=result.override_used,
    )
    db.commit()
    return out

