from datetime import UTC, datetime, timedelta

from pydantic import AwareDatetime, Field, field_validator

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
