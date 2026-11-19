from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.concrete import Withdrawal
from oualimp.modules.gate import service
from oualimp.modules.gate.schemas import ExitOut, ScanIn
from oualimp.modules.gate.service import GateError
from oualimp.modules.identity import CurrentUser, Role, require_roles

router = APIRouter(prefix="/gate", tags=["gate"])

GUARD = Depends(require_roles(Role.GATE_GUARD))

STATUS = {
    "withdrawal_not_found": 404,
    "already_exited": 409,
    "withdrawal_cancelled": 409,
}


def http_error(e: GateError) -> HTTPException:
    return HTTPException(STATUS.get(e.code, 422), e.code)


def exit_out(w: Withdrawal) -> ExitOut:
    o = w.order
    customer_name = o.customer.display_name if o.customer is not None else None
    return ExitOut(
        number=w.number,
        order_number=o.number,
        plant_code=o.plant.code,
        customer_name=customer_name,
        internal_recipient=o.internal_recipient,
        destination=o.destination,
        product_code=o.product.code,
        quantity_m3=w.quantity_m3,
        truck=w.truck,
        driver=w.driver,
        status=w.status,
        exited_at=w.exited_at,
        exited_by_name=w.exited_by_name,
    )


@router.post("/exits", response_model=ExitOut, responses={403: {}, 404: {}, 409: {}, 422: {}})
def record_exit(
    body: ScanIn,
    db: Session = Depends(get_db),
    me: CurrentUser = GUARD,
) -> ExitOut:
    try:
        w = service.record_exit(db, body.number, me)
    except GateError as e:
        raise http_error(e) from None
    db.commit()
    return exit_out(w)


@router.get("/withdrawals/{number}", response_model=ExitOut, responses={403: {}, 404: {}, 422: {}})
def lookup_withdrawal(
    number: str,
    db: Session = Depends(get_db),
    me: CurrentUser = GUARD,
) -> ExitOut:
    try:
        w = service.lookup(db, number, me)
    except GateError as e:
        raise http_error(e) from None
    return exit_out(w)


@router.get("/exits", response_model=list[ExitOut], responses={403: {}, 422: {}})
def list_today_exits(
    day: date | None = Query(None),
    db: Session = Depends(get_db),
    me: CurrentUser = GUARD,
) -> list[ExitOut]:
    items = service.list_today_exits(db, me, day=day)
    return [exit_out(w) for w in items]
