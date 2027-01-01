from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.domain.allocation import changed_stock, check_lines, propose_allocation
from app.domain.enums import PriorityBand, ResourceType
from app.schemas.allocation import AllocationInput, Need, PlanStatus, Stock
from app.schemas.common import GeoPoint

NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)
NEAR = GeoPoint(latitude=20.30, longitude=85.82)
FAR = GeoPoint(latitude=21.30, longitude=85.82)


def need(quantity=10, priority=PriorityBand.HIGH, **kwargs):
    return Need(
        id=uuid4(),
        incident_id=uuid4(),
        resource_type=kwargs.pop("resource_type", ResourceType.FOOD),
        quantity=quantity,
        priority=priority,
        **{"location": NEAR, **kwargs},
    )


def stock(available=10, **kwargs):
    defaults = {
        "id": uuid4(),
        "depot_id": uuid4(),
        "resource_type": ResourceType.FOOD,
        "location": NEAR,
        "version": 1,
        "updated_at": NOW,
    }
    return Stock(available=available, **{**defaults, **kwargs})


def plan(needs, rows, **kwargs):
    return propose_allocation(AllocationInput(needs=needs, stock=rows, as_of=NOW, **kwargs))


def test_insufficient_stock_goes_to_higher_priority_and_reports_unmet():
    low, critical = need(priority=PriorityBand.LOW), need(priority=PriorityBand.CRITICAL)
    result = plan([low, critical], [stock(available=12)])
    assert result.status is PlanStatus.OPTIMAL
    sent = {line.need_id: line.quantity for line in result.lines}
    assert sent == {critical.id: 10, low.id: 2}
    assert [(u.need_id, u.quantity) for u in result.unmet] == [(low.id, 8)]


def test_nearest_depot_is_preferred():
    near, far = stock(), stock(location=FAR)
    result = plan([need()], [far, near])
    assert [line.stock_id for line in result.lines] == [near.id]


def test_resource_types_are_not_mixed():
    result = plan([need(resource_type=ResourceType.DRINKING_WATER)], [stock()])
    assert result.lines == []
    assert result.unmet[0].quantity == 10


def test_transport_capacity_limits_a_depot():
    row = stock(available=100, load_per_unit=3)
    result = plan([need(quantity=50)], [row], depot_capacity={row.depot_id: 30})
    assert sum(line.quantity for line in result.lines) == 10


def test_empty_inputs():
    assert plan([], []).lines == []
    assert plan([need()], []).unmet[0].quantity == 10


def test_stale_and_unlocated_inventory_are_flagged():
    row = stock(updated_at=NOW - timedelta(days=3), location=None)
    result = plan([need()], [row])
    assert any("24 hours" in w for w in result.warnings)
    assert result.lines[0].distance_m is None


def test_changed_inventory_is_detected_before_approval():
    row, gone = stock(), stock()
    result = plan([need(quantity=20)], [row, gone])
    assert changed_stock(result.stock_versions, result.stock_versions) == []
    assert changed_stock(result.stock_versions, {row.id: 2}) == sorted([row.id, gone.id], key=str)


def test_same_input_gives_same_plan():
    needs, rows = [need(), need()], [stock(), stock()]
    assert plan(needs, rows) == plan(list(reversed(needs)), list(reversed(rows)))


def test_bad_inputs_are_refused():
    row = stock()
    with pytest.raises(ValueError):
        plan([need()], [row, row])
    with pytest.raises(ValidationError):
        plan([], [], depot_capacity={uuid4(): -1})
    with pytest.raises(ValidationError):
        stock(available=-1)


def test_a_plan_edited_by_a_person_is_checked():
    wanted, row = need(quantity=10), stock(available=6, load_per_unit=2)
    data = AllocationInput(
        needs=[wanted], stock=[row], as_of=NOW, depot_capacity={row.depot_id: 10}
    )
    lines, unmet = check_lines(data, {(wanted.id, row.id): 5})
    assert lines[0].quantity == 5 and unmet[0].quantity == 5
    for quantities, message in [
        ({(wanted.id, row.id): 11}, "more than it still requires"),
        ({(wanted.id, row.id): 7}, "than the inventory holds"),
        ({(wanted.id, row.id): 6}, "transport capacity"),
        ({(wanted.id, uuid4()): 1}, "unknown"),
    ]:
        with pytest.raises(ValueError, match=message):
            check_lines(data, quantities)
    water = stock(resource_type=ResourceType.DRINKING_WATER)
    with pytest.raises(ValueError, match="wrong resource type"):
        check_lines(
            AllocationInput(needs=[wanted], stock=[water], as_of=NOW), {(wanted.id, water.id): 1}
        )
