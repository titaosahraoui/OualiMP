import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.customers import service
from oualimp.modules.customers.models import Customer
from oualimp.modules.customers.schemas import CreditLimitIn, CustomerIn, CustomerOut, CustomerPatch
from oualimp.modules.customers.service import Occasional
from oualimp.modules.identity import CurrentUser, Role, require_roles

router = APIRouter(prefix="/customers", tags=["customers"])


DESK = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.CASHIER, Role.MANAGER))
LIMIT_SETTER = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.MANAGER))


def out(c: Customer) -> CustomerOut:
    return CustomerOut.model_validate(c)


@router.get("")
def search_customers(
    q: str = Query("", max_length=200),
    include_inactive: bool = False,
    limit: int = Query(50, ge=1, le=100),
    occasional: Occasional = "exclude",
    db: Session = Depends(get_db),
    _: CurrentUser = DESK,
) -> list[CustomerOut]:
    found = service.search_customers(db, q, include_inactive=include_inactive, limit=limit, occasional=occasional)
    return [out(c) for c in found]


@router.post("", status_code=201, responses={409: {}, 422: {}})
def create_customer(body: CustomerIn, db: Session = Depends(get_db), me: CurrentUser = DESK) -> CustomerOut:
    customer = service.create_customer(db, body, me)
    db.commit()
    return out(customer)


@router.get("/{customer_id}", responses={404: {}})
def get_customer(customer_id: uuid.UUID, db: Session = Depends(get_db), _: CurrentUser = DESK) -> CustomerOut:
    return out(service.get_customer(db, customer_id))


@router.patch("/{customer_id}", responses={403: {}, 404: {}, 409: {}, 422: {}})
def update_customer(
    customer_id: uuid.UUID, body: CustomerPatch, db: Session = Depends(get_db), me: CurrentUser = DESK
) -> CustomerOut:
    customer = service.update_customer(db, customer_id, body, me)
    db.commit()
    return out(customer)


@router.put("/{customer_id}/credit-limit", responses={403: {}, 404: {}, 422: {}})
def set_credit_limit(
    customer_id: uuid.UUID, body: CreditLimitIn, db: Session = Depends(get_db), me: CurrentUser = LIMIT_SETTER
) -> CustomerOut:
    customer = service.set_credit_limit(db, customer_id, body.credit_limit, me)
    db.commit()
    return out(customer)
