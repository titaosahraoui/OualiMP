import uuid

from sqlalchemy import ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from oualimp.db import Base, Timestamps, UUIDPk


class PushSubscription(UUIDPk, Timestamps, Base):
    """One device's Web Push endpoint, tied to the user last logged in on it (ADR 0005).

    `p256dh` and `auth` are the device's encryption keys: never logged."""

    __tablename__ = "push_subscription"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    endpoint: Mapped[str] = mapped_column(Text, unique=True)
    p256dh: Mapped[str] = mapped_column(Text)
    auth: Mapped[str] = mapped_column(Text)
    user_agent: Mapped[str | None] = mapped_column(Text)
