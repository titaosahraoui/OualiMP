"""Concrete: Orders and Internal Orders. Public interface of the module.

Other modules see the Order's rules through operations, not lock or status-setter functions:
Payment Confirmation through the pending charge (`peek_charge`, `open_charge`, `current_charge`),
cancelling an Order Payment through `lock_paid_charge`,
the gate through `lookup_delivery_note` and `record_gate_exit`."""

from oualimp.modules.concrete.api import router
from oualimp.modules.concrete.changes import PendingReturn, register_increase_cancel_hook, register_return_hook
from oualimp.modules.concrete.errors import ConcreteError
from oualimp.modules.concrete.models import (
    Adjustment,
    IncreaseStatus,
    Order,
    OrderIncrease,
    OrderKind,
    OrderStatus,
    Withdrawal,
    WithdrawalStatus,
)
from oualimp.modules.concrete.orders import get_order, register_cancel_hook, register_close_hook
from oualimp.modules.concrete.payments import (
    Charge,
    PaidCharge,
    PayableCharge,
    PendingCharge,
    applied_increase_ids,
    current_charge,
    lock_paid_charge,
    list_payable,
    open_charge,
    payable_charges_of,
    peek_charge,
)
from oualimp.modules.concrete.withdrawals import (
    create_withdrawal,
    exited_m3,
    exited_totals_between,
    list_exited_between,
    lookup_delivery_note,
    record_gate_exit,
)

__all__ = [
    "Adjustment",
    "Charge",
    "ConcreteError",
    "IncreaseStatus",
    "Order",
    "OrderIncrease",
    "OrderKind",
    "OrderStatus",
    "PaidCharge",
    "PayableCharge",
    "PendingCharge",
    "applied_increase_ids",
    "PendingReturn",
    "Withdrawal",
    "WithdrawalStatus",
    "create_withdrawal",
    "current_charge",
    "exited_m3",
    "exited_totals_between",
    "get_order",
    "list_exited_between",
    "list_payable",
    "lock_paid_charge",
    "lookup_delivery_note",
    "open_charge",
    "payable_charges_of",
    "peek_charge",
    "record_gate_exit",
    "register_cancel_hook",
    "register_close_hook",
    "register_increase_cancel_hook",
    "register_return_hook",
    "router",
]
