"""Staff account administration. Raises IdentityError with stable codes; the API layer maps them to HTTP."""

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from oualimp.modules.identity.models import Plant, Role, User
from oualimp.modules.identity.passwords import hash_password
from oualimp.modules.identity.service import IdentityError, check_password, validate_username
from oualimp.modules.identity.sessions import revoke_user_sessions


def list_users(db: Session) -> list[User]:
    return list(db.scalars(select(User).order_by(User.username)))


def _get(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise IdentityError("user_not_found")
    return user


def _plants_for(
    db: Session, role: Role, plant_ids: Sequence[uuid.UUID], already_assigned: set[uuid.UUID] = frozenset()
) -> list[Plant]:
    """Admins hold no Plants (they see all). Staff need at least one; a newly assigned Plant
    must exist and be active, while an existing assignment to a since-deactivated Plant is kept."""
    if role is Role.ADMIN:
        return []
    ids = set(plant_ids)
    if not ids:
        raise IdentityError("plant_required")
    plants = list(db.scalars(select(Plant).where(Plant.id.in_(ids)).order_by(Plant.code)))
    if len(plants) != len(ids) or any(not p.active and p.id not in already_assigned for p in plants):
        raise IdentityError("plant_invalid")
    return plants


def create_user(
    db: Session, *, username: str, full_name: str, password: str, role: Role, plant_ids: Sequence[uuid.UUID]
) -> User:
    name = validate_username(username)
    check_password(password)
    plants = _plants_for(db, role, plant_ids)
    if db.scalar(select(User.id).where(User.username == name)) is not None:
        raise IdentityError("username_taken")
    user = User(username=name, full_name=full_name, password_hash=hash_password(password), role=role, plants=plants)
    try:
        with db.begin_nested():  # a concurrent create of the same username lands here
            db.add(user)
            db.flush()
    except IntegrityError:
        raise IdentityError("username_taken") from None
    return user


def _ensure_another_active_admin(db: Session, user: User) -> None:
    # Lock every active Admin row so two Admins demoting each other at once cannot both succeed.
    admins = db.scalars(select(User).where(User.role == Role.ADMIN, User.active.is_(True)).with_for_update())
    if not any(a.id != user.id for a in admins):
        raise IdentityError("last_admin")


def update_user(
    db: Session,
    user_id: uuid.UUID,
    *,
    full_name: str | None = None,
    role: Role | None = None,
    plant_ids: Sequence[uuid.UUID] | None = None,
    active: bool | None = None,
) -> User:
    user = _get(db, user_id)
    new_role = role if role is not None else user.role
    new_active = active if active is not None else user.active

    was_active_admin = user.role is Role.ADMIN and user.active
    if was_active_admin and (new_role is not Role.ADMIN or not new_active):
        _ensure_another_active_admin(db, user)

    current = {p.id for p in user.plants}
    wanted = plant_ids if plant_ids is not None else list(current)
    plants = _plants_for(db, new_role, wanted, already_assigned=current)

    access_changed = new_role is not user.role or new_active != user.active or {p.id for p in plants} != current
    if full_name is not None:
        user.full_name = full_name
    user.role, user.active, user.plants = new_role, new_active, plants
    db.flush()
    if access_changed:
        revoke_user_sessions(db, user.id)
    return user


def reset_password(db: Session, user_id: uuid.UUID, password: str) -> None:
    check_password(password)
    user = _get(db, user_id)
    user.password_hash = hash_password(password)
    user.failed_logins = 0
    user.locked_until = None
    db.flush()
    revoke_user_sessions(db, user.id)
