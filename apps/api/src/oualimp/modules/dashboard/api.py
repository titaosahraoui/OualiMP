import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, now_utc
from oualimp.db import get_db
from oualimp.modules.dashboard.fleet import fleet_figures
from oualimp.modules.dashboard.schemas import DashboardOut, FleetFiguresOut
from oualimp.modules.dashboard.service import DashboardError, dashboard_for
from oualimp.modules.identity import CurrentUser, Role, ensure_plant_access, require_roles

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

ADMIN_ONLY = Depends(require_roles())  # Admin always passes require_roles; nobody else is listed
MANAGERS = Depends(require_roles(Role.MANAGER))


def _period(from_day: date | None, to_day: date | None) -> tuple[date, date]:
    today = algiers_day(now_utc())
    return from_day or today, to_day or today


@router.get("", responses={403: {}, 422: {}})
def get_dashboard(
    from_day: date | None = Query(None, alias="from"),
    to_day: date | None = Query(None, alias="to"),
    db: Session = Depends(get_db),
    me: CurrentUser = ADMIN_ONLY,
) -> DashboardOut:
    start, end = _period(from_day, to_day)
    try:
        return dashboard_for(db, start, end)
    except DashboardError as e:
        raise HTTPException(422, e.code) from None


@router.get("/fleet", responses={403: {}, 422: {}})
def get_fleet_figures(
    from_day: date | None = Query(None, alias="from"),
    to_day: date | None = Query(None, alias="to"),
    plant_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
    me: CurrentUser = MANAGERS,
) -> FleetFiguresOut:
    if plant_id is not None:
        ensure_plant_access(me, plant_id)
        plants: frozenset[uuid.UUID] | None = frozenset({plant_id})
    else:
        plants = None if me.role is Role.ADMIN else me.plant_ids
    start, end = _period(from_day, to_day)
    try:
        return fleet_figures(db, start, end, plants)
    except DashboardError as e:
        raise HTTPException(422, e.code) from None
