"""Browsing the audit trail. This router carries no access check of its own: the app mounts it
under /admin with the Admin-only dependency (audit must not depend on identity)."""

import uuid
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.modules.audit.service import list_events
from oualimp.pagination import DEFAULT_LIMIT, MAX_LIMIT

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditEventOut(BaseModel):
    seq: int
    at: datetime
    actor_name: str | None
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    data: dict[str, Any]


class AuditEventPage(BaseModel):
    items: list[AuditEventOut]
    total: int


@router.get("")
def audit_events(
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    page: int = Query(1, ge=1, le=1_000_000, description="Page number, 1 = newest events"),
    actor: str | None = Query(None, max_length=64, description="Exact username of who did it"),
    entity_type: str | None = Query(None, max_length=32, description="Kind of object, e.g. order, vehicle"),
    day_from: date | None = Query(None, alias="from", description="First Algiers calendar day, inclusive"),
    day_to: date | None = Query(None, alias="to", description="Last Algiers calendar day, inclusive"),
    db: Session = Depends(get_db),
) -> AuditEventPage:
    events, total = list_events(
        db, limit=limit, page=page, actor=actor, entity_type=entity_type, day_from=day_from, day_to=day_to
    )
    return AuditEventPage(
        items=[
            AuditEventOut(
                seq=e.seq,
                at=e.at,
                actor_name=e.actor_name,
                action=e.action,
                entity_type=e.entity_type,
                entity_id=e.entity_id,
                data=e.data,
            )
            for e in events
        ],
        total=total,
    )
