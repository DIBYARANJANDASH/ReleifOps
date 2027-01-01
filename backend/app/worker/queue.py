"""PostgreSQL job queue. A claimed job is leased; if the worker dies, the lease runs out."""

import logging
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app import telemetry
from app.config import Settings
from app.db.models import Job, JobStatus, Report
from app.domain import state_machines as sm
from app.domain.enums import ReportStatus

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Claim:
    job_id: uuid.UUID
    organization_id: uuid.UUID
    report_id: uuid.UUID
    kind: str
    attempt: int


# A handler does the work and moves the report on, inside the transaction it is given.
# It must be safe to run twice.
Handler = Callable[[Session, Claim], None]


def _set_report_status(db: Session, claim: Claim, target: ReportStatus) -> None:
    report = db.get_one(Report, claim.report_id, with_for_update=True)
    if report.status == target:
        return
    sm.ensure_transition(sm.REPORT, ReportStatus(report.status), target)
    report.status = target


def claim_next(db: Session, settings: Settings) -> Claim | None:
    now = datetime.now(UTC)
    while True:
        job = db.scalar(
            select(Job)
            .where(Job.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]), Job.run_after <= now)
            .order_by(Job.run_after, Job.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if job is None:
            db.commit()
            return None
        claim = Claim(job.id, job.organization_id, job.report_id, job.kind, job.attempts + 1)
        if job.attempts >= settings.job_max_attempts:
            # Its last attempt never reported back.
            _give_up(db, job, claim, "lease expired")
            db.commit()
            continue
        job.status, job.attempts = JobStatus.RUNNING, claim.attempt
        job.run_after = now + timedelta(seconds=settings.job_lease_seconds)
        db.commit()
        return claim


def _give_up(db: Session, job: Job, claim: Claim, error: str) -> None:
    job.status, job.last_error = JobStatus.FAILED, error
    report = db.get_one(Report, claim.report_id, with_for_update=True)
    # A report a person has already moved on is left alone.
    if report.status in (ReportStatus.RECEIVED, ReportStatus.PROCESSING):
        _set_report_status(db, claim, ReportStatus.PROCESSING)
        _set_report_status(db, claim, ReportStatus.FAILED)
    log.error("job failed job_id=%s report_id=%s error=%s", claim.job_id, claim.report_id, error)


def _still_ours(db: Session, claim: Claim) -> Job | None:
    """None if the lease ran out and someone else has since claimed the job."""
    job = db.get(Job, claim.job_id, with_for_update=True)
    if job is None or job.status != JobStatus.RUNNING or job.attempts != claim.attempt:
        return None
    return job


def run_one(
    sessions: sessionmaker[Session], handlers: Mapping[str, Handler], settings: Settings
) -> bool:
    """Runs at most one due job. Returns False when there was nothing to do."""
    with sessions() as db:
        claim = claim_next(db, settings)
    if claim is None:
        return False
    try:
        with telemetry.tracer.start_as_current_span("job") as span, sessions() as db:
            span.set_attribute("job.id", str(claim.job_id))
            span.set_attribute("job.attempt", claim.attempt)
            handlers[claim.kind](db, claim)
            job = _still_ours(db, claim)
            if job is None:
                db.rollback()
                return True
            job.status, job.last_error = JobStatus.SUCCEEDED, None
            db.commit()
        telemetry.JOBS.labels("succeeded").inc()
        log.info("job succeeded job_id=%s report_id=%s", claim.job_id, claim.report_id)
    except Exception as error:
        # Only the error's type is kept: messages can quote report text.
        name = type(error).__name__
        telemetry.JOBS.labels("error").inc()
        with sessions() as db:
            job = _still_ours(db, claim)
            if job is None:
                return True
            if claim.attempt >= settings.job_max_attempts:
                _give_up(db, job, claim, name)
            else:
                job.status, job.last_error = JobStatus.QUEUED, name
                job.run_after = datetime.now(UTC) + timedelta(seconds=30 * 4 ** (claim.attempt - 1))
                log.warning(
                    "job will retry job_id=%s attempt=%s error=%s",
                    claim.job_id,
                    claim.attempt,
                    name,
                )
            db.commit()
    return True
