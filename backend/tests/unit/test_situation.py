import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.agents.situation import add_overview
from app.domain.enums import IncidentStatus, PriorityBand, ReportStatus, ResourceType
from app.domain.situation import build_draft
from app.providers.llm import LLMTimeout
from app.schemas.common import GeoPoint
from app.schemas.situation import (
    IncidentFact,
    NeedFact,
    PendingReport,
    SituationInput,
    StockFact,
)

NOW = datetime(2026, 12, 31, 12, tzinfo=UTC)


def incident(status=IncidentStatus.VERIFIED, people=40):
    return IncidentFact(
        id=uuid4(),
        status=status,
        incident_type="flood",
        place="Ward 7",
        location=GeoPoint(latitude=20.29612, longitude=85.82451),
        people_affected=people,
        priority=PriorityBand.HIGH,
        missing=["access_constraint"],
        recorded_at=NOW,
        report_ids=[uuid4()],
    )


def data():
    return SituationInput(
        as_of=NOW,
        incidents=[
            incident(),
            incident(IncidentStatus.DISPUTED, None),
            incident(IncidentStatus.REJECTED, 999),
        ],
        pending_reports=[
            PendingReport(id=uuid4(), status=ReportStatus.NEEDS_REVIEW, received_at=NOW)
        ],
        stock=[
            StockFact(
                id=uuid4(),
                depot_name="North",
                resource_type=ResourceType.FOOD,
                available=10,
                updated_at=NOW - timedelta(days=2),
            )
        ],
        needs=[
            NeedFact(
                id=uuid4(),
                incident_id=uuid4(),
                resource_type=ResourceType.FOOD,
                outstanding=25,
                recorded_at=NOW,
            )
        ],
    )


def every_claim(draft):
    for value in draft.model_dump().values():
        if isinstance(value, list):
            yield from (c for c in value if isinstance(c, dict))


def test_every_claim_has_a_source_and_statuses_are_kept_apart():
    draft = build_draft(data())
    assert all(c["sources"] for c in every_claim(draft))
    assert len(draft.verified_incidents) == 1
    assert "40 people" in draft.verified_incidents[0].text
    assert draft.unverified_reports[0].text.startswith("DISPUTED:")
    text = draft.model_dump_json()
    assert "999" not in text  # rejected incidents are left out
    assert "20.29612" not in text and "around 20.3, 85.8" in text
    assert "short by 15" in draft.resource_shortages[0].text
    assert any("24 hours" in c.text for c in draft.unresolved_issues)


class Writes:
    name = "scripted"

    def __init__(self, *sentences):
        self.reply = json.dumps(
            {"sentences": [{"text": t, "claim_ids": ids} for t, ids in sentences]}
        )

    def complete(self, system, user):
        assert json.loads(user)[0]["section"] == "verified_incidents"
        return self.reply


def test_overview_keeps_only_sentences_backed_by_claims():
    draft = add_overview(
        build_draft(data()),
        Writes(
            ("A flood affects 40 people in Ward 7.", [0]),
            ("About 500 people are missing.", [0]),
            ("Bridges are down.", [99]),
        ),
    )
    [sentence] = draft.overview
    assert sentence.sources == draft.verified_incidents[0].sources
    assert "2 overview sentence(s) were removed" in draft.notes[-1]


def test_model_failure_leaves_the_template_report():
    class Down:
        name = "down"

        def complete(self, system, user):
            raise LLMTimeout("slow")

    base = build_draft(data())
    draft = add_overview(base, Down())
    assert draft.overview == [] and draft.verified_incidents == base.verified_incidents
    assert "could not write" in draft.notes[0]
