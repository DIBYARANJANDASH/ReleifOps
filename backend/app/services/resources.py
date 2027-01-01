"""Inventory and incident needs."""

import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import AuditEvent, Incident, Organization, Resource, ResourceNeed, Task
from app.db.scope import get_scoped, scoped
from app.domain.allocation import STALE_AFTER
from app.domain.enums import IncidentStatus
from app.domain.permissions import Permission
from app.schemas.common import GeoPoint
from app.schemas.resources import (
    NeedUpdate,
    NeedView,
    NewNeed,
    NewResource,
    ResourceUpdate,
    ResourceView,
)
from app.services import audit
from app.services.errors import Conflict
from app.services.principal import Principal


def _wkt(point: GeoPoint | None) -> str | None:
    return f"SRID=4326;POINT({point.longitude!r} {point.latitude!r})" if point else None


def location_of(row: Resource | Incident) -> GeoPoint | None:
    if row.latitude is None or row.longitude is None:
        return None
    return GeoPoint(latitude=row.latitude, longitude=row.longitude)


def _view(row: Resource) -> ResourceView:
    return ResourceView(
        id=row.id,
        depot_id=row.depot_id,
        depot_name=row.depot_name,
        resource_type=row.resource_type,
        available=row.available,
        load_per_unit=row.load_per_unit,
        location=location_of(row),
        version=row.version,
        updated_at=row.updated_at,
        stale=datetime.now(UTC) - row.updated_at > STALE_AFTER,
    )


def _state(row: Resource) -> str:
    point = location_of(row)
    return json.dumps(
        {
            "available": row.available,
            "load_per_unit": row.load_per_unit,
            "location": point.model_dump() if point else None,
        }
    )


def list_resources(db: Session, actor: Principal) -> list[ResourceView]:
    actor.require(Permission.VIEW_INCIDENTS)
    rows = db.scalars(
        scoped(Resource, actor.organization_id).order_by(
            Resource.depot_name, Resource.resource_type
        )
    )
    return [_view(r) for r in rows]


def create_resource(db: Session, actor: Principal, data: NewResource) -> ResourceView:
    actor.require(Permission.EDIT_INVENTORY)
    org = actor.organization_id
    # Serializes creation, so one depot name cannot get two identities.
    db.execute(select(Organization.id).where(Organization.id == org).with_for_update())
    sibling = db.scalar(
        scoped(Resource, org)
        .where(func.lower(Resource.depot_name) == data.depot_name.lower())
        .limit(1)
    )
    row = Resource(
        organization_id=org,
        depot_id=sibling.depot_id if sibling else uuid.uuid4(),
        depot_name=sibling.depot_name if sibling else data.depot_name,
        resource_type=data.resource_type,
        available=data.available,
        load_per_unit=data.load_per_unit,
        location=_wkt(data.location or (location_of(sibling) if sibling else None)),
        updated_at=datetime.now(UTC),
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise Conflict("That depot already lists this resource. Update it instead.") from error
    db.refresh(row)
    audit.record(
        db,
        organization_id=org,
        actor_id=actor.user_id,
        action="resource.created",
        target_type="resource",
        target_id=row.id,
        previous_state=None,
        new_state=_state(row),
        reason="Added to inventory",
    )
    db.commit()
    return _view(row)


def update_resource(
    db: Session, actor: Principal, resource_id: uuid.UUID, data: ResourceUpdate
) -> ResourceView:
    actor.require(Permission.EDIT_INVENTORY)
    get_scoped(db, Resource, actor.organization_id, resource_id)
    row = db.get_one(Resource, resource_id, with_for_update=True, populate_existing=True)
    if row.version != data.version:
        raise Conflict("This record changed since you loaded it. Reload and try again.")
    before = _state(row)
    if data.available is not None:
        row.available = data.available
    if data.load_per_unit is not None:
        row.load_per_unit = data.load_per_unit
    if data.location is not None:
        row.location = _wkt(data.location)  # type: ignore[assignment]  # PostGIS parses it
    # An update with unchanged values is a stock confirmation and refreshes the timestamp.
    row.updated_at = datetime.now(UTC)
    db.flush()
    db.refresh(row)
    audit.record(
        db,
        organization_id=actor.organization_id,
        actor_id=actor.user_id,
        action="resource.updated",
        target_type="resource",
        target_id=row.id,
        previous_state=before,
        new_state=_state(row),
        reason=data.reason,
    )
    db.commit()
    return _view(row)


def history(db: Session, actor: Principal, resource_id: uuid.UUID) -> list[AuditEvent]:
    actor.require(Permission.VIEW_INCIDENTS)
    get_scoped(db, Resource, actor.organization_id, resource_id)
    return list(
        db.scalars(
            scoped(AuditEvent, actor.organization_id)
            .where(AuditEvent.target_id == resource_id)
            .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id)
            .limit(100)
        )
    )


