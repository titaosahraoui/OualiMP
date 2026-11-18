"""Cash desk: Deposits, Receipts and Cash Closings. Public interface of the module."""

from oualimp.modules.cashdesk.api import router
from oualimp.modules.cashdesk.deposits import (
    CashdeskError,
    cancel_deposit,
    get_deposit,
    list_deposits,
    record_deposit,
)
from oualimp.modules.cashdesk.models import CashClosing, Deposit, DepositMethod
from oualimp.modules.cashdesk.schemas import DepositIn, DepositOut, ReceiptOut

__all__ = [
    "CashClosing",
    "CashdeskError",
    "Deposit",
    "DepositIn",
    "DepositMethod",
    "DepositOut",
    "ReceiptOut",
    "cancel_deposit",
    "get_deposit",
    "list_deposits",
    "record_deposit",
    "router",
]
