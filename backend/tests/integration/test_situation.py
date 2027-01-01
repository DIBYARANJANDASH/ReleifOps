from .test_allocations import add_need, add_stock, incident_for
from .test_reports import people  # noqa: F401
from .test_review import reported, team, verify  # noqa: F401

REPORTS = "/api/v1/situation-reports"


def draft(api):
    return api.post(f"{REPORTS}/drafts")


def decide(api, report_id, status="approved"):
    return api.post(
        f"{REPORTS}/{report_id}/decision", json={"status": status, "reason": "reviewed"}
    )


def test_draft_approval_and_export(team):  # noqa: F811
    incident_id = incident_for(team)
    add_stock(team["rm"], available=10, depot="<script>[x](http://e)")
    add_need(team["cara"], incident_id, quantity=30)
    reported(team["vik"], "SECRET-PHONE 555 fire at the mill")

    created = draft(team["cara"])
    assert created.status_code == 201, created.text
    body = created.json()
    content = body["draft"]
    assert body["status"] == "draft" and body["outdated_incident_ids"] == []
    assert len(content["verified_incidents"]) == 1
    assert "not yet turned into incidents" in content["unverified_reports"][0]["text"]
    assert "short by 20" in content["resource_shortages"][0]["text"]
    assert content["recent_changes"] and "SECRET-PHONE" not in created.text
    assert content["overview"] == []  # the stand-in provider writes no prose

    url = f"{REPORTS}/{body['id']}/export"
    assert team["cara"].get(url).status_code == 409
    assert decide(team["cara"], body["id"]).json()["status"] == "approved"
    exported = team["rm"].get(url)
    assert exported.status_code == 200
    assert exported.headers["content-disposition"].startswith("attachment")
    assert "## NOT VERIFIED" in exported.text and "## Sources" in exported.text
    assert f"incident {incident_id}" in exported.text
    assert "<script>" not in exported.text
    assert decide(team["cara"], body["id"], "rejected").status_code == 409


def test_a_rejected_draft_cannot_be_exported(team):  # noqa: F811
    report_id = draft(team["cara"]).json()["id"]
    assert decide(team["cara"], report_id, "rejected").status_code == 200
    assert team["cara"].get(f"{REPORTS}/{report_id}/export").status_code == 409


def test_a_changed_incident_blocks_approval(team):  # noqa: F811
    incident_id = incident_for(team)
    report_id = draft(team["cara"]).json()["id"]
    verify(team["cara"], incident_id, "disputed")
    assert team["cara"].get(REPORTS).json()[0]["outdated_incident_ids"] == [incident_id]
    assert decide(team["cara"], report_id).status_code == 409


def test_only_coordinators_draft_and_approve_and_only_for_their_organization(team):  # noqa: F811
    report_id = draft(team["cara"]).json()["id"]
    for name in ("rm", "outsider", "vera"):
        assert draft(team[name]).status_code == 403
        assert decide(team[name], report_id).status_code == 403
    assert team["vera"].get(REPORTS).status_code == 403
    assert team["outsider"].get(REPORTS).json() == []
    assert team["outsider"].get(f"{REPORTS}/{report_id}/export").status_code == 404
