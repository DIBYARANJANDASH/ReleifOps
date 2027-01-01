"""Report Intelligence agent. An LLM response must parse into IncidentDraft or be rejected."""

from enum import StrEnum
from uuid import UUID

from pydantic import AwareDatetime, Field

from app.domain.enums import AccessConstraint, DamageLevel, IncidentType, ResourceType, Urgency
from app.schemas.common import Contract, GeoPoint


class QualityFlag(StrEnum):
    LOW_CONFIDENCE = "low_confidence"
    AMBIGUOUS_LOCATION = "ambiguous_location"
    CONTRADICTORY_CONTENT = "contradictory_content"
    POSSIBLE_PROMPT_INJECTION = "possible_prompt_injection"
    UNREADABLE_EVIDENCE = "unreadable_evidence"


class EvidenceText(Contract):
    evidence_id: UUID
    text: str


class ReportIntelligenceInput(Contract):
    report_id: UUID
    text: str
    evidence: list[EvidenceText] = []
    reported_location: GeoPoint | None = None
    location_description: str | None = None
    observed_at: AwareDatetime | None = None


class ReportedNeed(Contract):
    resource_type: ResourceType
    quantity: int | None = Field(default=None, ge=1)


class IncidentDraft(Contract):
    """Every fact is optional: unknown stays None, it is never guessed."""

    incident_type: IncidentType | None = None
    description: str | None = None
    location: GeoPoint | None = None
    location_description: str | None = None
    observed_at: AwareDatetime | None = None
    people_affected: int | None = Field(default=None, ge=0)
    urgency: Urgency | None = None
    damage: DamageLevel | None = None
    access: AccessConstraint | None = None
    needs: list[ReportedNeed] = []
    evidence_ids: list[UUID] = []
    quality_flags: list[QualityFlag] = []

    def missing_fields(self) -> list[str]:
        """Computed here rather than trusted from the model."""
        required = (
            "incident_type",
            "location",
            "observed_at",
            "people_affected",
            "urgency",
            "damage",
            "access",
        )
        missing = [name for name in required if getattr(self, name) is None]
        if not self.needs:
            missing.append("needs")
        return missing


class AnalysisOutcome(StrEnum):
    DRAFTED = "drafted"
    FAILED = "failed"  # extraction gave up: a person fills in the incident
