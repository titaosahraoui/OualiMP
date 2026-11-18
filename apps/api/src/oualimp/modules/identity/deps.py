import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from oualimp.config import Settings
from oualimp.db import get_db
from oualimp.modules.identity.models import Role, User
from oualimp.modules.identity.sessions import COOKIE_NAME, find_session, is_live, now


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    username: str
    full_name: str
    role: Role
    plant_ids: frozenset[uuid.UUID]


def get_settings_from_app(request: Request) -> Settings:
    return request.app.state.settings


def get_current_user(request: Request, db: Session = Depends(get_db)) -> CurrentUser:
    """Resolve the session cookie to a user; 401 not_authenticated / session_expired otherwise."""
    token = request.cookies.get(COOKIE_NAME)
    session = find_session(db, token) if token else None
    if session is None:
        raise HTTPException(401, "not_authenticated")

    idle = timedelta(minutes=get_settings_from_app(request).session_idle_minutes)
    user = db.get(User, session.user_id)
    if user is None or not user.active or not is_live(session, idle):
        raise HTTPException(401, "session_expired")

    session.last_seen_at = now()
    db.commit()
    return CurrentUser(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        plant_ids=frozenset(p.id for p in user.plants),
    )


def require_roles(*roles: Role) -> Callable[..., CurrentUser]:
    """Dependency allowing only these roles (Admin always passes); 403 forbidden_role otherwise."""
    allowed = set(roles) | {Role.ADMIN}

    def check(current: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if current.role not in allowed:
            raise HTTPException(403, "forbidden_role")
        return current

    return check


def ensure_plant_access(actor: CurrentUser, plant_id: uuid.UUID) -> None:
    """Admin passes; everyone else must be assigned the Plant (403 plant_forbidden)."""
    if actor.role is Role.ADMIN or plant_id in actor.plant_ids:
        return
    raise HTTPException(403, "plant_forbidden")
