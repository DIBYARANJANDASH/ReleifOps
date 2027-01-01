"""Report intake and evidence. Report content is stored exactly once and never edited."""

import hashlib
import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import EvidenceAsset, Job, Report
from app.db.scope import get_scoped, scoped
from app.domain.enums import ReportStatus
from app.domain.files import detect_file_type
from app.domain.permissions import Permission, can_view_report, has_permission
from app.providers.storage import Storage
from app.schemas.common import GeoPoint
from app.schemas.reports import EvidenceView, ReportSubmission, ReportView
from app.services import audit
from app.services.errors import Conflict, NotFound, TooLarge, UnsupportedFile
from app.services.principal import Principal

INTAKE_JOB = "intake"
WORKFLOW_VERSION = "v1"
_CLOSED = (ReportStatus.LINKED, ReportStatus.REJECTED)


def _content_hash(data: ReportSubmission) -> str:
    body = data.model_dump(mode="json")
    if data.observed_at:  # the same instant written in two time zones is the same report
        body["observed_at"] = data.observed_at.astimezone(UTC).isoformat()
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def _view(db: Session, report: Report) -> ReportView:
    evidence = db.scalars(
        scoped(EvidenceAsset, report.organization_id)
        .where(EvidenceAsset.report_id == report.id)
        .order_by(EvidenceAsset.created_at, EvidenceAsset.id)
    )
    location = None
    if report.latitude is not None and report.longitude is not None:
        location = GeoPoint(latitude=report.latitude, longitude=report.longitude)
    return ReportView(
        id=report.id,
        reporter_id=report.reporter_id,
        status=ReportStatus(report.status),
        text=report.text,
        location=location,
        location_description=report.location_description,
        observed_at=report.observed_at,
        created_at=report.created_at,
        evidence=[EvidenceView.model_validate(e, from_attributes=True) for e in evidence],
    )


def _replay(db: Session, actor: Principal, key: str, digest: str) -> ReportView | None:
    existing = db.scalar(
        scoped(Report, actor.organization_id).where(Report.idempotency_key == key)
    )
    if existing is None:
        return None
    if existing.reporter_id != actor.user_id or existing.content_hash != digest:
        raise Conflict("This Idempotency-Key was already used for a different report.")
    return _view(db, existing)


def submit_report(
    db: Session, actor: Principal, data: ReportSubmission, key: str
) -> tuple[ReportView, bool]:
    """Returns the report and whether this call created it."""
    actor.require(Permission.SUBMIT_REPORT)
    digest = _content_hash(data)
    if replay := _replay(db, actor, key, digest):
        return replay, False

    point = data.location
    report = Report(
        organization_id=actor.organization_id,
        reporter_id=actor.user_id,
        text=data.text,
        location=f"SRID=4326;POINT({point.longitude!r} {point.latitude!r})" if point else None,
        location_description=data.location_description,
        observed_at=data.observed_at,
        status=ReportStatus.RECEIVED,
        idempotency_key=key,
        content_hash=digest,
    )
    db.add(report)
    try:
        db.flush()
    except IntegrityError:
        # Another request with the same key won the race.
        db.rollback()
        if replay := _replay(db, actor, key, digest):
            return replay, False
        raise
    # The job commits with the report, so a stored report is never forgotten.
    db.add(
        Job(
            organization_id=actor.organization_id,
            report_id=report.id,
            kind=INTAKE_JOB,
            workflow_version=WORKFLOW_VERSION,
            run_after=datetime.now(UTC),
        )
    )
    audit.record(
        db,
        organization_id=actor.organization_id,
        actor_id=actor.user_id,
        action="report.submitted",
        target_type="report",
        target_id=report.id,
        previous_state=None,
        new_state=ReportStatus.RECEIVED,
        reason="Submitted by reporter",
    )
    db.commit()
    db.refresh(report)
    return _view(db, report), True


