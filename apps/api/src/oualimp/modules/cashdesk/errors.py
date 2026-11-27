from oualimp.errors import DomainError


class CashdeskError(DomainError):
    STATUS = {
        "deposit_not_found": 404,
        "order_payment_not_found": 404,
        "amount_exceeds_left_to_pay": 409,
        "method_not_allowed": 422,
        "amount_required": 422,
        "insufficient_balance": 409,
        "top_up_in_use": 409,
        "already_cancelled": 409,
        "cash_desk_closed": 409,
        "cancel_not_allowed": 403,
        "already_closed": 409,
        "override_exists": 409,
        "override_required": 409,
        "override_too_small": 409,
        "override_request_exists": 409,
        "override_request_not_found": 404,
        "override_request_not_pending": 409,
        "override_request_outdated": 409,
        "nothing_left_to_pay": 409,
        "occasional_override_forbidden": 409,
        "refund_decision_not_found": 404,
        "refund_decision_not_pending": 409,
        "refund_not_found": 404,
        "refund_already_paid": 409,
        "refund_not_paid": 409,
        "refund_while_in_debt": 409,
        "charge_not_reopenable": 409,
    }
