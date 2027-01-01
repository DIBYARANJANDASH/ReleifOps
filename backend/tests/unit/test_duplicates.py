from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.domain.duplicates import find_duplicate_candidates, text_similarity
from app.domain.enums import IncidentType
from app.schemas.common import GeoPoint
from app.schemas.verification import ComparableRecord

ORG = uuid4()
NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)
HERE = GeoPoint(latitude=20.296, longitude=85.824)


def record(**kwargs):
    defaults = {
        "id": uuid4(),
        "organization_id": ORG,
        "description": "Flood water entered houses near the river bridge",
        "incident_type": IncidentType.FLOOD,
        "location": HERE,
        "observed_at": NOW,
    }
    return ComparableRecord(**{**defaults, **kwargs})


def test_near_identical_report_is_suggested():
    subject, other = record(), record(observed_at=NOW + timedelta(hours=1))
    [found] = find_duplicate_candidates(subject, [subject, other])
    assert found.candidate_id == other.id
    assert found.similarity > 0.9


@pytest.mark.parametrize(
    "change",
    [
        {"location": GeoPoint(latitude=21.5, longitude=85.824)},
        {"observed_at": NOW - timedelta(days=5)},
    ],
)
def test_far_or_old_records_are_not_suggested(change):
    assert find_duplicate_candidates(record(), [record(**change)]) == []


def test_missing_location_needs_similar_wording():
    subject = record(location=None)
    unrelated = record(description="Need blankets at the school shelter")
    assert find_duplicate_candidates(subject, [unrelated]) == []
    assert len(find_duplicate_candidates(subject, [record()])) == 1


def test_conflicting_evidence_is_listed():
    [found] = find_duplicate_candidates(
        record(people_affected=10),
        [record(people_affected=200, incident_type=IncidentType.STORM)],
    )
    assert {c.field for c in found.conflicts} == {"incident_type", "people_affected"}


def test_other_organization_is_refused():
    with pytest.raises(ValueError):
        find_duplicate_candidates(record(), [record(organization_id=uuid4())])


def test_non_latin_text():
    text = "ନଦୀ ପୋଲ ପାଖରେ ବନ୍ୟା ପାଣି"
    assert text_similarity(text, text) == 1.0
    assert text_similarity(text, "") == 0.0
