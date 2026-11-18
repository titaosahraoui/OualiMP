"""How identity changes are written to the audit trail (in the caller's transaction)."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from oualimp.modules.audit import record_event
from oualimp.modules.identity.deps import CurrentUser


def audit(
    db: Session,
    actor: CurrentUser | None,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None,
    data: dict[str, Any],
) -> None:
    record_event(
        db,
        actor_id=actor.id if actor else None,
        actor_name=actor.username if actor else None,  # None = system (CLI)
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        data=data,
    )
