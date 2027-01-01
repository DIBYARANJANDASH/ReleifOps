from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.domain.enums import AllocationStatus, SituationReportStatus
from app.schemas.decisions import (
    AllocationDecision,
    ReportReview,
    ReviewAction,
    SituationReportDecision,
)
from app.schemas.intelligence import IncidentDraft
from app.schemas.reports import ReportSubmission
from app.schemas.situation import Claim


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"text": "   "},
        {"text": "x" * 10_001},
        {"text": "flood", "organization_id": str(uuid4())},
        {"text": "flood", "location": {"latitude": 95, "longitude": 0}},
        {"text": "flood", "observed_at": "2027-01-01T10:00:00"},  # no time zone
        {"text": "flood", "observed_at": (datetime.now(UTC) + timedelta(days=1)).isoformat()},
    ],
)
def test_malformed_report_is_refused(payload):
    with pytest.raises(ValidationError):
        ReportSubmission.model_validate(payload)


def test_missing_location_is_accepted_and_stays_unknown():
    assert ReportSubmission(text="Water rising fast").location is None
    draft = IncidentDraft()
    assert draft.location is None
    assert "location" in draft.missing_fields()


@pytest.mark.parametrize(
    "response",
    [
        "not json",
        '{"incident_type": "alien_invasion"}',
        '{"people_affected": -4}',
        '{"verified": true}',
        '{"incident_type": "flood", "status": "verified"}',
    ],
)
def test_invalid_llm_response_is_refused(response):
    with pytest.raises(ValidationError):
        IncidentDraft.model_validate_json(response)


def test_decisions_need_a_reason_and_a_real_outcome():
    with pytest.raises(ValidationError):
        AllocationDecision(status=AllocationStatus.APPROVED, reason="")
    with pytest.raises(ValidationError):
        AllocationDecision(status=AllocationStatus.SUPERSEDED, reason="edited")
    with pytest.raises(ValidationError):
        SituationReportDecision(status=SituationReportStatus.DRAFT, reason="not yet")
    with pytest.raises(ValidationError):
        ReportReview(action=ReviewAction.LINK_TO_INCIDENT, reason="same event")


def test_situation_claim_needs_a_source():
    with pytest.raises(ValidationError):
        Claim(text="Bridge is down", sources=[])
