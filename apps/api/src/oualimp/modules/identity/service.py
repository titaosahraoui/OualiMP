from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from oualimp.modules.identity.models import User
from oualimp.modules.identity.passwords import hash_password, verify_password
from oualimp.modules.identity.sessions import now

MAX_FAILED_LOGINS = 5
LOCK_DURATION = timedelta(minutes=15)

# Verifying against a real hash for unknown usernames keeps response time the same,
# so timing does not reveal which usernames exist.
_DUMMY_HASH = hash_password("dummy-password-for-timing")


def normalize_username(raw: str) -> str:
    return raw.strip().lower()


def authenticate(db: Session, username: str, password: str) -> User:
    """Return the active user for these credentials, or raise 401 invalid_credentials / 423 account_locked."""
    user = db.scalar(select(User).where(User.username == normalize_username(username)))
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
