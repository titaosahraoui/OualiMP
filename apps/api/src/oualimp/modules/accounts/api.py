import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.accounts import service
from oualimp.modules.accounts.schemas import AccountOut, EntryOut
from oualimp.modules.customers import CustomerError, get_customer
from oualimp.modules.identity import CurrentUser, Role, require_roles

router = APIRouter(prefix="/customers", tags=["accounts"])

DESK = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.CASHIER, Role.MANAGER))


@router.get("/{customer_id}/account", responses={404: {}})
def get_account(
    customer_id: uuid.UUID,
    limit: int = Query(50, ge=1, le=200),
    before: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
    _: CurrentUser = DESK,
) -> AccountOut:
    try:
        customer = get_customer(db, customer_id)
    except CustomerError as e:
        raise HTTPException(404 if e.code == "customer_not_found" else 422, e.code) from None
    current = service.balance(db, customer_id)
    lines, next_before = service.statement(db, customer_id, limit=limit, before=before)
    return AccountOut(
        customer_id=customer_id,
        balance=current,
        debt=max(-current, Decimal(0)),
        credit_limit=customer.credit_limit,
        available_credit=customer.credit_limit + current,
        entries=[EntryOut.model_validate(line) for line in lines],
        next_before=next_before,
    )
