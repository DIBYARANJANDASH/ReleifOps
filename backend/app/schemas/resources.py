from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field

from app.domain.enums import (
    AllocationStatus,
    IncidentStatus,
    PriorityBand,
    Provenance,
    ResourceType,
)
from app.schemas.allocation import MAX_QUANTITY, AllocationPlan
from app.schemas.common import Contract, GeoPoint
from app.schemas.decisions import Reason

Quantity = Annotated[int, Field(ge=1, le=MAX_QUANTITY)]
Stocked = Annotated[int, Field(ge=0, le=MAX_QUANTITY)]
Load = Annotated[int, Field(ge=0, le=10_000)]


class NewResource(Contract):
    depot_name: str = Field(min_length=1, max_length=200)
    resource_type: ResourceType
    available: Stocked
    load_per_unit: Load = 0
    location: GeoPoint | None = None


class ResourceUpdate(Contract):
    version: int = Field(ge=1)  # what the editor was looking at
    available: Stocked | None = None
    load_per_unit: Load | None = None
    location: GeoPoint | None = None
    reason: str = Reason


class ResourceView(Contract):
    id: UUID
    depot_id: UUID
    depot_name: str
    resource_type: ResourceType
    available: int
    load_per_unit: int
    location: GeoPoint | None
    version: int
    updated_at: AwareDatetime
    stale: bool


class NewNeed(Contract):
    resource_type: ResourceType
    quantity: Quantity
    # How the figure is known. "extracted" is reserved for machine suggestions.
    provenance: Literal[Provenance.REPORTED, Provenance.ESTIMATED, Provenance.VERIFIED]


class NeedUpdate(Contract):
    quantity: Quantity
    reason: str = Reason


class NeedView(Contract):
    id: UUID
    incident_id: UUID
    resource_type: ResourceType
    quantity: int
    allocated: int
    provenance: Provenance


class ProposalRequest(Contract):
    include_unverified: bool = False
    # Total load each depot can move. Omitted depots have no limit.
    depot_capacity: dict[UUID, Annotated[int, Field(ge=0, le=1_000_000_000)]] = {}


class EditedLine(Contract):
    need_id: UUID
    resource_id: UUID
    quantity: Quantity


class ProposalEdit(Contract):
    lines: list[EditedLine] = Field(max_length=2000)
    reason: str = Reason


class PlannedNeed(Contract):
    """A need as it was when the plan was made."""

    need_id: UUID
    incident_id: UUID
    incident_description: str
    incident_status: IncidentStatus
    priority: PriorityBand
    resource_type: ResourceType
    quantity: int


class PlannedStock(Contract):
    resource_id: UUID
    depot_name: str
    resource_type: ResourceType
    available: int


class ProposalView(Contract):
    id: UUID
    status: AllocationStatus
    created_at: AwareDatetime
    created_by: UUID
    include_unverified: bool
    plan: AllocationPlan
    needs: list[PlannedNeed]
    stock: list[PlannedStock]
    changed_resource_ids: list[UUID]  # non-empty on a proposed plan: it cannot be approved


class TaskView(Contract):
    id: UUID
    allocation_id: UUID
    incident_id: UUID
    incident_status: IncidentStatus
    depot_name: str
    resource_type: ResourceType
    quantity: int
    status: Literal["open", "done", "cancelled"]
    created_at: AwareDatetime


class TaskUpdate(Contract):
    status: Literal["done", "cancelled"]
    reason: str = Reason
