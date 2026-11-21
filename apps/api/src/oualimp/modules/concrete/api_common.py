"""Shared by the concrete API files: error codes to HTTP statuses, and who may call what."""

from fastapi import Depends, HTTPException

from oualimp.modules.concrete.errors import ConcreteError
from oualimp.modules.customers import CustomerError
from oualimp.modules.fleet import FleetError
from oualimp.modules.identity import Role, require_roles
from oualimp.modules.pricing import PricingError, pricing_http_error

STATUS = {
    "order_not_found": 404,
    "customer_not_found": 404,
    "discount_above_ceiling": 403,
    "order_not_cancellable": 409,
    "order_not_awaiting_confirmation": 409,
    "order_not_withdrawable": 409,
    "quantity_exceeds_remaining": 409,
    "withdrawal_not_found": 404,
    "already_exited": 409,
    "already_cancelled": 409,
    "withdrawal_cancelled": 409,
    "withdrawal_not_exited": 409,
    "withdrawals_pending": 409,
    "quantity_returned_too_large": 422,
    "quantity_below_withdrawn": 422,
    "quantity_not_reduced": 422,
    "adjustment_empty": 422,
    "credit_too_large": 422,
    "order_not_changeable": 409,
    "increase_pending": 409,
    "increase_not_found": 404,
    "increase_not_pending": 409,
    "not_internal": 422,
    "not_sale": 422,
    "total_too_large": 422,
    "paper_number_invalid": 422,
    "paper_number_taken": 409,
    "exited_at_in_future": 422,
    "exited_at_too_old": 422,
    "exited_at_before_order": 422,
    "quantity_too_large": 422,
    "reprice_increased_total": 409,
    # Fleet pick codes (raised by the withdrawal service through `oualimp.modules.fleet`).
    "vehicle_not_found": 404,
    "driver_not_found": 404,
    "vehicle_not_pickable": 409,
    "pump_not_allowed": 409,
    "driver_inactive": 409,
    "load_over_capacity": 409,
}

DESK = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.CASHIER, Role.MANAGER))
MANAGERS = Depends(require_roles(Role.MANAGER))
TAKERS = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.MANAGER))
NOTE_VIEWERS = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.CASHIER, Role.MANAGER, Role.GATE_GUARD))
CASHIER_OR_MANAGER = Depends(require_roles(Role.CASHIER, Role.MANAGER))


def http_error(e: ConcreteError | CustomerError | FleetError | PricingError) -> HTTPException:
    if isinstance(e, PricingError):
        return pricing_http_error(e)
    return HTTPException(STATUS.get(e.code, 422), e.code)
