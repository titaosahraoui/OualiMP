import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.customers import service
from oualimp.modules.customers.models import Customer
from oualimp.modules.customers.schemas import CustomerIn, CustomerOut, CustomerPatch
from oualimp.modules.customers.service import Occasional
from oualimp.modules.identity import CurrentUser, Role, require_roles
from oualimp.pagination import DEFAULT_LIMIT, MAX_LIMIT, Page

router = APIRouter(prefix="/customers", tags=["customers"])


DESK = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.CASHIER, Role.MANAGER))


def out(c: Customer) -> CustomerOut:
    return CustomerOut.model_validate(c)


@router.get("", responses={422: {}})
def search_customers(
    q: str = Query("", max_length=200),
    include_inactive: bool = False,
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: str | None = Query(None, max_length=200, description="`next_cursor` of the previous page"),
    occasional: Occasional = "exclude",
    db: Session = Depends(get_db),
    _: CurrentUser = DESK,
) -> Page[CustomerOut]:
    found, next_cursor = service.search_customers(
        db, q, include_inactive=include_inactive, limit=limit, occasional=occasional, cursor=cursor
    )
    return Page(items=[out(c) for c in found], next_cursor=next_cursor)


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
