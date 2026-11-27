import json
import uuid
from collections.abc import Callable

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.identity.ceilings import get_role_ceiling
from oualimp.modules.identity.deps import CurrentUser, get_current_user, get_settings_from_app
from oualimp.modules.identity.models import User
from oualimp.modules.identity.schemas import LoginIn, MeOut, MyCeilingOut, PlantOut
from oualimp.modules.identity.service import authenticate
from oualimp.modules.identity.sessions import (
    ABSOLUTE_LIFETIME,
    COOKIE_NAME,
    find_session,
    open_session,
    revoke_session,
)

router = APIRouter(prefix="/auth", tags=["auth"])

# Run at logout with the user and the device's push endpoint, when the client names one. The notifications
# module registers here: identity cannot import it (notifications depends on identity).
LogoutHook = Callable[[Session, uuid.UUID, str], None]
_logout_hooks: list[LogoutHook] = []
MAX_ENDPOINT_LENGTH = 2048


def register_logout_hook(fn: LogoutHook) -> None:
    if fn not in _logout_hooks:
        _logout_hooks.append(fn)


def me_out(user: User) -> MeOut:
    return MeOut(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        plants=[PlantOut(id=p.id, code=p.code, name=p.name) for p in user.plants],
    )


@router.post("/login", responses={401: {}, 423: {}})
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)) -> MeOut:
    user = authenticate(db, body.username, body.password)
    token = open_session(db, user.id)
    db.commit()
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=int(ABSOLUTE_LIFETIME.total_seconds()),
        httponly=True,
        samesite="strict",
        secure=get_settings_from_app(request).cookie_secure,
        path="/",
    )
    return me_out(user)


async def push_endpoint_in_body(request: Request) -> str | None:
    """`{"endpoint": "..."}` from the logout body, read leniently: a missing, malformed or non-JSON body
    (e.g. a `text/plain` sendBeacon) gives None and never a 422, so logout always goes through."""
    try:
        data = json.loads(await request.body() or b"null")
    except Exception:
        return None
    endpoint = data.get("endpoint") if isinstance(data, dict) else None
    return endpoint if isinstance(endpoint, str) else None


LOGOUT_BODY = {
    "requestBody": {
        "required": False,
        "content": {
            "application/json": {
                "schema": {"type": "object", "properties": {"endpoint": {"type": "string"}}},
            }
        },
    }
}


@router.post("/logout", status_code=204, openapi_extra=LOGOUT_BODY)
def logout(
    request: Request,
    response: Response,
    body_endpoint: str | None = Depends(push_endpoint_in_body),
    x_push_endpoint: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> None:
    """Close the session. A device's push endpoint, in the body or the X-Push-Endpoint header, is forgotten
    too (the client deletes it first; this covers that call failing)."""
    token = request.cookies.get(COOKIE_NAME)
    if token:
        endpoint = body_endpoint or x_push_endpoint
        # Too long to be a push endpoint: ignored rather than refused, so logout still goes through.
        session = find_session(db, token) if endpoint and len(endpoint) <= MAX_ENDPOINT_LENGTH else None
        if session is not None:
            for hook in _logout_hooks:
                hook(db, session.user_id, endpoint)
        revoke_session(db, token)
        db.commit()
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="strict")


@router.get("/me", responses={401: {}})
def me(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)) -> MeOut:
    return me_out(db.get(User, current.id))


@router.get("/me/ceiling", responses={401: {}})
def me_ceiling(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)) -> MyCeilingOut:
    ceiling = get_role_ceiling(db, current.role)
    return MyCeilingOut(
        discount_max_pct=ceiling.discount_max_pct,
    )