def _visible_report(db: Session, actor: Principal, report_id: uuid.UUID) -> Report:
    report = get_scoped(db, Report, actor.organization_id, report_id)
    if not can_view_report(actor.roles, actor.user_id, report.reporter_id):
        raise NotFound("Not found.")
    return report


def get_report(db: Session, actor: Principal, report_id: uuid.UUID) -> ReportView:
    return _view(db, _visible_report(db, actor, report_id))


def list_reports(
    db: Session, actor: Principal, status: ReportStatus | None, limit: int, offset: int
) -> list[ReportView]:
    query = scoped(Report, actor.organization_id)
    if not has_permission(actor.roles, Permission.VIEW_ALL_REPORTS):
        actor.require(Permission.VIEW_OWN_REPORTS)
        query = query.where(Report.reporter_id == actor.user_id)
    if status:
        query = query.where(Report.status == status)
    query = query.order_by(Report.created_at.desc(), Report.id).limit(limit).offset(offset)
    return [_view(db, r) for r in db.scalars(query)]


def add_evidence(
    db: Session,
    actor: Principal,
    report_id: uuid.UUID,
    data: bytes,
    storage: Storage,
    settings: Settings,
) -> tuple[EvidenceView, bool]:
    report = _visible_report(db, actor, report_id)
    # Reading a report is not enough: only its reporter or a reviewer may add to it.
    if report.reporter_id != actor.user_id:
        actor.require(Permission.REVIEW_REPORT)
    if len(data) > settings.max_evidence_bytes:
        raise TooLarge("The file is too large.")
    file_type = detect_file_type(data)
    if file_type is None:
        raise UnsupportedFile("Only JPEG, PNG, WebP, PDF and plain text files are accepted.")

    # Serializes uploads to one report, so the count limit and duplicate check hold.
    db.execute(select(Report.id).where(Report.id == report.id).with_for_update())
    db.refresh(report)
    if report.status in _CLOSED:
        raise Conflict("This report is closed to new evidence.")
    digest = hashlib.sha256(data).hexdigest()
    mine = scoped(EvidenceAsset, actor.organization_id).where(EvidenceAsset.report_id == report.id)
    if existing := db.scalar(mine.where(EvidenceAsset.sha256 == digest)):
        return EvidenceView.model_validate(existing, from_attributes=True), False
    count = db.scalar(select(func.count()).select_from(mine.subquery()))
    if (count or 0) >= settings.max_evidence_per_report:
        raise Conflict("This report already has the maximum number of files.")

    asset_id = uuid.uuid4()
    asset = EvidenceAsset(
        id=asset_id,
        organization_id=actor.organization_id,
        report_id=report.id,
        # Built only from our own identifiers; the client's file name is never used.
        storage_key=f"{actor.organization_id}/{report.id}/{asset_id}.{file_type.extension}",
        content_type=file_type.content_type,
        size_bytes=len(data),
        sha256=digest,
    )
    storage.put(asset.storage_key, data)
    try:
        db.add(asset)
        audit.record(
            db,
            organization_id=actor.organization_id,
            actor_id=actor.user_id,
            action="evidence.added",
            target_type="evidence",
            target_id=asset_id,
            previous_state=None,
            new_state=f"sha256:{digest}",
            reason="Uploaded to report",
        )
        db.commit()
    except Exception:
        storage.delete(asset.storage_key)
        raise
    db.refresh(asset)
    return EvidenceView.model_validate(asset, from_attributes=True), True


def read_evidence(
    db: Session, actor: Principal, evidence_id: uuid.UUID, storage: Storage
) -> tuple[EvidenceAsset, bytes]:
    asset = get_scoped(db, EvidenceAsset, actor.organization_id, evidence_id)
    _visible_report(db, actor, asset.report_id)
    data = storage.get(asset.storage_key)
    if hashlib.sha256(data).hexdigest() != asset.sha256:
        raise RuntimeError(f"evidence {asset.id} does not match its recorded hash")
    return asset, data
