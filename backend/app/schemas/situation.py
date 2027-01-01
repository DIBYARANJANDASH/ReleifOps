from pydantic import AwareDatetime, Field

from app.schemas.common import Contract, SourceRef


class Claim(Contract):
    text: str = Field(min_length=1)
    sources: list[SourceRef] = Field(min_length=1)


class SituationReportDraft(Contract):
    generated_at: AwareDatetime
    verified_incidents: list[Claim] = []
    unverified_reports: list[Claim] = []
    geographic_distribution: list[Claim] = []
    resource_availability: list[Claim] = []
    resource_shortages: list[Claim] = []
    recent_changes: list[Claim] = []
    unresolved_issues: list[Claim] = []
