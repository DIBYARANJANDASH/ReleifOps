from datetime import UTC, datetime, timedelta
from uuid import UUID

from pydantic import AwareDatetime, Field, field_validator

from app.domain.enums import ReportStatus
from app.schemas.common import Contract, GeoPoint

MAX_REPORT_CHARS = 10_000
CLOCK_SKEW = timedelta(minutes=5)


class ReportSubmission(Contract):
    """What a reporter sends. Organization and reporter come from the session, never the body."""

    text: str = Field(min_length=1, max_length=MAX_REPORT_CHARS)
    location: GeoPoint | None = None
    location_description: str | None = Field(default=None, max_length=500)
    observed_at: AwareDatetime | None = None

    @field_validator("observed_at")
    @classmethod
    def not_in_future(cls, value: datetime | None) -> datetime | None:
        if value is not None and value > datetime.now(UTC) + CLOCK_SKEW:
            raise ValueError("observed_at is in the future")
        return value


class EvidenceView(Contract):
    id: UUID
    content_type: str
    size_bytes: int
    sha256: str
    created_at: AwareDatetime


class ReportView(Contract):
    """Content as reported. Nothing here has been verified."""

    id: UUID
    reporter_id: UUID
    status: ReportStatus
    text: str
    location: GeoPoint | None
    location_description: str | None
    observed_at: AwareDatetime | None
    created_at: AwareDatetime
    evidence: list[EvidenceView] = []
