"""Incident reads, human verification and risk assessment."""

import uuid

from sqlalchemy.orm import Session

from app.db.models import (
    Incident,
    IncidentReportLink,
    RiskAssessment,
    VerificationEvent,
)
from app.db.scope import get_scoped, scoped
from app.domain import state_machines as sm
from app.domain.enums import IncidentStatus
from app.domain.permissions import Permission
from app.domain.risk import assess_risk
from app.schemas.common import GeoPoint
from app.schemas.decisions import IncidentVerification
from app.schemas.incidents import IncidentDetail, IncidentSummary, VerificationEventView
from app.schemas.risk import RiskAssessmentResult, RiskFactors
from app.services import audit
from app.services.errors import Conflict
from app.services.principal import Principal

_FIELDS = (
    "id",
    "status",
    "created_at",
    "incident_type",
    "description",
    "location_description",
    "observed_at",
    "people_affected",
    "urgency",
    "damage",
    "access",
)


def _summary(db: Session, incident: Incident) -> IncidentSummary:
    latest = db.scalar(
        scoped(RiskAssessment, incident.organization_id)
        .where(RiskAssessment.incident_id == incident.id)
        .order_by(RiskAssessment.created_at.desc())
        .limit(1)
    )
    location = None
    if incident.latitude is not None and incident.longitude is not None:
        location = GeoPoint(latitude=incident.latitude, longitude=incident.longitude)
    return IncidentSummary(
        **{name: getattr(incident, name) for name in _FIELDS},
        location=location,
        latest_risk=RiskAssessmentResult.model_validate(latest.result) if latest else None,
    )


def list_incidents(
    db: Session, actor: Principal, status: IncidentStatus | None, limit: int, offset: int
) -> list[IncidentSummary]:
    actor.require(Permission.VIEW_INCIDENTS)
    query = scoped(Incident, actor.organization_id)
    if status:
        query = query.where(Incident.status == status)
    query = query.order_by(Incident.created_at.desc(), Incident.id).limit(limit).offset(offset)
    return [_summary(db, row) for row in db.scalars(query)]


def get_incident(db: Session, actor: Principal, incident_id: uuid.UUID) -> IncidentDetail:
    actor.require(Permission.VIEW_INCIDENTS)
    org = actor.organization_id
    incident = get_scoped(db, Incident, org, incident_id)
    links = db.scalars(
        scoped(IncidentReportLink, org)
        .where(IncidentReportLink.incident_id == incident.id)
        .order_by(IncidentReportLink.created_at)
    )
    events = db.scalars(
        scoped(VerificationEvent, org)
        .where(VerificationEvent.incident_id == incident.id)
        .order_by(VerificationEvent.created_at)
    )
    return IncidentDetail(
        **_summary(db, incident).model_dump(),
        report_ids=[link.report_id for link in links],
        verification_history=[
            VerificationEventView.model_validate(e, from_attributes=True) for e in events
        ],
    )


def _locked(db: Session, actor: Principal, incident_id: uuid.UUID) -> Incident:
    get_scoped(db, Incident, actor.organization_id, incident_id)
    return db.get_one(Incident, incident_id, with_for_update=True, populate_existing=True)


def verify_incident(
    db: Session, actor: Principal, incident_id: uuid.UUID, decision: IncidentVerification
) -> IncidentDetail:
    actor.require(Permission.VERIFY_INCIDENT)
    incident = _locked(db, actor, incident_id)
    before = IncidentStatus(incident.status)
    try:
        sm.ensure_transition(sm.INCIDENT, before, decision.status)
    except sm.InvalidTransition as error:
        raise Conflict(str(error)) from error
    incident.status = decision.status
    db.add(
        VerificationEvent(
            organization_id=actor.organization_id,
            incident_id=incident.id,
            actor_id=actor.user_id,
            previous_status=before,
            new_status=decision.status,
            reason=decision.reason,
        )
    )
    audit.record(
        db,
        organization_id=actor.organization_id,
        actor_id=actor.user_id,
        action="incident.verification",
        target_type="incident",
        target_id=incident.id,
        previous_state=before,
        new_state=decision.status,
        reason=decision.reason,
    )
    db.commit()
    return get_incident(db, actor, incident_id)


def assess(db: Session, actor: Principal, incident_id: uuid.UUID) -> RiskAssessmentResult:
    actor.require(Permission.VERIFY_INCIDENT)
    incident = _locked(db, actor, incident_id)
    result = record_assessment(db, incident)
    db.commit()
    return result


def record_assessment(db: Session, incident: Incident) -> RiskAssessmentResult:
    """Adds the current priority to the caller's transaction."""
    result = assess_risk(
        RiskFactors(
            incident_status=incident.status,
            people_affected=incident.people_affected,
            urgency=incident.urgency,
            damage=incident.damage,
            access=incident.access,
        )
    )
    db.add(
        RiskAssessment(
            organization_id=incident.organization_id,
            incident_id=incident.id,
            ruleset_version=result.ruleset_version,
            score=result.score,
            band=result.band,
            result=result.model_dump(mode="json"),
        )
    )
    return result
