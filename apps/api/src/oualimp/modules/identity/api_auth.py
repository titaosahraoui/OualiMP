from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.identity.ceilings import get_role_ceiling
from oualimp.modules.identity.deps import CurrentUser, get_current_user, get_settings_from_app
from oualimp.modules.identity.models import Role, User
from oualimp.modules.identity.schemas import LoginIn, MeOut, MyCeilingOut, PlantOut
from oualimp.modules.identity.service import authenticate
from oualimp.modules.identity.sessions import ABSOLUTE_LIFETIME, COOKIE_NAME, open_session, revoke_session

router = APIRouter(prefix="/auth", tags=["auth"])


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


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> None:
    token = request.cookies.get(COOKIE_NAME)
    if token:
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
        credit_limit_max=ceiling.credit_limit_max,
        discount_max_pct=ceiling.discount_max_pct,
    )
