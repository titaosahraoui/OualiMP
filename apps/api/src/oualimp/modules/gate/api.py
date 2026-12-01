from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.concrete import Withdrawal
from oualimp.modules.gate import service
from oualimp.modules.gate.schemas import ExitOut, ExitSummaryOut, ScanIn
from oualimp.modules.identity import CurrentUser, Role, require_roles
from oualimp.money import to_str
from oualimp.pagination import DEFAULT_LIMIT, MAX_LIMIT, Page

router = APIRouter(prefix="/gate", tags=["gate"])

GUARD = Depends(require_roles(Role.GATE_GUARD))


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
    w = service.record_exit(db, body.number, me)
    db.commit()
    return exit_out(w)


@router.get("/withdrawals/{number}", response_model=ExitOut, responses={403: {}, 404: {}, 422: {}})
def lookup_withdrawal(
    number: str,
    db: Session = Depends(get_db),
    me: CurrentUser = GUARD,
) -> ExitOut:
    w = service.lookup(db, number, me)
    return exit_out(w)


@router.get("/exits", responses={403: {}, 422: {}})
def list_today_exits(
    day: date | None = Query(None),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: str | None = Query(None, max_length=200, description="`next_cursor` of the previous page"),
    db: Session = Depends(get_db),
    me: CurrentUser = GUARD,
) -> Page[ExitOut]:
    items, next_cursor = service.list_today_exits(db, me, day=day, limit=limit, cursor=cursor)
    return Page(items=[exit_out(w) for w in items], next_cursor=next_cursor)


@router.get("/exits/summary", responses={403: {}, 422: {}})
def exits_summary(
    day: date | None = Query(None),
    db: Session = Depends(get_db),
    me: CurrentUser = GUARD,
) -> ExitSummaryOut:
    count, volume = service.day_totals(db, me, day=day)
    return ExitSummaryOut(count=count, volume_m3=to_str(volume))
