from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AuditEvent, Incident, Report, Resource, ResourceNeed
from app.db.scope import scoped
from app.domain.enums import IncidentStatus, PriorityBand, ReportStatus
from app.domain.permissions import Permission
from app.domain.risk import assess_risk
from app.schemas.overview import Activity, Overview, PriorityIncident, Shortage
from app.schemas.risk import RiskFactors
from app.services.principal import Principal
from app.services.resources import allocated

# Identity changes stay in the admin audit log.
_ACTIVITY = ("report.", "incident.", "allocation.", "task.", "resource.", "situation_report.")


def overview(db: Session, actor: Principal) -> Overview:
    actor.require(Permission.VIEW_INCIDENTS)
    org = actor.organization_id
    incidents = db.scalars(scoped(Incident, org)).all()
    reports: dict[str, int] = dict(
        db.execute(
            select(Report.status, func.count())
            .where(Report.organization_id == org)
            .group_by(Report.status)
        ).all()
    )

    ranked = []
    for incident in incidents:
        if incident.status == IncidentStatus.REJECTED:
            continue
        band = assess_risk(
            RiskFactors(
                incident_status=incident.status,
                people_affected=incident.people_affected,
                urgency=incident.urgency,
                damage=incident.damage,
                access=incident.access,
            )
        ).band
        # Unassessed incidents are listed too: unknown is not the same as minor.
        if band in (PriorityBand.CRITICAL, PriorityBand.HIGH, PriorityBand.UNASSESSED):
            ranked.append((list(PriorityBand).index(band), incident, band))
    ranked.sort(key=lambda item: (item[0], -item[1].created_at.timestamp()))

    done = allocated(db, org)
    live = {i.id for i in incidents if i.status == IncidentStatus.VERIFIED}
    needed: Counter[str] = Counter()
    for need in db.scalars(scoped(ResourceNeed, org)):
        if need.incident_id in live:
            needed[need.resource_type] += max(0, need.quantity - done.get(need.id, 0))
    stock: Counter[str] = Counter()
    for row in db.scalars(scoped(Resource, org)):
        stock[row.resource_type] += row.available

    events = db.scalars(
        scoped(AuditEvent, org)
        .where(func.split_part(AuditEvent.action, ".", 1).in_([a[:-1] for a in _ACTIVITY]))
        .order_by(AuditEvent.occurred_at.desc())
        .limit(15)
    )
    return Overview(
        incidents_by_status=dict(Counter(i.status for i in incidents)),
        reports_awaiting_review=reports.get(ReportStatus.NEEDS_REVIEW, 0)
        + reports.get(ReportStatus.FAILED, 0),
        reports_processing=reports.get(ReportStatus.RECEIVED, 0)
        + reports.get(ReportStatus.PROCESSING, 0),
        priority_incidents=[
            PriorityIncident(
                id=i.id,
                incident_type=i.incident_type,
                description=i.description[:200],
                status=i.status,
                band=band,
            )
            for _, i, band in ranked[:10]
        ],
        shortages=[
            Shortage(resource_type=kind, needed=quantity, available=stock[kind])
            for kind, quantity in sorted(needed.items())
            if quantity > stock[kind]
        ],
        recent_activity=[Activity.model_validate(e, from_attributes=True) for e in events],
    )
