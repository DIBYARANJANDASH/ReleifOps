import pytest
from sqlalchemy import func, select

from app.db.models import AuditEvent, Task

from .conftest import signed_in
from .test_reports import people  # noqa: F401
from .test_review import INCIDENTS, reported, review, team, verify  # noqa: F401

RESOURCES = "/api/v1/resources"
PROPOSALS = "/api/v1/allocations/proposals"


def add_stock(api, available=100, kind="food", depot="North depot", **extra):
    return api.post(
        RESOURCES,
        json={"depot_name": depot, "resource_type": kind, "available": available, **extra},
    )


def add_need(api, incident_id, quantity=40, kind="food"):
    return api.post(
        f"{INCIDENTS}/{incident_id}/needs",
        json={"resource_type": kind, "quantity": quantity, "provenance": "estimated"},
    )


def decide(api, proposal_id, status="approved"):
    return api.post(
        f"/api/v1/allocations/{proposal_id}/decision",
        json={"status": status, "reason": "checked the depot"},
    )


def available(api):
    return [r["available"] for r in api.get(RESOURCES).json()]


def incident_for(team, verified=True, text="Flood water rising, 40 people trapped"):  # noqa: F811
    incident_id = review(team["cara"], reported(team["vera"], text)).json()["incident_id"]
    if verified:
        assert verify(team["cara"], incident_id).status_code == 200
    return incident_id


@pytest.fixture
def ready(team):  # noqa: F811
    """Stock of 100 food and one verified incident needing 40."""
    incident_id = incident_for(team)
    assert add_stock(team["rm"]).status_code == 201
    assert add_need(team["cara"], incident_id).status_code == 201
    return {**team, "incident": incident_id}


def propose(api, **body):
    return api.post(PROPOSALS, json=body)


def test_only_a_resource_manager_edits_inventory_and_approves(ready):
    assert add_stock(ready["cara"], depot="Other").status_code == 403
    proposal = propose(ready["cara"]).json()
    assert proposal["status"] == "proposed"
    for name in ("cara", "vera"):
        assert decide(ready[name], proposal["id"]).status_code == 403
    assert propose(ready["vera"]).status_code == 403
    assert ready["vera"].get(RESOURCES).status_code == 403
    assert decide(ready["outsider"], proposal["id"]).status_code == 403  # admin of another org


def test_proposing_changes_nothing_and_approval_takes_stock(ready, db):
    proposal = propose(ready["cara"]).json()
    assert [x["quantity"] for x in proposal["plan"]["lines"]] == [40]
    assert available(ready["rm"]) == [100]
    assert db.scalar(select(func.count()).select_from(Task)) == 0

    approved = decide(ready["rm"], proposal["id"])
    assert approved.json()["status"] == "approved"
    assert available(ready["rm"]) == [60]
    [task] = ready["cara"].get("/api/v1/tasks").json()
    assert (task["quantity"], task["status"]) == (40, "open")
    needs = ready["cara"].get(f"{INCIDENTS}/{ready['incident']}/needs").json()
    assert needs[0]["allocated"] == 40
    assert decide(ready["rm"], proposal["id"]).status_code == 409
    assert "allocation.approved" in set(db.scalars(select(AuditEvent.action)))
    assert propose(ready["cara"]).status_code == 409  # nothing outstanding


def test_changed_inventory_blocks_approval(ready, db):
    proposal = propose(ready["cara"]).json()
    [row] = ready["rm"].get(RESOURCES).json()
    update = {"version": row["version"], "available": 10, "reason": "recounted"}
    assert ready["rm"].patch(f"{RESOURCES}/{row['id']}", json=update).status_code == 200
    [listed] = ready["rm"].get("/api/v1/allocations").json()
    assert listed["changed_resource_ids"] == [row["id"]]
    assert decide(ready["rm"], proposal["id"]).status_code == 409
    assert db.scalar(select(func.count()).select_from(Task)) == 0
    assert available(ready["rm"]) == [10]


def test_two_proposals_cannot_both_take_the_same_stock(ready):
    first, second = propose(ready["cara"]).json(), propose(ready["cara"]).json()
    assert decide(ready["rm"], first["id"]).status_code == 200
    assert decide(ready["rm"], second["id"]).status_code == 409
    assert available(ready["rm"]) == [60]


