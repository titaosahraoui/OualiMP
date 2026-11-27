from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.identity import CurrentUser, get_current_user
from oualimp.modules.notifications.schemas import EndpointIn, SubscriptionIn, VapidKeyOut
from oualimp.modules.notifications.service import forget_subscription, subscribe

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("/vapid-public-key", responses={401: {}})
def vapid_public_key(request: Request, _: CurrentUser = Depends(get_current_user)) -> VapidKeyOut:
    """The key the browser subscribes with; null while push is off (no VAPID keys configured)."""
    s = request.app.state.settings
    return VapidKeyOut(key=s.vapid_public_key if s.vapid_public_key and s.vapid_private_key else None)


@router.put("/subscription", status_code=204, responses={401: {}})
def put_subscription(
    body: SubscriptionIn,
    request: Request,
    current: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Save this device's subscription for the logged-in user (again is fine: it replaces the previous one)."""
    subscribe(
        db,
        current.id,
        endpoint=body.endpoint,
        p256dh=body.keys.p256dh,
        auth=body.keys.auth,
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()


@router.delete("/subscription", status_code=204, responses={401: {}})
def delete_subscription(
    body: EndpointIn, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> None:
    """Forget this device's subscription, if it is the caller's."""
    forget_subscription(db, current.id, body.endpoint)
    db.commit()
