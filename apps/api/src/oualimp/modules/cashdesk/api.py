import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, now_utc
from oualimp.db import get_db
from oualimp.modules.accounts import balance
from oualimp.modules.concrete import OrderKind, OrderStatus, exited_m3, get_order
from oualimp.modules.cashdesk import closings, confirmations, deposits as service, order_payments, overrides, refunds
from oualimp.modules.cashdesk.models import (
    CashClosing,
    Deposit,
    DepositMethod,
    OrderPayment,
    Override,
    OverrideRequest,
    Refund,
    RefundDecision,
)
from oualimp.modules.cashdesk.schemas import (
    CancelIn,
    ClosingIn,
    ClosingOut,
    ClosingPreviewOut,
    ConfirmationOut,
    DepositIn,
    DepositOut,
    InboxItemOut,
    OrderPaymentIn,
    OrderPaymentOut,
    OrderPaymentReceiptOut,
    OrderPaymentResultOut,
    OrderSheetOut,
    OverrideIn,
    OverrideOut,
    OverrideRequestOut,
    PaymentPreviewOut,
    QueueItemOut,
    ReceiptCustomer,
    ReceiptOut,
    RefundDecisionOut,
    RefundOut,
    RefundReceiptOut,
)
from oualimp.modules.identity import CurrentUser, Role, require_roles
from oualimp.money import round_cents, to_str

deposits_router = APIRouter(prefix="/deposits", tags=["cashdesk"])
closings_router = APIRouter(prefix="/cash-closings", tags=["cashdesk"])
orders_router = APIRouter(prefix="/orders", tags=["cashdesk"])
increases_router = APIRouter(prefix="/order-increases", tags=["cashdesk"])
order_payments_router = APIRouter(prefix="/order-payments", tags=["cashdesk"])
queue_router = APIRouter(prefix="/cash-queue", tags=["cashdesk"])
override_requests_router = APIRouter(prefix="/override-requests", tags=["cashdesk"])
refund_decisions_router = APIRouter(prefix="/refund-decisions", tags=["cashdesk"])
refunds_router = APIRouter(prefix="/refunds", tags=["cashdesk"])
router = APIRouter()
router.include_router(deposits_router)
router.include_router(closings_router)
router.include_router(orders_router)
router.include_router(increases_router)
router.include_router(order_payments_router)
router.include_router(queue_router)
router.include_router(override_requests_router)
router.include_router(refund_decisions_router)
router.include_router(refunds_router)


CASHIER = Depends(require_roles(Role.CASHIER))
DESK = Depends(require_roles(Role.CASHIER, Role.MANAGER))
# Whoever may read an Order (as `GET /api/orders/{id}`) may print it.
ORDER_READERS = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.CASHIER, Role.MANAGER))
ADMIN = Depends(require_roles())  # Admin only: Overrides (ADR 0004)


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
    fields = body.model_dump() | {"method": DepositMethod(body.method)}
    deposit = service.record_deposit(db, **fields, actor=me)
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
    d = service.get_deposit(db, deposit_id, me)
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
    deposit = service.cancel_deposit(db, deposit_id, reason=body.reason, actor=me)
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
    closings.check_day(day)
    s = closings.cash_summary(db, me.id, day)
    existing = closings.get_closing(db, me.id, day)
    return ClosingPreviewOut(
        day=day,
        expected_cash=s.expected_cash,
        cash_top_ups=s.cash_top_ups,
        cash_top_up_count=s.cash_top_up_count,
        cash_order_payments=s.cash_order_payments,
        cash_order_payment_count=s.cash_order_payment_count,
        cash_refunds=s.cash_refunds,
        cash_refund_count=s.cash_refund_count,
        cheque_total=s.cheque_total,
        cheque_count=s.cheque_count,
        closed=None if existing is None else closing_out(existing),
    )