def test_incident_status_change_blocks_approval(ready):
    proposal = propose(ready["cara"]).json()
    verify(ready["cara"], ready["incident"], "disputed")
    assert decide(ready["rm"], proposal["id"]).status_code == 409
    assert decide(ready["rm"], proposal["id"], "rejected").json()["status"] == "rejected"
    assert available(ready["rm"]) == [100]


def test_unverified_incidents_are_left_out_unless_asked_for(team):  # noqa: F811
    incident_id = incident_for(team, verified=False)
    add_stock(team["rm"])
    add_need(team["cara"], incident_id)
    assert propose(team["cara"]).status_code == 409
    proposal = propose(team["cara"], include_unverified=True).json()
    assert "NOT verified" in proposal["plan"]["warnings"][0]


def test_shortage_is_reported_as_unmet(ready):
    add_need(ready["cara"], ready["incident"], quantity=90)
    proposal = propose(ready["cara"]).json()
    assert sum(u["quantity"] for u in proposal["plan"]["unmet"]) == 30


def test_an_edit_makes_a_new_proposal_that_is_checked(ready):
    old = propose(ready["cara"]).json()
    line = old["plan"]["lines"][0]
    edit = lambda quantity: ready["cara"].post(  # noqa: E731
        f"/api/v1/allocations/{old['id']}/edit",
        json={
            "lines": [
                {"need_id": line["need_id"], "resource_id": line["stock_id"], "quantity": quantity}
            ],
            "reason": "keep some back",
        },
    )
    assert edit(500).status_code == 409
    new = edit(25)
    assert new.status_code == 201, new.text
    assert new.json()["plan"]["unmet"][0]["quantity"] == 15
    assert decide(ready["rm"], old["id"]).status_code == 409
    assert decide(ready["rm"], new.json()["id"]).status_code == 200
    assert available(ready["rm"]) == [75]


def test_cancelling_a_task_returns_the_stock(ready):
    decide(ready["rm"], propose(ready["cara"]).json()["id"])
    [task] = ready["rm"].get("/api/v1/tasks").json()
    url = f"/api/v1/tasks/{task['id']}/status"
    body = {"status": "cancelled", "reason": "road closed"}
    assert ready["cara"].post(url, json=body).status_code == 403
    assert ready["rm"].post(url, json=body).json()["status"] == "cancelled"
    assert available(ready["rm"]) == [100]
    assert ready["rm"].post(url, json=body).status_code == 409
    assert propose(ready["cara"]).status_code == 201  # the need is outstanding again


def test_inventory_rules_and_history(ready):
    rm = ready["rm"]
    assert add_stock(rm).status_code == 409  # same depot and resource
    water = add_stock(rm, kind="drinking_water", depot="north DEPOT").json()
    food = next(r for r in rm.get(RESOURCES).json() if r["resource_type"] == "food")
    assert water["depot_id"] == food["depot_id"]
    url = f"{RESOURCES}/{food['id']}"
    assert rm.patch(url, json={"version": 1, "available": -1, "reason": "bad"}).status_code == 422
    assert rm.patch(url, json={"version": 1, "available": 7, "reason": "count"}).status_code == 200
    assert rm.patch(url, json={"version": 1, "available": 9, "reason": "late"}).status_code == 409
    history = rm.get(f"{url}/history").json()
    assert [e["action"] for e in history] == ["resource.updated", "resource.created"]


def test_other_organizations_see_and_touch_nothing(ready):
    proposal = propose(ready["cara"]).json()
    decide(ready["rm"], proposal["id"])
    outsider = ready["outsider"]
    [row] = ready["rm"].get(RESOURCES).json()
    assert outsider.get(RESOURCES).json() == []
    assert outsider.get("/api/v1/allocations").json() == []
    assert outsider.get("/api/v1/tasks").json() == []
    assert outsider.get(f"{RESOURCES}/{row['id']}/history").status_code == 404
    assert outsider.get(f"{INCIDENTS}/{ready['incident']}/needs").status_code == 404
    assert signed_in("admin@beta.org").get(RESOURCES).json() == []
