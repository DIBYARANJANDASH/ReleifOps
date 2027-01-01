"""Resource allocation with OR-Tools CP-SAT. Produces a proposal; it never dispatches."""

from datetime import timedelta
from uuid import UUID

from ortools.sat.python import cp_model

from app.domain.duplicates import distance_m
from app.domain.enums import PriorityBand
from app.schemas.allocation import (
    AllocationInput,
    AllocationLine,
    AllocationPlan,
    PlanStatus,
    UnmetDemand,
)

PRIORITY_WEIGHT = {
    PriorityBand.CRITICAL: 8,
    PriorityBand.HIGH: 4,
    PriorityBand.MEDIUM: 2,
    PriorityBand.UNASSESSED: 2,
    PriorityBand.LOW: 1,
}
STALE_AFTER = timedelta(hours=24)


def changed_stock(plan_versions: dict[UUID, int], current_versions: dict[UUID, int]) -> list[UUID]:
    """Stock rows that changed or vanished since the plan was made. Non-empty blocks approval."""
    return sorted(
        (sid for sid, v in plan_versions.items() if current_versions.get(sid) != v), key=str
    )


def _solver(time_limit_s: float) -> cp_model.CpSolver:
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_s
    solver.parameters.num_workers = 1  # same input, same plan
    solver.parameters.random_seed = 0
    return solver


def _require_unique(ids: list[UUID], label: str) -> None:
    if len(ids) != len(set(ids)):
        raise ValueError(f"duplicate {label} id")


def propose_allocation(data: AllocationInput, time_limit_s: float = 10.0) -> AllocationPlan:
    _require_unique([n.id for n in data.needs], "need")
    _require_unique([s.id for s in data.stock], "stock")
    needs = sorted(data.needs, key=lambda n: str(n.id))
    stock = sorted(data.stock, key=lambda s: str(s.id))

    model = cp_model.CpModel()
    pairs = {
        (n.id, s.id): model.new_int_var(0, min(n.quantity, s.available), f"x_{n.id}_{s.id}")
        for n in needs
        for s in stock
        if n.resource_type == s.resource_type and s.available > 0
    }
    for n in needs:
        model.add(sum(v for (nid, _), v in pairs.items() if nid == n.id) <= n.quantity)
    for s in stock:
        model.add(sum(v for (_, sid), v in pairs.items() if sid == s.id) <= s.available)
    for depot, capacity in data.depot_capacity.items():
        model.add(
            sum(
                s.load_per_unit * v
                for s in stock
                if s.depot_id == depot
                for (_, sid), v in pairs.items()
                if sid == s.id
            )
            <= capacity
        )

    distances: dict[tuple[UUID, UUID], float | None] = {}
    for n in needs:
        for s in stock:
            if (n.id, s.id) in pairs:
                distances[n.id, s.id] = (
                    distance_m(n.location, s.location) if n.location and s.location else None
                )
    unknown_cost = int(max((d for d in distances.values() if d is not None), default=0)) + 1

    weight = {n.id: PRIORITY_WEIGHT[n.priority] for n in needs}
    served = sum(weight[nid] * v for (nid, _), v in pairs.items())
    travel = sum(
        (unknown_cost if distances[key] is None else int(distances[key] or 0)) * v
        for key, v in pairs.items()
    )

    # Two passes: first serve as much weighted demand as possible, then shorten travel.
    model.maximize(served)
    solver = _solver(time_limit_s)
    status = solver.solve(model)
    values: dict[tuple[UUID, UUID], int] = {}
    proven = status == cp_model.OPTIMAL
    solved = status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    if solved:
        values = {key: solver.value(v) for key, v in pairs.items()}
        model.add(served >= round(solver.objective_value))
        for key, v in pairs.items():
            model.add_hint(v, values[key])
        model.minimize(travel)
        second = _solver(time_limit_s)
        status = second.solve(model)
        proven = proven and status == cp_model.OPTIMAL
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            values = {key: second.value(v) for key, v in pairs.items()}

    lines = [
        AllocationLine(need_id=nid, stock_id=sid, quantity=q, distance_m=distances[nid, sid])
        for (nid, sid), q in values.items()
        if q > 0
    ]
    unmet = [
        UnmetDemand(need_id=n.id, quantity=short)
        for n in needs
        if (short := n.quantity - sum(x.quantity for x in lines if x.need_id == n.id)) > 0
    ]

    assumptions = [
        "Higher priority bands are served first when stock of the same type is short "
        "(weights: critical 8, high 4, medium 2, unassessed 2, low 1).",
        "Distances are straight-line estimates, not road routes.",
        "Only the listed depot transport capacities are enforced.",
    ]
    warnings = []
    if data.depot_capacity:
        assumptions.append(
            "Under a shared transport limit, priority weights are compared per unit, "
            "across resource types."
        )
    if any(d is None for d in distances.values()):
        warnings.append("Some locations are missing; those distances are unknown.")
    stale = [s for s in stock if data.as_of - s.updated_at > STALE_AFTER]
    if stale:
        warnings.append(
            f"{len(stale)} inventory record(s) not updated for over 24 hours: confirm stock."
        )
    if not solved:
        warnings.append("The solver found no plan within its time limit.")

    return AllocationPlan(
        status=(
            PlanStatus.NO_PLAN if not solved
            else PlanStatus.OPTIMAL if proven
            else PlanStatus.FEASIBLE
        ),
        lines=lines,
        unmet=unmet,
        assumptions=assumptions,
        warnings=warnings,
        stock_versions={s.id: s.version for s in stock},
    )


def check_lines(
    data: AllocationInput, quantities: dict[tuple[UUID, UUID], int]
) -> tuple[list[AllocationLine], list[UnmetDemand]]:
    """Validates a plan a person edited, keyed by (need id, stock id).

    Raises ValueError naming the first rule broken.
    """
    needs = {n.id: n for n in data.needs}
    stock = {s.id: s for s in data.stock}
    lines = []
    for (need_id, stock_id), quantity in sorted(quantities.items(), key=str):
        need, row = needs.get(need_id), stock.get(stock_id)
        if need is None or row is None:
            raise ValueError("A line refers to an unknown need or inventory record.")
        if need.resource_type != row.resource_type:
            raise ValueError("A line supplies a need with the wrong resource type.")
        if quantity < 1:
            raise ValueError("Line quantities must be at least 1.")
        metres = (
            distance_m(need.location, row.location) if need.location and row.location else None
        )
        lines.append(
            AllocationLine(need_id=need_id, stock_id=stock_id, quantity=quantity, distance_m=metres)
        )
    for need in data.needs:
        if sum(x.quantity for x in lines if x.need_id == need.id) > need.quantity:
            raise ValueError("A need would receive more than it still requires.")
    for row in data.stock:
        if sum(x.quantity for x in lines if x.stock_id == row.id) > row.available:
            raise ValueError("A line takes more than the inventory holds.")
    for depot, capacity in data.depot_capacity.items():
        load = sum(
            x.quantity * stock[x.stock_id].load_per_unit
            for x in lines
            if stock[x.stock_id].depot_id == depot
        )
        if load > capacity:
            raise ValueError("A depot would exceed its transport capacity.")
    unmet = [
        UnmetDemand(need_id=n.id, quantity=short)
        for n in data.needs
        if (short := n.quantity - sum(x.quantity for x in lines if x.need_id == n.id)) > 0
    ]
    return lines, unmet