@closings_router.post("", status_code=201, responses={403: {}, 409: {}, 422: {}})
def close_cash_desk(body: ClosingIn, db: Session = Depends(get_db), me: CurrentUser = CASHIER) -> ClosingOut:
    closing = closings.close_cash_desk(
        db,
        day=body.day or algiers_day(now_utc()),
        counted_cash=body.counted_cash,
        note=body.note,
        actor=me,
    )
    db.commit()
    return closing_out(closing)


@closings_router.get("", responses={403: {}, 422: {}})
def list_closings(day: date | None = None, db: Session = Depends(get_db), me: CurrentUser = DESK) -> list[ClosingOut]:
    return [closing_out(c) for c in closings.list_closings(db, me, day=day or algiers_day(now_utc()))]


def override_out(o: Override) -> OverrideOut:
    return OverrideOut.model_validate(o, from_attributes=True)


def override_request_fields(r: OverrideRequest) -> dict:
    return {
        "id": r.id,
        "order_id": r.order_id,
        "increase_id": r.increase_id,
        "order_number": r.order_number,
        "customer_id": r.customer_id,
        "customer_name": r.customer.display_name,
        "total_ttc": r.charge_ttc,
        "paid": r.paid,
        "remainder": r.remainder,
        "status": r.status,
        "requested_by_name": r.requested_by_name,
        "requested_at": r.requested_at,
        "decided_by_name": r.decided_by_name,
        "decided_at": r.decided_at,
        "decision_reason": r.decision_reason,
    }


def override_request_out(r: OverrideRequest) -> OverrideRequestOut:
    return OverrideRequestOut(**override_request_fields(r))


def payment_preview_out(p: confirmations.PaymentPreview) -> PaymentPreviewOut:
    return PaymentPreviewOut(
        order_id=p.order_id,
        number=p.number,
        customer_id=p.customer_id,
        customer_name=p.customer_name,
        total_ttc=p.total_ttc,
        paid=p.paid,
        left_to_pay=p.left_to_pay,
        balance=p.balance,
        available_balance=p.available_balance,
        balance_after=p.balance_after,
        covered=p.covered,
        override=None if p.override is None else override_out(p.override),
        override_request=None if p.override_request is None else override_request_out(p.override_request),
    )


@orders_router.get("/{order_id}/payment", responses={403: {}, 404: {}, 409: {}})
def payment_preview(order_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = DESK) -> PaymentPreviewOut:
    p = confirmations.payment_preview(db, order_id, me)
    return payment_preview_out(p)


@orders_router.get("/{order_id}/sheet", responses={403: {}, 404: {}})
def order_sheet(
    order_id: uuid.UUID, request: Request, db: Session = Depends(get_db), me: CurrentUser = ORDER_READERS
) -> OrderSheetOut:
    o = get_order(db, order_id, me)
    # A closed Order (cancelled, or closed early) expects no more money and no more deliveries.
    closed = o.status == OrderStatus.CLOSED_EARLY
    zero = Decimal("0.00")
    left_to_deliver = zero if closed else max(zero, o.quantity_m3 - exited_m3(db, o))
    company = request.app.state.settings.company_name
    if o.kind == OrderKind.INTERNAL or o.customer is None:
        return OrderSheetOut(
            company_name=company,
            customer=None,
            concrete_ht=None,
            discount_ht=None,
            paid=None,
            returned=None,
            left_to_pay=None,
            left_to_deliver_m3=left_to_deliver,
        )
    c = o.customer
    # Closed before any delivery, the Order is worth nothing (its total is zeroed, its quantity kept):
    # the lines are zero too, so they still add up to the total.
    concrete = zero if o.total_ht == zero else round_cents(o.unit_price_ht * o.quantity_m3)
    paid = confirmations.amount_paid(db, o.id, None)
    cancelled = closed and o.cancel_reason is not None
    returned = paid if cancelled else max(zero, paid - o.total_ttc)
    return OrderSheetOut(
        company_name=company,
        customer=ReceiptCustomer(display_name=c.display_name, phone=c.phone, nif=c.nif),
        concrete_ht=concrete,
        discount_ht=concrete + o.pump_travel_ht - o.total_ht,
        paid=paid,
        returned=returned,
        left_to_pay=zero if closed else max(zero, o.total_ttc - paid),
        left_to_deliver_m3=left_to_deliver,
    )


