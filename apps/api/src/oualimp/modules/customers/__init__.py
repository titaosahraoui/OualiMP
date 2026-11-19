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

# Last: importing uses accounts, whose api module imports this package (CustomerError, get_customer).
from oualimp.modules.customers.importing import (  # noqa: E402
    ImportReport,
    ImportRow,
    ParsedFile,
    RowError,
    import_customers,
    parse_customer_csv,
)

__all__ = [
    "Customer",
    "CustomerError",
    "CustomerIn",
    "CustomerKind",
    "CustomerOut",
    "CustomerPatch",
    "ImportReport",
    "ImportRow",
    "ParsedFile",
    "RowError",
    "create_customer",
    "get_customer",
    "import_customers",
    "parse_customer_csv",
    "router",
    "search_customers",
    "set_credit_limit",
    "update_customer",
]
