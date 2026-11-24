"""Cash desk: Deposits, Order Payments, Receipts, Cash Closings, Payment Confirmation and Overrides. Public interface of the module."""

from oualimp.modules.cashdesk.api import router
from oualimp.modules.cashdesk.closings import (
    close_cash_desk,
    expected_cash,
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
)
from oualimp.modules.cashdesk.overrides import approve_request, grant_override, inbox, refuse_request, request_override
from oualimp.modules.cashdesk.order_payments import list_order_payments, queue, record_order_payment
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
)

__all__ = [
    "CashClosing",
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
    "approve_request",
    "cancel_deposit",
    "close_cash_desk",
    "confirm_increase",
    "confirm_payment",
    "expected_cash",
    "get_deposit",
    "grant_override",
    "inbox",
    "increase_preview",
    "is_closed",
    "list_closings",
    "list_deposits",
    "list_order_payments",
    "payment_preview",
    "queue",
    "record_deposit",
    "record_order_payment",
    "refuse_request",
    "request_override",
    "router",
    "void_unused_override",
]

from oualimp.modules.concrete import register_close_hook, register_increase_cancel_hook

register_close_hook(void_unused_override)
register_increase_cancel_hook(void_unused_override)
