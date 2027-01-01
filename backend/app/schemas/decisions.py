"""Human decisions and the audit record each one produces."""

from enum import StrEnum
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from app.domain.enums import AllocationStatus, IncidentStatus, SituationReportStatus
from app.schemas.common import Contract
from app.schemas.incidents import IncidentFields

Reason = Field(min_length=3, max_length=2000)


class ReviewAction(StrEnum):
    CREATE_INCIDENT = "create_incident"
    LINK_TO_INCIDENT = "link_to_incident"
    REQUEST_CLARIFICATION = "request_clarification"
    REJECT = "reject"
    REOPEN = "reopen"  # undo a rejection


class ReportReview(Contract):
    action: ReviewAction
    incident_id: UUID | None = None
    # The reviewer's own version of the facts. Without it, the machine draft is used.
    incident: IncidentFields | None = None
    reason: str = Reason

    @model_validator(mode="after")
    def incident_id_matches_action(self) -> "ReportReview":
        if (self.action is ReviewAction.LINK_TO_INCIDENT) != (self.incident_id is not None):
            raise ValueError("incident_id is required for link_to_incident, and only for it")
        if self.incident is not None and self.action is not ReviewAction.CREATE_INCIDENT:
            raise ValueError("incident is only for create_incident")
        return self


class IncidentVerification(Contract):
    status: IncidentStatus
    reason: str = Reason


class AllocationDecision(Contract):
    status: AllocationStatus
    reason: str = Reason

    @model_validator(mode="after")
    def is_a_human_outcome(self) -> "AllocationDecision":
        if self.status not in (AllocationStatus.APPROVED, AllocationStatus.REJECTED):
            raise ValueError("a decision approves or rejects")
        return self


class SituationReportDecision(Contract):
    status: SituationReportStatus
    reason: str = Reason

    @model_validator(mode="after")
    def is_a_human_outcome(self) -> "SituationReportDecision":
        if self.status is SituationReportStatus.DRAFT:
            raise ValueError("a decision approves or rejects")
        return self


class AuditRecord(Contract):
    organization_id: UUID
    actor_id: UUID
    action: str = Field(min_length=1)
    target_type: str = Field(min_length=1)
    target_id: UUID
    occurred_at: AwareDatetime
    previous_state: str | None
    new_state: str
    reason: str = Reason