@orders_router.post("/{order_id}/confirm-payment", responses={403: {}, 404: {}, 409: {}, 422: {}})
def confirm_payment(order_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = CASHIER) -> ConfirmationOut:
    result = confirmations.confirm_payment(db, order_id, me)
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
    order_id: uuid.UUID, body: OverrideIn, db: Session = Depends(get_db), me: CurrentUser = ADMIN
) -> OverrideOut:
    override = overrides.grant_override(db, order_id, reason=body.reason, actor=me)
    out = override_out(override)
    db.commit()
    return out


@orders_router.post("/{order_id}/override-requests", status_code=201, responses={403: {}, 404: {}, 409: {}, 422: {}})
def request_override(
    order_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = CASHIER
) -> OverrideRequestOut:
    req = overrides.request_override(db, order_id, actor=me)
    out = override_request_out(req)
    db.commit()
    return out


@override_requests_router.get("", responses={403: {}})
def override_inbox(db: Session = Depends(get_db), me: CurrentUser = ADMIN) -> list[InboxItemOut]:
    """The À valider inbox: pending Override requests, oldest first."""
    return [
        InboxItemOut(**override_request_fields(i.request), balance=i.balance, debt=i.debt) for i in overrides.inbox(db)
    ]


@override_requests_router.post("/{request_id}/approve", responses={403: {}, 404: {}, 409: {}, 422: {}})
def approve_override_request(
    request_id: uuid.UUID, body: OverrideIn, db: Session = Depends(get_db), me: CurrentUser = ADMIN
) -> OverrideOut:
    override = overrides.approve_request(db, request_id, reason=body.reason, actor=me)
    out = override_out(override)
    db.commit()
    return out


@override_requests_router.post("/{request_id}/refuse", responses={403: {}, 404: {}, 409: {}, 422: {}})
def refuse_override_request(
    request_id: uuid.UUID, body: OverrideIn, db: Session = Depends(get_db), me: CurrentUser = ADMIN
) -> OverrideRequestOut:
    req = overrides.refuse_request(db, request_id, reason=body.reason, actor=me)
    out = override_request_out(req)
    db.commit()
    return out


@increases_router.get("/{id}/payment", responses={403: {}, 404: {}, 409: {}, 422: {}})
def increase_payment_preview(id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = DESK) -> PaymentPreviewOut:
    p = confirmations.increase_preview(db, id, me)
    return payment_preview_out(p)


@increases_router.post("/{id}/confirm-payment", responses={403: {}, 404: {}, 409: {}, 422: {}})
def confirm_increase(id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = CASHIER) -> ConfirmationOut:
    result = confirmations.confirm_increase(db, id, me)
    o = result.order
    out = ConfirmationOut(
        order_id=o.id,
        number=o.number,
        status=o.status,
        total_ttc=result.amount_ttc,
        balance_after=result.balance_after,
        override_used=result.override_used,
    )
    db.commit()
    return out


def order_payment_out(p: OrderPayment) -> OrderPaymentOut:
    return OrderPaymentOut(
        id=p.id,
        number=p.number,
        at=p.at,
        order_id=p.order_id,
        increase_id=p.increase_id,
        order_number=p.order_number,
        customer_id=p.customer_id,
        customer_name=p.payer_name,
        method=p.method,
        amount=p.amount,
        charge_ttc=p.charge_ttc,
        left_after=p.left_after,
        reference=p.reference,
        bank=p.bank,
        cashier_name=p.cashier_name,
        cancelled_at=p.cancelled_at,
        cancel_reason=p.cancel_reason,
    )


