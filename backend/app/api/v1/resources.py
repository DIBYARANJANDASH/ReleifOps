from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.deps import Actor, Db
from app.schemas.decisions import AllocationDecision
from app.schemas.identity import AuditView
from app.schemas.resources import (
    NeedUpdate,
    NeedView,
    NewNeed,
    NewResource,
    ProposalEdit,
    ProposalRequest,
    ProposalView,
    ResourceUpdate,
    ResourceView,
    TaskUpdate,
    TaskView,
)
from app.services import allocations, resources

router = APIRouter()

Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


@router.get("/resources", tags=["resources"])
def list_resources(actor: Actor, db: Db) -> list[ResourceView]:
    return resources.list_resources(db, actor)


@router.post("/resources", status_code=201, tags=["resources"])
def create_resource(body: NewResource, actor: Actor, db: Db) -> ResourceView:
    return resources.create_resource(db, actor, body)


@router.patch("/resources/{resource_id}", tags=["resources"])
def update_resource(
    resource_id: UUID, body: ResourceUpdate, actor: Actor, db: Db
) -> ResourceView:
    return resources.update_resource(db, actor, resource_id, body)


@router.get("/resources/{resource_id}/history", tags=["resources"])
def resource_history(resource_id: UUID, actor: Actor, db: Db) -> list[AuditView]:
    rows = resources.history(db, actor, resource_id)
    return [AuditView.model_validate(r, from_attributes=True) for r in rows]


@router.get("/incidents/{incident_id}/needs", tags=["needs"])
def list_needs(incident_id: UUID, actor: Actor, db: Db) -> list[NeedView]:
    return resources.list_needs(db, actor, incident_id)


@router.post("/incidents/{incident_id}/needs", status_code=201, tags=["needs"])
def add_need(incident_id: UUID, body: NewNeed, actor: Actor, db: Db) -> NeedView:
    return resources.add_need(db, actor, incident_id, body)


@router.patch("/needs/{need_id}", tags=["needs"])
def update_need(need_id: UUID, body: NeedUpdate, actor: Actor, db: Db) -> NeedView:
    return resources.update_need(db, actor, need_id, body)


@router.post("/allocations/proposals", status_code=201, tags=["allocation"])
def propose(body: ProposalRequest, actor: Actor, db: Db) -> ProposalView:
    return allocations.propose(db, actor, body)


@router.get("/allocations", tags=["allocation"])
def list_proposals(
    actor: Actor, db: Db, limit: Limit = 20, offset: Offset = 0
) -> list[ProposalView]:
    return allocations.list_proposals(db, actor, limit, offset)


@router.post("/allocations/{proposal_id}/edit", status_code=201, tags=["allocation"])
def edit(proposal_id: UUID, body: ProposalEdit, actor: Actor, db: Db) -> ProposalView:
    return allocations.edit(db, actor, proposal_id, body)


@router.post("/allocations/{proposal_id}/decision", tags=["allocation"])
def decide(proposal_id: UUID, body: AllocationDecision, actor: Actor, db: Db) -> ProposalView:
    return allocations.decide(db, actor, proposal_id, body)


@router.get("/tasks", tags=["allocation"])
def list_tasks(
    actor: Actor, db: Db, incident_id: UUID | None = None, limit: Limit = 100, offset: Offset = 0
) -> list[TaskView]:
    return allocations.list_tasks(db, actor, incident_id, limit, offset)


@router.post("/tasks/{task_id}/status", tags=["allocation"])
def update_task(task_id: UUID, body: TaskUpdate, actor: Actor, db: Db) -> TaskView:
    return allocations.update_task(db, actor, task_id, body)
