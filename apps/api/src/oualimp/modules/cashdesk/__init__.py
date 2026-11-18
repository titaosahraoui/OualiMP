"""Cash desk: Deposits, Receipts and Cash Closings. Public interface of the module."""

from oualimp.modules.cashdesk.api import router
from oualimp.modules.cashdesk.closings import (
    close_cash_desk,
    expected_cash,
    is_closed,
    list_closings,
)
from oualimp.modules.cashdesk.deposits import (
    cancel_deposit,
    get_deposit,
    list_deposits,
    record_deposit,
)
from oualimp.modules.cashdesk.errors import CashdeskError
from oualimp.modules.cashdesk.models import CashClosing, Deposit, DepositMethod
from oualimp.modules.cashdesk.schemas import ClosingIn, ClosingOut, ClosingPreviewOut, DepositIn, DepositOut, ReceiptOut

__all__ = [
    "CashClosing",
    "CashdeskError",
    "ClosingIn",
    "ClosingOut",
    "ClosingPreviewOut",
    "Deposit",
    "DepositIn",
    "DepositMethod",
    "DepositOut",
    "ReceiptOut",
    "cancel_deposit",
    "close_cash_desk",
    "expected_cash",
    "get_deposit",
    "is_closed",
    "list_closings",
    "list_deposits",
    "record_deposit",
    "router",
]
