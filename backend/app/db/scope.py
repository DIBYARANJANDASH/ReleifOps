from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.db.base import Tenant
from app.services.errors import NotFound


def scoped[T: Tenant](model: type[T], organization_id: UUID) -> Select[T]:
    return select(model).where(model.organization_id == organization_id)


def get_scoped[T: Tenant](
    db: Session, model: type[T], organization_id: UUID, record_id: UUID
) -> T:
    """Another organization's record is reported as missing, not as forbidden."""
    row = db.scalar(scoped(model, organization_id).where(model.id == record_id))
    if row is None:
        raise NotFound("Not found.")
    return row
