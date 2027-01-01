"""Human review of reports. Every outcome is chosen by a person and recorded."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.agents.verification import suggest_duplicates
from app.db.models import (
    EvidenceAsset,
    Incident,
    IncidentReportLink,
    Report,
    ReportAnalysis,
)
from app.db.scope import get_scoped, scoped
from app.domain import state_machines as sm
from app.domain.duplicates import MAX_DISTANCE_M
from app.domain.enums import IncidentStatus, ReportStatus
from app.domain.permissions import Permission
from app.schemas.common import GeoPoint
from app.schemas.decisions import ReportReview, ReviewAction
from app.schemas.incidents import IncidentFields
from app.schemas.intelligence import IncidentDraft
from app.schemas.verification import AnalysisView, ComparableRecord
from app.services import audit
from app.services.errors import Conflict
from app.services.incidents import record_assessment
from app.services.principal import Principal

CANDIDATE_POOL = 500


def _point(row: Report | Incident) -> GeoPoint | None:
    if row.latitude is None or row.longitude is None:
        return None
    return GeoPoint(latitude=row.latitude, longitude=row.longitude)


def _analysis(db: Session, report: Report) -> ReportAnalysis | None:
    return db.scalar(
        scoped(ReportAnalysis, report.organization_id)
        .where(ReportAnalysis.report_id == report.id)
        .order_by(ReportAnalysis.created_at.desc())
        .limit(1)
    )


def _draft(analysis: ReportAnalysis | None) -> IncidentDraft | None:
    if analysis is None or analysis.draft is None:
        return None
    return IncidentDraft.model_validate(analysis.draft)


def _report_record(report: Report, draft: IncidentDraft | None) -> ComparableRecord:
    return ComparableRecord(
        id=report.id,
        organization_id=report.organization_id,
        description=report.text,
        incident_type=draft.incident_type if draft else None,
        location=_point(report),
        observed_at=report.observed_at,
        people_affected=draft.people_affected if draft else None,
        damage=draft.damage if draft else None,
        access=draft.access if draft else None,
    )


def _incident_record(incident: Incident) -> ComparableRecord:
    return ComparableRecord(
        id=incident.id,
        organization_id=incident.organization_id,
        description=incident.description,
        incident_type=incident.incident_type,
        location=_point(incident),
        observed_at=incident.observed_at,
        people_affected=incident.people_affected,
        damage=incident.damage,
        access=incident.access,
    )


def _nearby(model: type[Report] | type[Incident], subject: Report):  # type: ignore[no-untyped-def]
    """Narrows the pool in the database; records without a location stay in."""
    if subject.location is None:
        return True
    return or_(
        model.location.is_(None),
        func.ST_DWithin(model.location, subject.location, MAX_DISTANCE_M),
    )


def analyse(db: Session, actor: Principal, report_id: uuid.UUID) -> AnalysisView:
    actor.require(Permission.REVIEW_REPORT)
    org = actor.organization_id
    report = get_scoped(db, Report, org, report_id)
    analysis = _analysis(db, report)
    draft = _draft(analysis)
    subject = _report_record(report, draft)

    incidents = db.scalars(
        scoped(Incident, org)
        .where(Incident.status != IncidentStatus.REJECTED, _nearby(Incident, report))
        .order_by(Incident.created_at.desc())
        .limit(CANDIDATE_POOL)
    )
    others = db.scalars(
        scoped(Report, org)
        .where(
            Report.id != report.id,
            Report.status != ReportStatus.REJECTED,
            _nearby(Report, report),
        )
        .order_by(Report.created_at.desc())
        .limit(CANDIDATE_POOL)
    ).all()
    drafts = {
        a.report_id: _draft(a)
        for a in db.scalars(
            scoped(ReportAnalysis, org).where(ReportAnalysis.report_id.in_([r.id for r in others]))
        )
    }
    evidence = db.scalars(
        select(EvidenceAsset.id)
        .where(EvidenceAsset.organization_id == org, EvidenceAsset.report_id == report.id)
        .order_by(EvidenceAsset.created_at, EvidenceAsset.id)
    )
    used = set(analysis.evidence_ids) if analysis and draft else set()
    return AnalysisView(
        report_id=report.id,
        outcome=analysis.outcome if analysis else None,
        provider=analysis.provider if analysis else None,
        analysed_at=analysis.created_at if analysis else None,
        draft=draft,
        missing_information=(draft or IncidentDraft()).missing_fields(),
        unanalysed_evidence_ids=[e for e in evidence if str(e) not in used],
        duplicate_incidents=suggest_duplicates(subject, map(_incident_record, incidents)),
        duplicate_reports=suggest_duplicates(
            subject, (_report_record(r, drafts.get(r.id)) for r in others)
        ),
    )


def _incident_from(report: Report, draft: IncidentDraft | None) -> IncidentFields:
    draft = draft or IncidentDraft()
    return IncidentFields(
        incident_type=draft.incident_type,
        description=(draft.description or report.text)[:10_000],
        location=_point(report),
        location_description=draft.location_description or report.location_description,
        observed_at=report.observed_at,
        people_affected=draft.people_affected,
        urgency=draft.urgency,
        damage=draft.damage,
        access=draft.access,
    )


def _create_incident(db: Session, org: uuid.UUID, fields: IncidentFields) -> Incident:
    point = fields.location
    incident = Incident(
        organization_id=org,
        **fields.model_dump(exclude={"location"}),
        location=f"SRID=4326;POINT({point.longitude!r} {point.latitude!r})" if point else None,
        status=IncidentStatus.UNVERIFIED,
    )
    db.add(incident)
    db.flush()
    return incident


def review_report(
    db: Session, actor: Principal, report_id: uuid.UUID, decision: ReportReview
) -> tuple[ReportStatus, uuid.UUID | None]:
    actor.require(Permission.REVIEW_REPORT)
    org = actor.organization_id
    get_scoped(db, Report, org, report_id)
    report = db.get_one(Report, report_id, with_for_update=True, populate_existing=True)
    before = ReportStatus(report.status)
    current = before
    # A failed report can be picked up by hand.
    if current is ReportStatus.FAILED and decision.action is not ReviewAction.REOPEN:
        current = ReportStatus.NEEDS_REVIEW
    target = {
        ReviewAction.CREATE_INCIDENT: ReportStatus.LINKED,
        ReviewAction.LINK_TO_INCIDENT: ReportStatus.LINKED,
        ReviewAction.REQUEST_CLARIFICATION: ReportStatus.CLARIFICATION_REQUESTED,
        ReviewAction.REJECT: ReportStatus.REJECTED,
        ReviewAction.REOPEN: ReportStatus.NEEDS_REVIEW,
    }[decision.action]
    reopening = decision.action is ReviewAction.REOPEN
    if reopening and current is not ReportStatus.REJECTED:
        raise Conflict(f"This action does not apply to a report that is '{before}'.")
    try:
        sm.ensure_transition(sm.REPORT, current, target)
    except sm.InvalidTransition as error:
        raise Conflict(f"This action does not apply to a report that is '{before}'.") from error

    incident_id = None
    if decision.action is ReviewAction.CREATE_INCIDENT:
        fields = decision.incident or _incident_from(report, _draft(_analysis(db, report)))
        incident = _create_incident(db, org, fields)
        # Deterministic, so the desk can rank it at once. It verifies nothing.
        record_assessment(db, incident)
        incident_id = incident.id
    elif decision.action is ReviewAction.LINK_TO_INCIDENT:
        assert decision.incident_id is not None  # guaranteed by the schema
        incident = get_scoped(db, Incident, org, decision.incident_id)
        if incident.status == IncidentStatus.REJECTED:
            raise Conflict("That incident was rejected. Reopen it before linking reports.")
        incident_id = incident.id
    if incident_id:
        db.add(
            IncidentReportLink(organization_id=org, incident_id=incident_id, report_id=report.id)
        )
    report.status = target
    audit.record(
        db,
        organization_id=org,
        actor_id=actor.user_id,
        action=f"report.{decision.action}",
        target_type="report",
        target_id=report.id,
        previous_state=before,
        new_state=f"{target} incident={incident_id}" if incident_id else target,
        reason=decision.reason,
    )
    db.commit()
    return target, incident_id
