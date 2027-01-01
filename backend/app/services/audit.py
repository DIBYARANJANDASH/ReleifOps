from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.db.models import AuditEvent
from app.schemas.decisions import AuditRecord


def record(
    db: Session,
    *,
    organization_id: UUID,
    actor_id: UUID,
    action: str,
    target_type: str,
    target_id: UUID,
    previous_state: str | None,
    new_state: str,
    reason: str,
) -> None:
    """Adds to the caller's transaction, so a change and its audit entry commit together."""
    entry = AuditRecord(
        organization_id=organization_id,
        actor_id=actor_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        occurred_at=datetime.now(UTC),
        previous_state=previous_state,
        new_state=new_state,
        reason=reason,
    )
    db.add(AuditEvent(**entry.model_dump()))
