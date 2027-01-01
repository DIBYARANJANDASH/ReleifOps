"""Runs the intake graph for one report and hands the result to a coordinator."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import EvidenceAsset, Report, ReportAnalysis
from app.db.scope import scoped
from app.domain import state_machines as sm
from app.domain.enums import ReportStatus
from app.providers.llm import LLM
from app.providers.storage import Storage
from app.schemas.common import GeoPoint
from app.schemas.intelligence import AnalysisOutcome, EvidenceText, ReportIntelligenceInput
from app.services.reports import WORKFLOW_VERSION
from app.worker.queue import Claim, Handler
from app.workflows.intake import run_intake

MAX_EVIDENCE_CHARS = 20_000
_PENDING = (ReportStatus.RECEIVED, ReportStatus.PROCESSING, ReportStatus.FAILED)


def _input(db: Session, report: Report, storage: Storage) -> ReportIntelligenceInput:
    evidence, room = [], MAX_EVIDENCE_CHARS
    # Only plain text is read. Images and PDFs are left for the reviewer (no OCR yet).
    for asset in db.scalars(
        scoped(EvidenceAsset, report.organization_id)
        .where(EvidenceAsset.report_id == report.id, EvidenceAsset.content_type == "text/plain")
        .order_by(EvidenceAsset.created_at, EvidenceAsset.id)
    ):
        text = storage.get(asset.storage_key).decode("utf-8")[:room]
        if not text:
            break
        room -= len(text)
        evidence.append(EvidenceText(evidence_id=asset.id, text=text))
    location = None
    if report.latitude is not None and report.longitude is not None:
        location = GeoPoint(latitude=report.latitude, longitude=report.longitude)
    return ReportIntelligenceInput(
        report_id=report.id,
        text=report.text,
        evidence=evidence,
        reported_location=location,
        location_description=report.location_description,
        observed_at=report.observed_at,
    )


def make_intake_handler(llm: LLM, storage: Storage, settings: Settings) -> Handler:
    def handle(db: Session, claim: Claim) -> None:
        report = db.get_one(Report, claim.report_id, with_for_update=True)
        status = ReportStatus(report.status)
        if status not in _PENDING:
            return  # already processed or handled by a person
        if status is not ReportStatus.PROCESSING:
            sm.ensure_transition(sm.REPORT, status, ReportStatus.PROCESSING)
            report.status = ReportStatus.PROCESSING
        data = _input(db, report, storage)
        db.commit()  # no row lock is held while waiting for the model

        result = run_intake(data, llm, settings.llm_max_attempts)

        report = db.get_one(Report, claim.report_id, with_for_update=True, populate_existing=True)
        if report.status != ReportStatus.PROCESSING:
            return  # someone else moved it while we were working
        done = db.scalar(
            select(ReportAnalysis.id).where(
                ReportAnalysis.report_id == report.id,
                ReportAnalysis.workflow_version == WORKFLOW_VERSION,
            )
        )
        if done is None:
            draft = result.get("draft")
            db.add(
                ReportAnalysis(
                    organization_id=report.organization_id,
                    report_id=report.id,
                    workflow_version=WORKFLOW_VERSION,
                    outcome=AnalysisOutcome.DRAFTED if draft else AnalysisOutcome.FAILED,
                    provider=llm.name,
                    draft=draft.model_dump(mode="json") if draft else None,
                    evidence_ids=[str(e.evidence_id) for e in data.evidence],
                    error=result.get("error"),
                )
            )
        # A failed extraction still reaches a person: an emergency must not wait on a model.
        sm.ensure_transition(sm.REPORT, ReportStatus.PROCESSING, ReportStatus.NEEDS_REVIEW)
        report.status = ReportStatus.NEEDS_REVIEW

    return handle
