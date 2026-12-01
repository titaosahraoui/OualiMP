import re
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from oualimp.errors import DomainError
from oualimp.modules.identity.models import Role, User
from oualimp.modules.identity.passwords import (
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    hash_password,
    is_common_password,
    verify_password,
)
from oualimp.modules.identity.sessions import now

MAX_FAILED_LOGINS = 5
LOCK_DURATION = timedelta(minutes=15)

# Verifying against a real hash for unknown usernames keeps response time the same,
# so timing does not reveal which usernames exist.
_DUMMY_HASH = hash_password("dummy-password-for-timing")


USERNAME_RULE = re.compile(r"[a-z0-9][a-z0-9._-]{1,63}")


def normalize_username(raw: str) -> str:
    return raw.strip().lower()


def validate_username(raw: str) -> str:
    """Normalised username for a new account; 2–64 chars of a-z 0-9 . _ - (no lookalike Unicode)."""
    name = normalize_username(raw)
    if not name.isascii() or not USERNAME_RULE.fullmatch(name):
        raise IdentityError("username_invalid")
    return name


def check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise IdentityError("password_too_short")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise IdentityError("password_too_long")
    if is_common_password(password):
        raise IdentityError("password_common")


class IdentityError(DomainError):
    """A rule violation with a stable code (e.g. username_taken)."""

    STATUS = {
        "plant_not_found": 404,
        "user_not_found": 404,
        "plant_code_taken": 409,
        "username_taken": 409,
        "last_admin": 409,
        "in_use": 409,
        "cannot_delete_self": 409,
    }


def create_admin(db: Session, *, username: str, full_name: str, password: str) -> User:
    """Create an Admin (used by the CLI to bootstrap the first account). Does not commit."""
    check_password(password)
    name = validate_username(username)
    if db.scalar(select(User.id).where(User.username == name)) is not None:
        raise IdentityError("username_taken")
    user = User(username=name, full_name=full_name.strip(), password_hash=hash_password(password), role=Role.ADMIN)
    db.add(user)
    db.flush()
    from oualimp.modules.identity.auditing import audit  # local import: auditing imports deps, which imports this

    audit(
        db,
        None,
        "user.created",
        "user",
        user.id,
        {"username": user.username, "full_name": user.full_name, "role": user.role.value, "plants": []},
    )
    return user


def acting_admin(db: Session, username: str):
    """The active Admin named `username`, as the actor of an operator command (CLI). Raises admin_not_found."""
    from oualimp.modules.identity.deps import CurrentUser  # local import: deps imports this module

    user = db.scalar(select(User).where(User.username == normalize_username(username)))
    if user is None or not user.active or user.role is not Role.ADMIN:
        raise IdentityError("admin_not_found")
    return CurrentUser(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        plant_ids=frozenset(p.id for p in user.plants),
    )


def authenticate(db: Session, username: str, password: str) -> User:
    """Return the active user for these credentials, or raise 401 invalid_credentials / 423 account_locked."""
    # Row lock: parallel attempts for the same username are serialised, so no failure is lost
    # and the lockout cannot be bypassed by guessing in parallel. Released on commit/rollback.
    user = db.scalar(select(User).where(User.username == normalize_username(username)).with_for_update())
    if user is None:
        verify_password(password, _DUMMY_HASH)
        raise HTTPException(401, "invalid_credentials")

    if user.locked_until is not None and user.locked_until > now():
        raise HTTPException(423, "account_locked")

    if not verify_password(password, user.password_hash) or not user.active:
        user.failed_logins += 1
        if user.failed_logins >= MAX_FAILED_LOGINS:
            user.failed_logins = 0
            user.locked_until = now() + LOCK_DURATION
        db.commit()
        raise HTTPException(401, "invalid_credentials")

    user.failed_logins = 0
    user.locked_until = None
    return user
