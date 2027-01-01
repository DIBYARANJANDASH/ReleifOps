import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from geoalchemy2 import Geography, WKBElement
from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, column_property, mapped_column

from app.db.base import Base, Record, Tenant, member_fk, one_of, scoped_fk, scoped_unique
from app.domain.enums import (
    AccessConstraint,
    AllocationStatus,
    DamageLevel,
    IncidentStatus,
    IncidentType,
    PriorityBand,
    ReportStatus,
    ResourceType,
    SituationReportStatus,
    Urgency,
)
from app.schemas.intelligence import AnalysisOutcome

Point = Geography(geometry_type="POINT", srid=4326, spatial_index=True)
Time = DateTime(timezone=True)


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class TaskStatus(StrEnum):
    OPEN = "open"
    DONE = "done"
    CANCELLED = "cancelled"


# --- identity ---------------------------------------------------------------


class Organization(Record, Base):
    __tablename__ = "organizations"
    name: Mapped[str] = mapped_column(String(200))


class User(Record, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(320), unique=True)
    display_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(200))
    failed_logins: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(Time)


class Membership(Tenant, Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("organization_id", "user_id"), scoped_unique())
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    roles: Mapped[list[str]] = mapped_column(ARRAY(String(40)))
    active: Mapped[bool] = mapped_column(default=True)


class AuthSession(Tenant, Base):
    __tablename__ = "sessions"
    __table_args__ = (member_fk("user_id"),)
    user_id: Mapped[uuid.UUID] = mapped_column(index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(Time)


class AuditEvent(Tenant, Base):
    """Append only: a database trigger refuses updates and deletes."""

    __tablename__ = "audit_events"
    __table_args__ = (member_fk("actor_id"),)
    actor_id: Mapped[uuid.UUID]
    action: Mapped[str] = mapped_column(String(100))
    target_type: Mapped[str] = mapped_column(String(100))
    target_id: Mapped[uuid.UUID] = mapped_column(index=True)
    occurred_at: Mapped[datetime] = mapped_column(Time)
    previous_state: Mapped[str | None] = mapped_column(Text)
    new_state: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)


# --- reports and incidents --------------------------------------------------


class Report(Tenant, Base):
    """Original content as received. Never updated except for its status."""

    __tablename__ = "reports"
    __table_args__ = (
        scoped_unique(),
        UniqueConstraint("organization_id", "idempotency_key"),
        member_fk("reporter_id"),
        one_of("status", ReportStatus),
    )
    reporter_id: Mapped[uuid.UUID]
    text: Mapped[str] = mapped_column(Text)
    location: Mapped[WKBElement | None] = mapped_column(Point)
    location_description: Mapped[str | None] = mapped_column(String(500))
    observed_at: Mapped[datetime | None] = mapped_column(Time)
    status: Mapped[str] = mapped_column(String(40), default=ReportStatus.RECEIVED)
    idempotency_key: Mapped[str] = mapped_column(String(100))
    # Tells a retried submission apart from a different report reusing the key.
    content_hash: Mapped[str] = mapped_column(String(64), server_default="")
    latitude: Mapped[float | None] = column_property(func.ST_Y(func.geometry(location)))
    longitude: Mapped[float | None] = column_property(func.ST_X(func.geometry(location)))


class ReportAnalysis(Tenant, Base):
    """What was extracted, kept apart from the report as received."""

    __tablename__ = "report_analyses"
    __table_args__ = (
        UniqueConstraint("report_id", "workflow_version"),
        scoped_fk("report_id", "reports"),
        one_of("outcome", AnalysisOutcome),
    )
    report_id: Mapped[uuid.UUID]
    workflow_version: Mapped[str] = mapped_column(String(20))
    outcome: Mapped[str] = mapped_column(String(20))
    provider: Mapped[str] = mapped_column(String(100))
    draft: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    evidence_ids: Mapped[list[str]] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(String(100))


class EvidenceAsset(Tenant, Base):
    __tablename__ = "evidence_assets"
    __table_args__ = (
        scoped_unique(),
        scoped_fk("report_id", "reports"),
        UniqueConstraint("report_id", "sha256"),  # the same file is stored once per report
    )
    report_id: Mapped[uuid.UUID] = mapped_column(index=True)
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))


class Incident(Tenant, Base):
    __tablename__ = "incidents"
    __table_args__ = (
        scoped_unique(),
        one_of("status", IncidentStatus),
        one_of("incident_type", IncidentType),
        one_of("urgency", Urgency),
        one_of("damage", DamageLevel),
        one_of("access", AccessConstraint),
        CheckConstraint("people_affected >= 0", name="people_affected_not_negative"),
    )
    incident_type: Mapped[str | None] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(Text)
    location: Mapped[WKBElement | None] = mapped_column(Point)
    location_description: Mapped[str | None] = mapped_column(String(500))
    observed_at: Mapped[datetime | None] = mapped_column(Time)
    people_affected: Mapped[int | None]
    urgency: Mapped[str | None] = mapped_column(String(40))
    damage: Mapped[str | None] = mapped_column(String(40))
    access: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(40), default=IncidentStatus.UNVERIFIED)
    version: Mapped[int] = mapped_column(default=1)
    latitude: Mapped[float | None] = column_property(func.ST_Y(func.geometry(location)))
    longitude: Mapped[float | None] = column_property(func.ST_X(func.geometry(location)))

    __mapper_args__ = {"version_id_col": version}


