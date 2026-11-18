import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.customers import service
from oualimp.modules.customers.models import Customer
from oualimp.modules.customers.schemas import CreditLimitIn, CustomerIn, CustomerOut, CustomerPatch
from oualimp.modules.customers.service import CustomerError
from oualimp.modules.identity import CurrentUser, Role, require_roles

router = APIRouter(prefix="/customers", tags=["customers"])

STATUS = {"customer_not_found": 404, "nif_taken": 409, "forbidden_role": 403, "credit_limit_above_ceiling": 403}

DESK = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.CASHIER, Role.MANAGER))
LIMIT_SETTER = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.MANAGER))


def http_error(e: CustomerError) -> HTTPException:
    return HTTPException(STATUS.get(e.code, 422), e.code)


def out(c: Customer) -> CustomerOut:
    return CustomerOut.model_validate(c)


@router.get("")
def search_customers(
    q: str = Query("", max_length=200),
    include_inactive: bool = False,
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    _: CurrentUser = DESK,
) -> list[CustomerOut]:
    return [out(c) for c in service.search_customers(db, q, include_inactive=include_inactive, limit=limit)]


@router.post("", status_code=201, responses={409: {}, 422: {}})
def create_customer(body: CustomerIn, db: Session = Depends(get_db), me: CurrentUser = DESK) -> CustomerOut:
    try:
        customer = service.create_customer(db, body, me)
    except CustomerError as e:
        raise http_error(e) from None
    db.commit()
    return out(customer)


@router.get("/{customer_id}", responses={404: {}})
def get_customer(customer_id: uuid.UUID, db: Session = Depends(get_db), _: CurrentUser = DESK) -> CustomerOut:
    try:
        return out(service.get_customer(db, customer_id))
    except CustomerError as e:
        raise http_error(e) from None


@router.patch("/{customer_id}", responses={403: {}, 404: {}, 409: {}, 422: {}})
def update_customer(
    customer_id: uuid.UUID, body: CustomerPatch, db: Session = Depends(get_db), me: CurrentUser = DESK
) -> CustomerOut:
    try:
        customer = service.update_customer(db, customer_id, body, me)
    except CustomerError as e:
        raise http_error(e) from None
    db.commit()
    return out(customer)


@router.put("/{customer_id}/credit-limit", responses={403: {}, 404: {}, 422: {}})
def set_credit_limit(
    customer_id: uuid.UUID, body: CreditLimitIn, db: Session = Depends(get_db), me: CurrentUser = LIMIT_SETTER
) -> CustomerOut:
    try:
        customer = service.set_credit_limit(db, customer_id, body.credit_limit, me)
    except CustomerError as e:
        raise http_error(e) from None
    db.commit()
    return out(customer)
