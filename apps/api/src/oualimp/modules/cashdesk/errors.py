from oualimp.errors import DomainError


class CashdeskError(DomainError):
    STATUS = {
        "deposit_not_found": 404,
        "already_cancelled": 409,
        "cash_desk_closed": 409,
        "cancel_not_allowed": 403,
        "already_closed": 409,
        "override_exists": 409,
        "credit_limit_exceeded": 409,
        "occasional_override_forbidden": 409,
    }