def payment_result_out(result: order_payments.PaymentResult) -> OrderPaymentResultOut:
    c = result.confirmation
    confirmation = None
    if c is not None:
        confirmation = ConfirmationOut(
            order_id=c.order.id,
            number=c.order.number,
            status=c.order.status,
            total_ttc=c.amount_ttc,
            balance_after=c.balance_after,
            override_used=c.override_used,
        )
    return OrderPaymentResultOut(payment=order_payment_out(result.payment), confirmation=confirmation)


@orders_router.post("/{order_id}/payments", status_code=201, responses={403: {}, 404: {}, 409: {}, 422: {}})
def pay_order(
    order_id: uuid.UUID, body: OrderPaymentIn, db: Session = Depends(get_db), me: CurrentUser = CASHIER
) -> OrderPaymentResultOut:
    result = order_payments.record_order_payment(db, order_id=order_id, **body.model_dump(), actor=me)
    out = payment_result_out(result)
    db.commit()
    return out


@orders_router.get("/{order_id}/payments", responses={403: {}})
def list_order_payments(
    order_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = DESK
) -> list[OrderPaymentOut]:
    return [order_payment_out(p) for p in order_payments.list_order_payments(db, me, order_id=order_id)]


@increases_router.post("/{id}/payments", status_code=201, responses={403: {}, 404: {}, 409: {}, 422: {}})
def pay_increase(
    id: uuid.UUID, body: OrderPaymentIn, db: Session = Depends(get_db), me: CurrentUser = CASHIER
) -> OrderPaymentResultOut:
    result = order_payments.record_order_payment(db, increase_id=id, **body.model_dump(), actor=me)
    out = payment_result_out(result)
    db.commit()
    return out


@order_payments_router.get("", responses={403: {}, 422: {}})
def list_payments_of_day(
    day: date | None = None, db: Session = Depends(get_db), me: CurrentUser = DESK
) -> list[OrderPaymentOut]:
    return [order_payment_out(p) for p in order_payments.list_order_payments(db, me, day=day)]


@order_payments_router.post("/{payment_id}/cancel", responses={403: {}, 404: {}, 409: {}, 422: {}})
def cancel_order_payment(
    payment_id: uuid.UUID, body: CancelIn, db: Session = Depends(get_db), me: CurrentUser = CASHIER
) -> OrderPaymentOut:
    """The Cashier (own payment, today, before closing, charge unpaid) or an Admin (ADR 0004)."""
    p = order_payments.cancel_order_payment(db, payment_id, reason=body.reason, actor=me)
    out = order_payment_out(p)
    db.commit()
    return out


@order_payments_router.get("/{payment_id}/receipt", responses={404: {}})
def order_payment_receipt(
    payment_id: uuid.UUID, request: Request, db: Session = Depends(get_db), me: CurrentUser = DESK
) -> OrderPaymentReceiptOut:
    p = order_payments.get_order_payment(db, payment_id, me)
    c = p.customer
    return OrderPaymentReceiptOut(
        company_name=request.app.state.settings.company_name,
        number=p.number,
        at=p.at,
        customer=ReceiptCustomer(display_name=p.payer_name, phone=None, nif=None)
        if c is None
        else ReceiptCustomer(display_name=c.display_name, phone=c.phone, nif=c.nif),
        order_number=p.order_number,
        is_increase=p.increase_id is not None,
        charge_ttc=p.charge_ttc,
        method=p.method,
        amount=p.amount,
        left_after=p.left_after,
        reference=p.reference,
        bank=p.bank,
        cashier_name=p.cashier_name,
        cancelled_at=p.cancelled_at,
    )


@queue_router.get("", responses={403: {}})
def cash_queue(db: Session = Depends(get_db), me: CurrentUser = DESK) -> list[QueueItemOut]:
    return [
        QueueItemOut(
            order_id=i.charge.order.id,
            increase_id=i.charge.increase_id,
            number=i.charge.order.number,
            kind=i.charge.order.kind,
            plant_name=i.charge.order.plant.name,
            customer_id=i.charge.order.customer_id,
            customer_name=i.payer_name,
            since=i.charge.since,
            total_ttc=i.charge.amount,
            paid=i.paid,
            left_to_pay=i.left_to_pay,
        )
        for i in order_payments.queue(db, me)
    ]


