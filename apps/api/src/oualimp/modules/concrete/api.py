"""HTTP API of the concrete module, one file per sub-resource:
`api_orders` (Orders), `api_withdrawals` (Withdrawals and Adjustments), `api_increases` (quantity
increases), `api_delivery_notes` (the printable note); `api_common` holds the roles."""

from fastapi import APIRouter

from oualimp.modules.concrete import api_delivery_notes, api_increases, api_orders, api_suggestions, api_withdrawals
from oualimp.modules.concrete.api_orders import order_out

router = APIRouter(tags=["concrete"])
router.include_router(api_orders.router)
router.include_router(api_withdrawals.orders_router)
router.include_router(api_increases.orders_router)
router.include_router(api_withdrawals.router)
router.include_router(api_delivery_notes.router)
router.include_router(api_increases.router)
router.include_router(api_suggestions.router)

__all__ = ["order_out", "router"]
