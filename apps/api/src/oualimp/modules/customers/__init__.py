"""Customers and their Credit Limits. Public interface of the module."""

from oualimp.modules.customers.api import router
from oualimp.modules.customers.models import Customer, CustomerKind
from oualimp.modules.customers.schemas import CustomerIn, CustomerOut, CustomerPatch
from oualimp.modules.customers.service import (
    CustomerError,
    create_customer,
    get_customer,
    search_customers,
    set_credit_limit,
    update_customer,
)

__all__ = [
    "Customer",
    "CustomerError",
    "CustomerIn",
    "CustomerKind",
    "CustomerOut",
    "CustomerPatch",
    "create_customer",
    "get_customer",
    "router",
    "search_customers",
    "set_credit_limit",
    "update_customer",
]
