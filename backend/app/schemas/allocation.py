from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, Field

from app.domain.enums import PriorityBand, ResourceType
from app.schemas.common import Contract, GeoPoint

MAX_QUANTITY = 1_000_000


class Need(Contract):
    id: UUID
    incident_id: UUID
    resource_type: ResourceType
    quantity: int = Field(ge=1, le=MAX_QUANTITY)
    priority: PriorityBand
    location: GeoPoint | None = None


class Stock(Contract):
    """One inventory row as it was when the snapshot was taken."""

    id: UUID
    depot_id: UUID
    resource_type: ResourceType
    available: int = Field(ge=0, le=MAX_QUANTITY)
    load_per_unit: int = Field(default=0, ge=0, le=10_000)
    location: GeoPoint | None = None
    version: int = Field(ge=1)
    updated_at: AwareDatetime


class AllocationInput(Contract):
    needs: list[Need]
    stock: list[Stock]
    # Total load each depot can move. A depot that is not listed has no transport limit.
    depot_capacity: dict[UUID, Annotated[int, Field(ge=0)]] = {}
    as_of: AwareDatetime


class PlanStatus(StrEnum):
    OPTIMAL = "optimal"
    FEASIBLE = "feasible"  # valid, but the time limit stopped the proof of optimality
    NO_PLAN = "no_plan"


class AllocationLine(Contract):
    need_id: UUID
    stock_id: UUID
    quantity: int = Field(ge=1)
    distance_m: float | None  # straight line, estimated


class UnmetDemand(Contract):
    need_id: UUID
    quantity: int = Field(ge=1)


class AllocationPlan(Contract):
    status: PlanStatus
    lines: list[AllocationLine]
    unmet: list[UnmetDemand]
    assumptions: list[str]
    warnings: list[str]
    stock_versions: dict[UUID, int]  # re-checked at approval time
