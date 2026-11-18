"""Server-side sessions. The browser holds a random token; the database stores only its SHA-256."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import CHAR, DateTime, ForeignKey, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from oualimp.db import Base, UUIDPk

COOKIE_NAME = "oualimp_session"
ABSOLUTE_LIFETIME = timedelta(hours=12)


def now() -> datetime:
    return datetime.now(UTC)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class UserSession(UUIDPk, Base):
    __tablename__ = "user_session"

    token_hash: Mapped[str] = mapped_column(CHAR(64), unique=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def open_session(db: Session, user_id: uuid.UUID) -> str:
    """Create a session and return the raw token for the cookie."""
    token = secrets.token_urlsafe(32)
    t = now()
    db.add(UserSession(token_hash=_hash(token), user_id=user_id, created_at=t, last_seen_at=t))
    return token


def find_session(db: Session, token: str) -> UserSession | None:
    return db.scalar(select(UserSession).where(UserSession.token_hash == _hash(token)))


def is_live(s: UserSession, idle: timedelta) -> bool:
    t = now()
    return s.revoked_at is None and t - s.last_seen_at < idle and t - s.created_at < ABSOLUTE_LIFETIME


def revoke_session(db: Session, token: str) -> None:
    db.execute(
        update(UserSession)
        .where(UserSession.token_hash == _hash(token), UserSession.revoked_at.is_(None))
        .values(revoked_at=now())
    )


def revoke_user_sessions(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now())
    )