def allocated(db: Session, organization_id: uuid.UUID) -> dict[uuid.UUID, int]:
    """Quantity already committed to each need by tasks that were not cancelled."""
    rows = db.execute(
        select(Task.need_id, func.sum(Task.quantity))
        .where(Task.organization_id == organization_id, Task.status != "cancelled")
        .group_by(Task.need_id)
    )
    return {need_id: int(total) for need_id, total in rows}


def _need_view(need: ResourceNeed, done: dict[uuid.UUID, int]) -> NeedView:
    return NeedView(
        id=need.id,
        incident_id=need.incident_id,
        resource_type=need.resource_type,
        quantity=need.quantity,
        allocated=done.get(need.id, 0),
        provenance=need.provenance,
    )


def list_needs(db: Session, actor: Principal, incident_id: uuid.UUID) -> list[NeedView]:
    actor.require(Permission.VIEW_INCIDENTS)
    org = actor.organization_id
    get_scoped(db, Incident, org, incident_id)
    done = allocated(db, org)
    rows = db.scalars(
        scoped(ResourceNeed, org)
        .where(ResourceNeed.incident_id == incident_id)
        .order_by(ResourceNeed.created_at, ResourceNeed.id)
    )
    return [_need_view(n, done) for n in rows]


def add_need(db: Session, actor: Principal, incident_id: uuid.UUID, data: NewNeed) -> NeedView:
    actor.require(Permission.CREATE_ALLOCATION)
    org = actor.organization_id
    incident = get_scoped(db, Incident, org, incident_id)
    if incident.status == IncidentStatus.REJECTED:
        raise Conflict("That incident was rejected.")
    need = ResourceNeed(organization_id=org, incident_id=incident_id, **data.model_dump())
    db.add(need)
    db.flush()
    audit.record(
        db,
        organization_id=org,
        actor_id=actor.user_id,
        action="need.created",
        target_type="need",
        target_id=need.id,
        previous_state=None,
        new_state=f"{data.resource_type}={data.quantity} ({data.provenance})",
        reason="Recorded need",
    )
    db.commit()
    return _need_view(need, {})


def update_need(db: Session, actor: Principal, need_id: uuid.UUID, data: NeedUpdate) -> NeedView:
    actor.require(Permission.CREATE_ALLOCATION)
    org = actor.organization_id
    get_scoped(db, ResourceNeed, org, need_id)
    need = db.get_one(ResourceNeed, need_id, with_for_update=True, populate_existing=True)
    done = allocated(db, org)
    if data.quantity < done.get(need.id, 0):
        raise Conflict("More than that is already allocated. Cancel tasks first.")
    before = need.quantity
    need.quantity = data.quantity
    audit.record(
        db,
        organization_id=org,
        actor_id=actor.user_id,
        action="need.updated",
        target_type="need",
        target_id=need.id,
        previous_state=str(before),
        new_state=str(data.quantity),
        reason=data.reason,
    )
    db.commit()
    return _need_view(need, done)
