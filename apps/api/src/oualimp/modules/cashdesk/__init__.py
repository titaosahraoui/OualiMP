"""Cash desk: Deposits, Order Payments, Receipts, Cash Closings, Payment Confirmation and Overrides. Public interface of the module."""

from oualimp.modules.cashdesk.api import router
from oualimp.modules.cashdesk.closings import (
    CashSummary,
    cash_summary,
    close_cash_desk,
    is_closed,
    list_closings,
)
from oualimp.modules.cashdesk.confirmations import (
    ConfirmationResult,
    PaymentPreview,
    confirm_increase,
    confirm_payment,
    increase_preview,
    payment_preview,
    void_unused_override,
)
from oualimp.modules.cashdesk.deposits import (
    cancel_deposit,
    get_deposit,
    list_deposits,
    record_deposit,
)
from oualimp.modules.cashdesk.errors import CashdeskError
from oualimp.modules.cashdesk.models import (
    CashClosing,
    Deposit,
    DepositMethod,
    OrderPayment,
    OrderPaymentMethod,
    Override,
    OverrideRequest,
    OverrideRequestStatus,
    Refund,
    RefundDecision,
    RefundDecisionStatus,
    RefundSource,
)
from oualimp.modules.cashdesk.overrides import (
    approve_request,
    grant_override,
    inbox,
    pending_approvals_count,
    refuse_request,
    request_override,
)
from oualimp.modules.cashdesk.order_payments import (
    cancel_order_payment,
    list_order_payments,
    queue,
    record_order_payment,
)
from oualimp.modules.cashdesk.refunds import (
    decide_account_credit,
    decide_cash_refund,
    get_refund,
    held_for_customer,
    hold_cancelled_increase_payments,
    hold_cancelled_order_payments,
    list_pending_decisions,
    list_refunds,
    pay_refund,
    record_refund_decision,
)
from oualimp.modules.cashdesk.schemas import (
    ClosingIn,
    ClosingOut,
    ClosingPreviewOut,
    ConfirmationOut,
    DepositIn,
    DepositOut,
    OverrideIn,
    OverrideOut,
    PaymentPreviewOut,
    ReceiptOut,
    RefundDecisionOut,
    RefundOut,
    RefundReceiptOut,
)

__all__ = [
    "CashClosing",
    "CashSummary",
    "CashdeskError",
    "ClosingIn",
    "ClosingOut",
    "ClosingPreviewOut",
    "ConfirmationOut",
    "ConfirmationResult",
    "Deposit",
    "DepositIn",
    "DepositMethod",
    "DepositOut",
    "OrderPayment",
    "OrderPaymentMethod",
    "Override",
    "OverrideIn",
    "OverrideRequest",
    "OverrideRequestStatus",
    "OverrideOut",
    "PaymentPreview",
    "PaymentPreviewOut",
    "ReceiptOut",
    "Refund",
    "RefundDecision",
    "RefundDecisionOut",
    "RefundDecisionStatus",
    "RefundOut",
    "RefundReceiptOut",
    "RefundSource",
    "approve_request",
    "cancel_deposit",
    "cancel_order_payment",
    "cash_summary",
    "close_cash_desk",
    "confirm_increase",
    "confirm_payment",
    "decide_account_credit",
    "decide_cash_refund",
    "get_deposit",
    "get_refund",
    "grant_override",
    "held_for_customer",
    "hold_cancelled_increase_payments",
    "hold_cancelled_order_payments",
    "inbox",
    "increase_preview",
    "is_closed",
    "list_closings",
    "list_deposits",
    "list_order_payments",
    "list_pending_decisions",
    "list_refunds",
    "pay_refund",
    "payment_preview",
    "pending_approvals_count",
    "queue",
    "record_deposit",
    "record_order_payment",
    "record_refund_decision",
    "refuse_request",
    "request_override",
    "router",
    "void_unused_override",
]

from oualimp.modules.accounts import register_held_provider
from oualimp.modules.notifications import register_inbox_counter
from oualimp.modules.concrete import (
    register_cancel_hook,
    register_close_hook,
    register_increase_cancel_hook,
    register_return_hook,
)

register_close_hook(void_unused_override)
register_cancel_hook(hold_cancelled_order_payments)


def _void_increase_override(db, order, _increase, actor) -> None:
    void_unused_override(db, order, actor)


register_increase_cancel_hook(_void_increase_override)
register_increase_cancel_hook(hold_cancelled_increase_payments)
register_return_hook(record_refund_decision)
register_held_provider(held_for_customer)

register_inbox_counter(pending_approvals_count)
