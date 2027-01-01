from uuid import UUID

from pydantic import AwareDatetime, Field

from app.domain.enums import AccessConstraint, DamageLevel, IncidentStatus, IncidentType, Urgency
from app.schemas.common import Contract, GeoPoint
from app.schemas.risk import RiskAssessmentResult


class IncidentFields(Contract):
    incident_type: IncidentType | None = None
    description: str = Field(min_length=1, max_length=10_000)
    location: GeoPoint | None = None
    location_description: str | None = Field(default=None, max_length=500)
    observed_at: AwareDatetime | None = None
    people_affected: int | None = Field(default=None, ge=0, le=10_000_000)
    urgency: Urgency | None = None
    damage: DamageLevel | None = None
    access: AccessConstraint | None = None


class VerificationEventView(Contract):
    actor_id: UUID
    previous_status: IncidentStatus
    new_status: IncidentStatus
    reason: str
    created_at: AwareDatetime


class IncidentSummary(IncidentFields):
    id: UUID
    status: IncidentStatus
    created_at: AwareDatetime
    latest_risk: RiskAssessmentResult | None


class IncidentDetail(IncidentSummary):
    report_ids: list[UUID]
    verification_history: list[VerificationEventView]
