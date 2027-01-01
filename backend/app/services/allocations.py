"""Allocation proposals and their approval. Nothing here dispatches anything."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AllocationProposal, Incident, Resource, ResourceNeed, Task
from app.db.scope import get_scoped, scoped
from app.domain import state_machines as sm
from app.domain.allocation import changed_stock, check_lines, propose_allocation
from app.domain.enums import AllocationStatus, IncidentStatus
from app.domain.permissions import Permission
from app.domain.risk import assess_risk
from app.schemas.allocation import AllocationInput, AllocationPlan, Need, Stock
from app.schemas.decisions import AllocationDecision
from app.schemas.resources import (
    PlannedNeed,
    PlannedStock,
    ProposalEdit,
    ProposalRequest,
    ProposalView,
    TaskUpdate,
    TaskView,
)
from app.schemas.risk import RiskFactors
from app.services import audit
from app.services.errors import Conflict
from app.services.principal import Principal
from app.services.resources import allocated, location_of

MAX_ROWS = 500  # keeps the optimizer's work, and the request time, bounded


def _gather(
    db: Session, org: uuid.UUID, include_unverified: bool, capacity: dict[uuid.UUID, int]
) -> tuple[AllocationInput, list[PlannedNeed], list[PlannedStock]]:
    statuses = [IncidentStatus.VERIFIED]
    if include_unverified:
        statuses += [
            IncidentStatus.UNVERIFIED,
            IncidentStatus.DISPUTED,
            IncidentStatus.CLARIFICATION_REQUESTED,
        ]
    done = allocated(db, org)
    needs, planned = [], []
    rows = db.execute(
        select(ResourceNeed, Incident)
        .join(Incident, Incident.id == ResourceNeed.incident_id)
        .where(ResourceNeed.organization_id == org, Incident.status.in_(statuses))
        .order_by(ResourceNeed.id)
    )
    for need, incident in rows:
        outstanding = need.quantity - done.get(need.id, 0)
        if outstanding <= 0:
            continue
        # Worked out now, so it reflects the incident as it stands.
        band = assess_risk(
            RiskFactors(
                incident_status=incident.status,
                people_affected=incident.people_affected,
                urgency=incident.urgency,
                damage=incident.damage,
                access=incident.access,
            )
        ).band
        needs.append(
            Need(
                id=need.id,
                incident_id=incident.id,
                resource_type=need.resource_type,
                quantity=outstanding,
                priority=band,
                location=location_of(incident),
            )
        )
        planned.append(
            PlannedNeed(
                need_id=need.id,
                incident_id=incident.id,
                incident_description=incident.description[:200],
                incident_status=incident.status,
                priority=band,
                resource_type=need.resource_type,
                quantity=outstanding,
            )
        )
    resources = db.scalars(scoped(Resource, org).order_by(Resource.id)).all()
    if len(needs) > MAX_ROWS or len(resources) > MAX_ROWS:
        raise Conflict(f"Too much to plan at once (limit {MAX_ROWS} needs or records).")
    stock = [
        Stock(
            id=r.id,
            depot_id=r.depot_id,
            resource_type=r.resource_type,
            available=r.available,
            load_per_unit=r.load_per_unit,
            location=location_of(r),
            version=r.version,
            updated_at=r.updated_at,
        )
        for r in resources
    ]
    shown = [
        PlannedStock(
            resource_id=r.id,
            depot_name=r.depot_name,
            resource_type=r.resource_type,
            available=r.available,
        )
        for r in resources
    ]
    data = AllocationInput(
        needs=needs, stock=stock, depot_capacity=capacity, as_of=datetime.now(UTC)
    )
    return data, planned, shown


def _current_versions(db: Session, org: uuid.UUID) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(Resource.id, Resource.version).where(Resource.organization_id == org)
    )
    return {row_id: version for row_id, version in rows}


def _view(db: Session, row: AllocationProposal) -> ProposalView:
    saved: dict[str, Any] = row.plan
    plan = AllocationPlan.model_validate(saved["plan"])
    changed = []
    if row.status == AllocationStatus.PROPOSED:
        changed = changed_stock(plan.stock_versions, _current_versions(db, row.organization_id))
    return ProposalView(
        id=row.id,
        status=row.status,
        created_at=row.created_at,
        created_by=row.created_by,
        include_unverified=saved["include_unverified"],
        plan=plan,
        needs=saved["needs"],
        stock=saved["stock"],
        changed_resource_ids=changed,
    )


def _store(
    db: Session,
    actor: Principal,
    plan: AllocationPlan,
    planned: list[PlannedNeed],
    shown: list[PlannedStock],
    include_unverified: bool,
    capacity: dict[uuid.UUID, int],
    reason: str,
) -> AllocationProposal:
    if include_unverified and any(n.incident_status != IncidentStatus.VERIFIED for n in planned):
        warning = "This plan includes incidents that are NOT verified."
        plan = plan.model_copy(update={"warnings": [warning, *plan.warnings]})
    row = AllocationProposal(
        organization_id=actor.organization_id,
        status=AllocationStatus.PROPOSED,
        created_by=actor.user_id,
        plan={
            "plan": plan.model_dump(mode="json"),
            "needs": [n.model_dump(mode="json") for n in planned],
            "stock": [s.model_dump(mode="json") for s in shown],
            "include_unverified": include_unverified,
            "depot_capacity": {str(k): v for k, v in capacity.items()},
        },
    )
    db.add(row)
    db.flush()
    audit.record(
        db,
        organization_id=actor.organization_id,
        actor_id=actor.user_id,
        action="allocation.proposed",
        target_type="allocation",
        target_id=row.id,
        previous_state=None,
        new_state=AllocationStatus.PROPOSED,
        reason=reason,
    )
    return row


def propose(db: Session, actor: Principal, request: ProposalRequest) -> ProposalView:
    actor.require(Permission.CREATE_ALLOCATION)
    data, planned, shown = _gather(
        db, actor.organization_id, request.include_unverified, request.depot_capacity
    )
    if not planned:
        raise Conflict("There is no outstanding need to plan for.")
    row = _store(
        db,
        actor,
        propose_allocation(data),
        planned,
        shown,
        request.include_unverified,
        request.depot_capacity,
        "Generated by optimizer",
    )
    db.commit()
    db.refresh(row)
    return _view(db, row)


def list_proposals(db: Session, actor: Principal, limit: int, offset: int) -> list[ProposalView]:
    actor.require(Permission.VIEW_INCIDENTS)
    rows = db.scalars(
        scoped(AllocationProposal, actor.organization_id)
        .order_by(AllocationProposal.created_at.desc(), AllocationProposal.id)
        .limit(limit)
        .offset(offset)
    )
    return [_view(db, r) for r in rows]


def _locked_proposal(db: Session, actor: Principal, proposal_id: uuid.UUID) -> AllocationProposal:
    get_scoped(db, AllocationProposal, actor.organization_id, proposal_id)
    return db.get_one(
        AllocationProposal, proposal_id, with_for_update=True, populate_existing=True
    )


def _move(row: AllocationProposal, target: AllocationStatus) -> AllocationStatus:
    before = AllocationStatus(row.status)
    try:
        sm.ensure_transition(sm.ALLOCATION, before, target)
    except sm.InvalidTransition as error:
        raise Conflict(f"This proposal is already '{before}'.") from error
    row.status = target
    return before


def edit(
    db: Session, actor: Principal, proposal_id: uuid.UUID, change: ProposalEdit
) -> ProposalView:
    """A person's version of the plan becomes a new proposal, still awaiting approval."""
    actor.require(Permission.CREATE_ALLOCATION)
    old = _locked_proposal(db, actor, proposal_id)
    _move(old, AllocationStatus.SUPERSEDED)
    include = old.plan["include_unverified"]
    capacity = {uuid.UUID(k): v for k, v in old.plan["depot_capacity"].items()}
    data, planned, shown = _gather(db, actor.organization_id, include, capacity)
    quantities = {(x.need_id, x.resource_id): x.quantity for x in change.lines}
    if len(quantities) != len(change.lines):
        raise Conflict("The same need and inventory record appear twice.")
    try:
        lines, unmet = check_lines(data, quantities)
    except ValueError as error:
        raise Conflict(str(error)) from error
    original = AllocationPlan.model_validate(old.plan["plan"])
    plan = AllocationPlan(
        status="feasible",
        lines=lines,
        unmet=unmet,
        assumptions=["Edited by a person; not optimized.", *original.assumptions[1:]],
        warnings=[],
        stock_versions={s.id: s.version for s in data.stock},
    )
    row = _store(db, actor, plan, planned, shown, include, capacity, change.reason)
    audit.record(
        db,
        organization_id=actor.organization_id,
        actor_id=actor.user_id,
        action="allocation.superseded",
        target_type="allocation",
        target_id=old.id,
        previous_state=AllocationStatus.PROPOSED,
        new_state=f"superseded by {row.id}",
        reason=change.reason,
    )
    db.commit()
    db.refresh(row)
    return _view(db, row)


