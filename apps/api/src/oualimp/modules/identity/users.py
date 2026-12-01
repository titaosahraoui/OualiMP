"""Staff account administration. Raises IdentityError with stable codes; the API layer maps them to HTTP."""

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from oualimp.modules.audit import changes
from oualimp.modules.identity.auditing import audit
from oualimp.modules.identity.deps import CurrentUser
from oualimp.modules.identity.models import Plant, Role, User
from oualimp.modules.identity.passwords import hash_password
from oualimp.modules.identity.service import IdentityError, check_password, validate_username
from oualimp.modules.identity.sessions import revoke_user_sessions
from oualimp.references import USERS, is_referenced, referenced_ids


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


def _snapshot(u: User) -> dict[str, object]:
    return {"full_name": u.full_name, "role": u.role.value, "plants": [p.code for p in u.plants], "active": u.active}


def create_user(
    db: Session,
    *,
    username: str,
    full_name: str,
    password: str,
    role: Role,
    plant_ids: Sequence[uuid.UUID],
    actor: CurrentUser | None,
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
    snap = _snapshot(user)
    audit(
        db,
        actor,
        "user.created",
        "user",
        user.id,
        {"username": user.username, "full_name": snap["full_name"], "role": snap["role"], "plants": snap["plants"]},
    )
    return user


def _load_for_access_change(db: Session, user_id: uuid.UUID) -> User:
    """Lock every active Admin row (ordered by id, so concurrent requests never deadlock), then lock
    and re-read the target. Decisions about the last Admin are then made on current, locked data:
    two requests demoting/disabling/promoting at once are serialised and cannot leave zero Admins."""
    db.execute(
        select(User.id).where(User.role == Role.ADMIN, User.active.is_(True)).order_by(User.id).with_for_update()
    )
    user = db.scalar(select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True))
    if user is None:
        raise IdentityError("user_not_found")
    return user


def _another_active_admin_exists(db: Session, user: User) -> bool:
    return (
        db.scalar(select(User.id).where(User.role == Role.ADMIN, User.active.is_(True), User.id != user.id).limit(1))
        is not None
    )


def update_user(
    db: Session,
    user_id: uuid.UUID,
    *,
    full_name: str | None = None,
    role: Role | None = None,
    plant_ids: Sequence[uuid.UUID] | None = None,
    active: bool | None = None,
    actor: CurrentUser | None,
) -> User:
    touches_access = role is not None or active is not None
    user = _load_for_access_change(db, user_id) if touches_access else _get(db, user_id)
    new_role = role if role is not None else user.role
    new_active = active if active is not None else user.active

    was_active_admin = user.role is Role.ADMIN and user.active
    if (
        was_active_admin
        and (new_role is not Role.ADMIN or not new_active)
        and not _another_active_admin_exists(db, user)
    ):
        raise IdentityError("last_admin")

    current = {p.id for p in user.plants}
    wanted = plant_ids if plant_ids is not None else list(current)
    plants = _plants_for(db, new_role, wanted, already_assigned=current)

    before = _snapshot(user)
    access_changed = new_role is not user.role or new_active != user.active or {p.id for p in plants} != current
    if full_name is not None:
        user.full_name = full_name
    user.role, user.active, user.plants = new_role, new_active, plants
    db.flush()
    if access_changed:
        revoke_user_sessions(db, user.id)
    if diff := changes(before, _snapshot(user)):
        audit(db, actor, "user.updated", "user", user.id, {"username": user.username, "changes": diff})
    return user


def reset_password(db: Session, user_id: uuid.UUID, password: str, *, actor: CurrentUser | None) -> None:
    check_password(password)
    user = _get(db, user_id)
    user.password_hash = hash_password(password)
    user.failed_logins = 0
    user.locked_until = None
    db.flush()
    revoke_user_sessions(db, user.id)
    audit(db, actor, "user.password_reset", "user", user.id, {"username": user.username})


def in_use_ids(db: Session, users: Sequence[User]) -> set[uuid.UUID]:
    """Which of `users` acted on record (journal, Orders, payments...): one query for the whole list."""
    return referenced_ids(db, USERS, [u.id for u in users])


def delete_user(db: Session, user_id: uuid.UUID, *, actor: CurrentUser) -> None:
    """Hard-delete an account that never did anything on record; otherwise it is deactivated instead.
    Its sessions and push subscriptions go with it (ON DELETE CASCADE)."""
    if user_id == actor.id:
        raise IdentityError("cannot_delete_self")
    user = _load_for_access_change(db, user_id)
    if user.role is Role.ADMIN and user.active and not _another_active_admin_exists(db, user):
        raise IdentityError("last_admin")
    if is_referenced(db, USERS, user.id):
        raise IdentityError("in_use")
    snapshot = {"username": user.username, **_snapshot(user)}
    db.delete(user)
    db.flush()
    audit(db, actor, "user.deleted", "user", user_id, snapshot)