class IncidentReportLink(Tenant, Base):
    __tablename__ = "incident_report_links"
    __table_args__ = (
        UniqueConstraint("report_id"),  # a report supports at most one incident
        scoped_fk("incident_id", "incidents"),
        scoped_fk("report_id", "reports"),
    )
    incident_id: Mapped[uuid.UUID] = mapped_column(index=True)
    report_id: Mapped[uuid.UUID]


class VerificationEvent(Tenant, Base):
    __tablename__ = "verification_events"
    __table_args__ = (
        scoped_fk("incident_id", "incidents"),
        member_fk("actor_id"),
        one_of("previous_status", IncidentStatus),
        one_of("new_status", IncidentStatus),
    )
    incident_id: Mapped[uuid.UUID] = mapped_column(index=True)
    actor_id: Mapped[uuid.UUID]
    previous_status: Mapped[str] = mapped_column(String(40))
    new_status: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(Text)


class RiskAssessment(Tenant, Base):
    __tablename__ = "risk_assessments"
    __table_args__ = (scoped_fk("incident_id", "incidents"), one_of("band", PriorityBand))
    incident_id: Mapped[uuid.UUID] = mapped_column(index=True)
    ruleset_version: Mapped[str] = mapped_column(String(20))
    score: Mapped[int]
    band: Mapped[str] = mapped_column(String(40))
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)


# --- resources and allocation -----------------------------------------------


class Resource(Tenant, Base):
    __tablename__ = "resources"
    __table_args__ = (
        scoped_unique(),
        UniqueConstraint("organization_id", "depot_id", "resource_type"),
        one_of("resource_type", ResourceType),
        CheckConstraint("available >= 0", name="available_not_negative"),
        CheckConstraint("load_per_unit >= 0", name="load_not_negative"),
    )
    depot_id: Mapped[uuid.UUID] = mapped_column(index=True)
    depot_name: Mapped[str] = mapped_column(String(200))
    resource_type: Mapped[str] = mapped_column(String(40))
    available: Mapped[int]
    load_per_unit: Mapped[int] = mapped_column(default=0)
    location: Mapped[WKBElement | None] = mapped_column(Point)
    version: Mapped[int] = mapped_column(default=1)
    updated_at: Mapped[datetime] = mapped_column(Time)
    latitude: Mapped[float | None] = column_property(func.ST_Y(func.geometry(location)))
    longitude: Mapped[float | None] = column_property(func.ST_X(func.geometry(location)))

    __mapper_args__ = {"version_id_col": version}


class ResourceNeed(Tenant, Base):
    __tablename__ = "resource_needs"
    __table_args__ = (
        scoped_unique(),
        scoped_fk("incident_id", "incidents"),
        one_of("resource_type", ResourceType),
        CheckConstraint("quantity > 0", name="quantity_positive"),
    )
    incident_id: Mapped[uuid.UUID] = mapped_column(index=True)
    resource_type: Mapped[str] = mapped_column(String(40))
    quantity: Mapped[int]
    provenance: Mapped[str] = mapped_column(String(20))


class AllocationProposal(Tenant, Base):
    __tablename__ = "allocation_proposals"
    __table_args__ = (
        scoped_unique(),
        member_fk("created_by"),
        one_of("status", AllocationStatus),
    )
    status: Mapped[str] = mapped_column(String(40), default=AllocationStatus.PROPOSED)
    plan: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_by: Mapped[uuid.UUID]


class Task(Tenant, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        # Re-running approval cannot create the same task twice.
        UniqueConstraint("allocation_id", "need_id", "resource_id"),
        scoped_fk("allocation_id", "allocation_proposals"),
        scoped_fk("need_id", "resource_needs"),
        scoped_fk("resource_id", "resources"),
        one_of("status", TaskStatus),
        CheckConstraint("quantity > 0", name="quantity_positive"),
    )
    allocation_id: Mapped[uuid.UUID] = mapped_column(index=True)
    need_id: Mapped[uuid.UUID]
    resource_id: Mapped[uuid.UUID]
    quantity: Mapped[int]
    status: Mapped[str] = mapped_column(String(40), default=TaskStatus.OPEN)


class SituationReport(Tenant, Base):
    __tablename__ = "situation_reports"
    __table_args__ = (member_fk("created_by"), one_of("status", SituationReportStatus))
    status: Mapped[str] = mapped_column(String(40), default=SituationReportStatus.DRAFT)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_by: Mapped[uuid.UUID]


class Job(Tenant, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("report_id", "kind", "workflow_version"),
        scoped_fk("report_id", "reports"),
        one_of("status", JobStatus),
    )
    report_id: Mapped[uuid.UUID]
    kind: Mapped[str] = mapped_column(String(40))
    workflow_version: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default=JobStatus.QUEUED, index=True)
    attempts: Mapped[int] = mapped_column(default=0)
    # Queued: not before this time. Running: the lease ends at this time.
    run_after: Mapped[datetime] = mapped_column(Time)
    last_error: Mapped[str | None] = mapped_column(Text)
