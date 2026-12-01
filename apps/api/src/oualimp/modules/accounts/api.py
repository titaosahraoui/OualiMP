import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.accounts import service
from oualimp.modules.accounts.schemas import AccountOut, EntryOut
from oualimp.modules.customers import get_customer
from oualimp.modules.identity import CurrentUser, Role, require_roles
from oualimp.pagination import DEFAULT_LIMIT, MAX_LIMIT

router = APIRouter(prefix="/customers", tags=["accounts"])

DESK = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.CASHIER, Role.MANAGER))


@router.get("/{customer_id}/account", responses={404: {}})
def get_account(
    customer_id: uuid.UUID,
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: str | None = Query(None, max_length=200, description="`next_cursor` of the previous page"),
    db: Session = Depends(get_db),
    _: CurrentUser = DESK,
) -> AccountOut:
    get_customer(db, customer_id)  # 404 customer_not_found
    current = service.balance(db, customer_id)
    lines, next_cursor = service.statement(db, customer_id, limit=limit, cursor=cursor)
    return AccountOut(
        customer_id=customer_id,
        balance=current,
        debt=max(-current, Decimal(0)),
        held=service.held_amount(db, customer_id),
        entries=[EntryOut.model_validate(line) for line in lines],
        next_cursor=next_cursor,
    )