def _apply(db: Session, org: uuid.UUID, row: AllocationProposal) -> None:
    """Takes stock and creates tasks, after re-checking that the plan still holds."""
    plan = AllocationPlan.model_validate(row.plan["plan"])
    if not plan.lines:
        raise Conflict("This plan allocates nothing.")
    # Locked in one order, so two approvals cannot deadlock.
    stock = {
        r.id: r
        for r in db.scalars(
            scoped(Resource, org)
            .where(Resource.id.in_({x.stock_id for x in plan.lines}))
            .order_by(Resource.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    }
    needs = {
        n.id: n
        for n in db.scalars(
            scoped(ResourceNeed, org)
            .where(ResourceNeed.id.in_({x.need_id for x in plan.lines}))
            .order_by(ResourceNeed.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    }
    used = {x.stock_id: plan.stock_versions[x.stock_id] for x in plan.lines}
    if changed_stock(used, {k: r.version for k, r in stock.items()}):
        raise Conflict("Inventory changed since this plan was made. Generate a new one.")
    done = allocated(db, org)
    planned_status = {uuid.UUID(n["need_id"]): n["incident_status"] for n in row.plan["needs"]}
    for need_id, need in needs.items():
        asked = sum(x.quantity for x in plan.lines if x.need_id == need_id)
        if asked > need.quantity - done.get(need_id, 0):
            raise Conflict("A need was reduced or already supplied. Generate a new plan.")
        incident = db.get_one(
            Incident, need.incident_id, with_for_update=True, populate_existing=True
        )
        if incident.status != planned_status[need_id]:
            raise Conflict("An incident's status changed since this plan. Generate a new one.")
    now = datetime.now(UTC)
    for line in plan.lines:
        resource = stock[line.stock_id]
        resource.available -= line.quantity
        resource.updated_at = now
        db.add(
            Task(
                organization_id=org,
                allocation_id=row.id,
                need_id=line.need_id,
                resource_id=line.stock_id,
                quantity=line.quantity,
                status="open",
            )
        )


def decide(
    db: Session, actor: Principal, proposal_id: uuid.UUID, decision: AllocationDecision
) -> ProposalView:
    actor.require(Permission.DECIDE_ALLOCATION)
    row = _locked_proposal(db, actor, proposal_id)
    before = _move(row, decision.status)
    if decision.status is AllocationStatus.APPROVED:
        _apply(db, actor.organization_id, row)
    audit.record(
        db,
        organization_id=actor.organization_id,
        actor_id=actor.user_id,
        action=f"allocation.{decision.status}",
        target_type="allocation",
        target_id=row.id,
        previous_state=before,
        new_state=decision.status,
        reason=decision.reason,
    )
    db.commit()
    return _view(db, row)


def _task_query(org: uuid.UUID):  # type: ignore[no-untyped-def]
    return (
        select(Task, Resource, Incident)
        .join(Resource, Resource.id == Task.resource_id)
        .join(ResourceNeed, ResourceNeed.id == Task.need_id)
        .join(Incident, Incident.id == ResourceNeed.incident_id)
        .where(Task.organization_id == org)
    )


def _task_view(task: Task, resource: Resource, incident: Incident) -> TaskView:
    return TaskView(
        id=task.id,
        allocation_id=task.allocation_id,
        incident_id=incident.id,
        incident_status=incident.status,
        depot_name=resource.depot_name,
        resource_type=resource.resource_type,
        quantity=task.quantity,
        status=task.status,
        created_at=task.created_at,
    )


def list_tasks(
    db: Session, actor: Principal, incident_id: uuid.UUID | None, limit: int, offset: int
) -> list[TaskView]:
    actor.require(Permission.VIEW_INCIDENTS)
    query = _task_query(actor.organization_id)
    if incident_id:
        query = query.where(Incident.id == incident_id)
    query = query.order_by(Task.created_at.desc(), Task.id).limit(limit).offset(offset)
    return [_task_view(*row) for row in db.execute(query)]


def update_task(
    db: Session, actor: Principal, task_id: uuid.UUID, change: TaskUpdate
) -> TaskView:
    actor.require(Permission.DECIDE_ALLOCATION)
    org = actor.organization_id
    get_scoped(db, Task, org, task_id)
    task = db.get_one(Task, task_id, with_for_update=True, populate_existing=True)
    if task.status != "open":
        raise Conflict(f"This task is already {task.status}.")
    task.status = change.status
    if change.status == "cancelled":  # the goods go back into inventory
        resource = db.get_one(
            Resource, task.resource_id, with_for_update=True, populate_existing=True
        )
        resource.available += task.quantity
        resource.updated_at = datetime.now(UTC)
    audit.record(
        db,
        organization_id=org,
        actor_id=actor.user_id,
        action=f"task.{change.status}",
        target_type="task",
        target_id=task.id,
        previous_state="open",
        new_state=change.status,
        reason=change.reason,
    )
    db.commit()
    return _task_view(*db.execute(_task_query(org).where(Task.id == task_id)).one())
