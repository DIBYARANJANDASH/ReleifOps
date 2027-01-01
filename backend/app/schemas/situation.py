from uuid import UUID

from pydantic import AwareDatetime, Field

from app.domain.enums import (
    IncidentStatus,
    IncidentType,
    PriorityBand,
    ReportStatus,
    ResourceType,
    SituationReportStatus,
)
from app.schemas.common import Contract, GeoPoint, SourceRef


class Claim(Contract):
    text: str = Field(min_length=1)
    sources: list[SourceRef] = Field(min_length=1)


class SituationReportDraft(Contract):
    generated_at: AwareDatetime
    overview: list[Claim] = []  # machine-written from the claims below, if a model is set up
    notes: list[str] = []
    verified_incidents: list[Claim] = []
    unverified_reports: list[Claim] = []
    geographic_distribution: list[Claim] = []
    resource_availability: list[Claim] = []
    resource_shortages: list[Claim] = []
    recent_changes: list[Claim] = []
    unresolved_issues: list[Claim] = []


class IncidentFact(Contract):
    id: UUID
    status: IncidentStatus
    incident_type: IncidentType | None
    place: str | None
    location: GeoPoint | None
    people_affected: int | None
    priority: PriorityBand
    missing: list[str]
    recorded_at: AwareDatetime
    report_ids: list[UUID]


class PendingReport(Contract):
    """Only what is safe to repeat: never the reporter's words."""

    id: UUID
    status: ReportStatus
    received_at: AwareDatetime


class StockFact(Contract):
    id: UUID
    depot_name: str
    resource_type: ResourceType
    available: int
    updated_at: AwareDatetime


class NeedFact(Contract):
    id: UUID
    incident_id: UUID
    resource_type: ResourceType
    outstanding: int
    recorded_at: AwareDatetime


class ChangeFact(Contract):
    audit_id: UUID
    action: str
    target_type: str
    target_id: UUID
    previous_state: str | None
    new_state: str
    occurred_at: AwareDatetime


class SituationInput(Contract):
    as_of: AwareDatetime
    incidents: list[IncidentFact] = []
    pending_reports: list[PendingReport] = []
    stock: list[StockFact] = []
    needs: list[NeedFact] = []
    changes: list[ChangeFact] = []


class SituationView(Contract):
    id: UUID
    status: SituationReportStatus
    created_by: UUID
    draft: SituationReportDraft
    # Incidents whose status changed since drafting. Non-empty: it cannot be approved.
    outdated_incident_ids: list[UUID]
