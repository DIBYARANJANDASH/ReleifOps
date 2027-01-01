"""Verification assistant: suggests, never decides."""

from uuid import UUID

from pydantic import AwareDatetime, Field

from app.domain.enums import AccessConstraint, DamageLevel, IncidentType, Provenance
from app.schemas.common import Contract, GeoPoint
from app.schemas.intelligence import AnalysisOutcome, IncidentDraft


class ComparableRecord(Contract):
    id: UUID
    organization_id: UUID
    description: str
    incident_type: IncidentType | None = None
    location: GeoPoint | None = None
    observed_at: AwareDatetime | None = None
    people_affected: int | None = Field(default=None, ge=0)
    damage: DamageLevel | None = None
    access: AccessConstraint | None = None


class Conflict(Contract):
    field: str
    subject_value: str
    candidate_value: str


class DuplicateCandidate(Contract):
    candidate_id: UUID
    similarity: float = Field(ge=0, le=1)
    signals: dict[str, float]
    distance_m: float | None
    hours_apart: float | None
    conflicts: list[Conflict]


class AnalysisView(Contract):
    """Machine suggestions for a reviewer. Nothing here is verified."""

    report_id: UUID
    outcome: AnalysisOutcome | None  # None: not processed yet
    provider: str | None
    analysed_at: AwareDatetime | None
    provenance: Provenance = Provenance.EXTRACTED
    draft: IncidentDraft | None
    missing_information: list[str]
    unanalysed_evidence_ids: list[UUID]
    duplicate_incidents: list[DuplicateCandidate]
    duplicate_reports: list[DuplicateCandidate]
