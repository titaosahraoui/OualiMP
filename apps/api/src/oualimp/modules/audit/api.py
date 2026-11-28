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

router = APIRouter(prefix="/audit", tags=["audit"])

MAX_PAGE = 200


class AuditEventOut(BaseModel):
    seq: int
    at: datetime
    actor_name: str | None
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    data: dict[str, Any]


class AuditPage(BaseModel):
    items: list[AuditEventOut]
    next_before: int | None


@router.get("")
def audit_events(
    limit: int = Query(50, ge=1, le=MAX_PAGE),
    before: int | None = Query(None, ge=1, le=2**63 - 1, description="Return events older than this seq (cursor)"),
    actor: str | None = Query(None, max_length=64, description="Exact username of who did it"),
    entity_type: str | None = Query(None, max_length=32, description="Kind of object, e.g. order, vehicle"),
    day_from: date | None = Query(None, alias="from", description="First Algiers calendar day, inclusive"),
    day_to: date | None = Query(None, alias="to", description="Last Algiers calendar day, inclusive"),
    db: Session = Depends(get_db),
) -> AuditPage:
    events, next_before = list_events(
        db, limit=limit, before=before, actor=actor, entity_type=entity_type, day_from=day_from, day_to=day_to
    )
    return AuditPage(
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
        next_before=next_before,
    )
