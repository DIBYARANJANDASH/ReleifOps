from uuid import UUID

from pydantic import AwareDatetime

from app.domain.enums import IncidentStatus, IncidentType, PriorityBand
from app.schemas.common import Contract


class Shortage(Contract):
    resource_type: str
    needed: int
    available: int


class PriorityIncident(Contract):
    id: UUID
    incident_type: IncidentType | None
    description: str
    status: IncidentStatus
    band: PriorityBand


class Activity(Contract):
    id: UUID
    action: str
    target_type: str
    target_id: UUID
    occurred_at: AwareDatetime


class Overview(Contract):
    incidents_by_status: dict[str, int]
    reports_awaiting_review: int
    reports_processing: int
    priority_incidents: list[PriorityIncident]
    shortages: list[Shortage]
    recent_activity: list[Activity]