def refund_decision_out(d: RefundDecision, *, cash_refund_allowed: bool = False) -> RefundDecisionOut:
    return RefundDecisionOut(
        id=d.id,
        order_id=d.order_id,
        order_number=d.order_number,
        customer_id=d.customer_id,
        customer_name=d.customer.display_name,
        source=d.source,
        amount=d.amount,
        reason=d.reason,
        status=d.status,
        created_by_name=d.created_by_name,
        created_at=d.created_at,
        decided_by_name=d.decided_by_name,
        decided_at=d.decided_at,
        cash_refund_allowed=cash_refund_allowed,
    )


@refund_decisions_router.get("", responses={403: {}})
def list_refund_decisions(db: Session = Depends(get_db), me: CurrentUser = ADMIN) -> list[RefundDecisionOut]:
    """Pending Refund Decisions in the Admin's À valider inbox, oldest first."""
    return [
        refund_decision_out(d, cash_refund_allowed=refunds.cash_refund_allowed(db, d))
        for d in refunds.list_pending_decisions(db)
    ]


@refund_decisions_router.post("/{decision_id}/credit", responses={403: {}, 404: {}, 409: {}})
def credit_refund_decision(
    decision_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = ADMIN
) -> RefundDecisionOut:
    d = refunds.decide_account_credit(db, decision_id, actor=me)
    out = refund_decision_out(d)
    db.commit()
    return out


@refund_decisions_router.post("/{decision_id}/cash", responses={403: {}, 404: {}, 409: {}})
def cash_refund_decision(
    decision_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = ADMIN
) -> RefundDecisionOut:
    d = refunds.decide_cash_refund(db, decision_id, actor=me)
    out = refund_decision_out(d)
    db.commit()
    return out


def refund_out(r: Refund) -> RefundOut:
    return RefundOut(
        id=r.id,
        decision_id=r.decision_id,
        order_id=r.order_id,
        order_number=r.order_number,
        customer_id=r.customer_id,
        customer_name=r.customer.display_name,
        source=r.decision.source,
        reason=r.decision.reason,
        amount=r.amount,
        number=r.number,
        cashier_name=r.cashier_name,
        paid_at=r.paid_at,
        created_at=r.created_at,
    )


@refunds_router.get("", responses={403: {}, 422: {}})
def list_refunds(
    pending: bool = False,
    day: date | None = None,
    db: Session = Depends(get_db),
    me: CurrentUser = DESK,
) -> list[RefundOut]:
    return [refund_out(r) for r in refunds.list_refunds(db, me, pending=pending, day=day)]


@refunds_router.post("/{refund_id}/pay", responses={403: {}, 404: {}, 409: {}})
def pay_refund(refund_id: uuid.UUID, db: Session = Depends(get_db), me: CurrentUser = CASHIER) -> RefundOut:
    r = refunds.pay_refund(db, refund_id, actor=me)
    out = refund_out(r)
    db.commit()
    return out


@refunds_router.get("/{refund_id}/receipt", responses={403: {}, 404: {}, 409: {}})
def refund_receipt(
    refund_id: uuid.UUID, request: Request, db: Session = Depends(get_db), me: CurrentUser = DESK
) -> RefundReceiptOut:
    r = refunds.get_refund(db, refund_id, me)
    c = r.customer
    return RefundReceiptOut(
        company_name=request.app.state.settings.company_name,
        number=r.number,
        at=r.paid_at,
        customer=ReceiptCustomer(display_name=c.display_name, phone=c.phone, nif=c.nif),
        order_number=r.order_number,
        source=r.decision.source,
        reason=r.decision.reason,
        amount=r.amount,
        cashier_name=r.cashier_name,
    )
