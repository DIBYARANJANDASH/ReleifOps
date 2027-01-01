from pydantic import Field

from app.domain.enums import (
    AccessConstraint,
    DamageLevel,
    IncidentStatus,
    PriorityBand,
    Urgency,
)
from app.schemas.common import Contract


class RiskFactors(Contract):
    incident_status: IncidentStatus
    people_affected: int | None = Field(default=None, ge=0)
    urgency: Urgency | None = None
    damage: DamageLevel | None = None
    access: AccessConstraint | None = None


class FactorContribution(Contract):
    factor: str
    value: str
    points: int


class RiskAssessmentResult(Contract):
    score: int
    band: PriorityBand
    contributions: list[FactorContribution]
    missing_information: list[str]
    life_threatening_floor_applied: bool
    incident_status: IncidentStatus
    ruleset_version: str
