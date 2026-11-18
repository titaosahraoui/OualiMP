"""Role ceilings: the most each role may grant (Credit Limit in DZD, discount in %)."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from oualimp.modules.identity.auditing import audit, changes
from oualimp.modules.identity.deps import CurrentUser
from oualimp.modules.identity.models import Role, RoleCeiling
from oualimp.modules.identity.service import IdentityError

ROLE_ORDER = list(Role)
CENTS = Decimal("0.01")


def _money(value: Decimal | None) -> str | None:
    """Audit stores money/percentages as fixed 2-decimal strings (ADR 0003)."""
    return None if value is None else f"{value:.2f}"


def list_ceilings(db: Session) -> list[RoleCeiling]:
    rows = {c.role: c for c in db.scalars(select(RoleCeiling))}
    return [rows[r] for r in ROLE_ORDER if r in rows]


def get_role_ceiling(db: Session, role: Role) -> RoleCeiling:
    """What `role` may grant. Used by later modules (cash desk Credit Limits, Order discounts)."""
    ceiling = db.get(RoleCeiling, role)
    if ceiling is None:  # seeded by migration 0005 for every role
        raise LookupError(f"no ceiling row for role {role}")
    return ceiling


def update_ceiling(
    db: Session, role: Role, *, credit_limit_max: Decimal, discount_max_pct: Decimal, actor: CurrentUser | None
) -> RoleCeiling:
    if role is Role.ADMIN:
        raise IdentityError("admin_ceiling_fixed")
    ceiling = db.scalar(select(RoleCeiling).where(RoleCeiling.role == role).with_for_update())
    before = {"credit_limit_max": _money(ceiling.credit_limit_max), "discount_max_pct": _money(ceiling.discount_max_pct)}
    ceiling.credit_limit_max = credit_limit_max.quantize(CENTS)
    ceiling.discount_max_pct = discount_max_pct.quantize(CENTS)
    db.flush()
    after = {"credit_limit_max": _money(ceiling.credit_limit_max), "discount_max_pct": _money(ceiling.discount_max_pct)}
    if diff := changes(before, after):
        audit(db, actor, "role_ceiling.updated", "role_ceiling", None, {"role": role.value, "changes": diff})
    return ceiling
