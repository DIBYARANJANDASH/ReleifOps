"""Intake without AI: the report goes straight to a coordinator.

Milestone 4 replaces this with the LangGraph workflow that drafts an incident first.
"""

from sqlalchemy.orm import Session

from app.db.models import Report
from app.domain import state_machines as sm
from app.domain.enums import ReportStatus
from app.worker.queue import Claim


def handle_intake(db: Session, claim: Claim) -> None:
    report = db.get_one(Report, claim.report_id, with_for_update=True)
    status = ReportStatus(report.status)
    if status not in (ReportStatus.RECEIVED, ReportStatus.PROCESSING, ReportStatus.FAILED):
        return  # already processed or handled by a person
    if status is not ReportStatus.PROCESSING:
        sm.ensure_transition(sm.REPORT, status, ReportStatus.PROCESSING)
    sm.ensure_transition(sm.REPORT, ReportStatus.PROCESSING, ReportStatus.NEEDS_REVIEW)
    report.status = ReportStatus.NEEDS_REVIEW
