from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, now_utc
from oualimp.db import get_db
from oualimp.modules.dashboard.schemas import DashboardOut
from oualimp.modules.dashboard.service import DashboardError, dashboard_for
from oualimp.modules.identity import CurrentUser, require_roles

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

ADMIN_ONLY = Depends(require_roles())  # Admin always passes require_roles; nobody else is listed


@router.get("", responses={403: {}, 422: {}})
def get_dashboard(
    from_day: date | None = Query(None, alias="from"),
    to_day: date | None = Query(None, alias="to"),
    db: Session = Depends(get_db),
    me: CurrentUser = ADMIN_ONLY,
) -> DashboardOut:
    today = algiers_day(now_utc())
    try:
        return dashboard_for(db, from_day or today, to_day or today)
    except DashboardError as e:
        raise HTTPException(422, e.code) from None
