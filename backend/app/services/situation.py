"""Situation reports: drafted from records, official only after a person approves."""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.situation import add_overview
from app.db.models import (
    AuditEvent,
    Incident,
    IncidentReportLink,
    Report,
    Resource,
    ResourceNeed,
    SituationReport,
)
from app.db.scope import get_scoped, scoped
from app.domain import state_machines as sm
from app.domain.enums import IncidentStatus, ReportStatus, SituationReportStatus
from app.domain.permissions import Permission
from app.domain.risk import assess_risk
from app.domain.situation import RECENT, build_draft
from app.providers.llm import LLM
from app.schemas.decisions import SituationReportDecision
from app.schemas.risk import RiskFactors
from app.schemas.situation import (
    ChangeFact,
    IncidentFact,
    NeedFact,
    PendingReport,
    SituationInput,
    SituationReportDraft,
    SituationView,
    StockFact,
)
from app.services import audit
from app.services.errors import Conflict
from app.services.principal import Principal
from app.services.resources import allocated, location_of

log = logging.getLogger(__name__)
MAX_RECORDS = 2000
_PENDING = (
    ReportStatus.RECEIVED,
    ReportStatus.PROCESSING,
    ReportStatus.NEEDS_REVIEW,
    ReportStatus.CLARIFICATION_REQUESTED,
    ReportStatus.FAILED,
)
_CHANGES = (
    "incident.verification",
    "allocation.approved",
    "allocation.rejected",
    "task.done",
    "task.cancelled",
)


def _gather(db: Session, org: uuid.UUID) -> SituationInput:
    now = datetime.now(UTC)
    incidents = db.scalars(scoped(Incident, org).limit(MAX_RECORDS + 1)).all()
    reports = db.scalars(
        scoped(Report, org).where(Report.status.in_(_PENDING)).limit(MAX_RECORDS + 1)
    ).all()
    if len(incidents) > MAX_RECORDS or len(reports) > MAX_RECORDS:
        # Better to refuse than to publish totals that silently leave records out.
        raise Conflict(f"Too many records for one report (limit {MAX_RECORDS}).")
    links: dict[uuid.UUID, list[uuid.UUID]] = {}
    for link in db.scalars(scoped(IncidentReportLink, org).order_by(IncidentReportLink.report_id)):
        links.setdefault(link.incident_id, []).append(link.report_id)

    facts = []
    for incident in incidents:
        risk = assess_risk(
            RiskFactors(
                incident_status=incident.status,
                people_affected=incident.people_affected,
                urgency=incident.urgency,
                damage=incident.damage,
                access=incident.access,
            )
        )
        facts.append(
            IncidentFact(
                id=incident.id,
                status=incident.status,
                incident_type=incident.incident_type,
                place=incident.location_description,
                location=location_of(incident),
                people_affected=incident.people_affected,
                priority=risk.band,
                missing=risk.missing_information,
                recorded_at=incident.created_at,
                report_ids=links.get(incident.id, []),
            )
        )

    done = allocated(db, org)
    live = {i.id for i in incidents if i.status == IncidentStatus.VERIFIED}
    needs = [
        NeedFact(
            id=n.id,
            incident_id=n.incident_id,
            resource_type=n.resource_type,
            outstanding=n.quantity - done.get(n.id, 0),
            recorded_at=n.created_at,
        )
        for n in db.scalars(scoped(ResourceNeed, org).order_by(ResourceNeed.id))
        if n.incident_id in live and n.quantity > done.get(n.id, 0)
    ]
    changes = db.scalars(
        scoped(AuditEvent, org).where(
            AuditEvent.action.in_(_CHANGES), AuditEvent.occurred_at > now - RECENT - timedelta(1)
        )
    )
    return SituationInput(
        as_of=now,
        incidents=facts,
        pending_reports=[
            PendingReport(id=r.id, status=r.status, received_at=r.created_at) for r in reports
        ],
        stock=[
            StockFact.model_validate(
                {
                    "id": r.id,
                    "depot_name": r.depot_name,
                    "resource_type": r.resource_type,
                    "available": r.available,
                    "updated_at": r.updated_at,
                }
            )
            for r in db.scalars(scoped(Resource, org).order_by(Resource.id))
        ],
        needs=needs,
        changes=[
            ChangeFact(
                audit_id=e.id,
                action=e.action,
                target_type=e.target_type,
                target_id=e.target_id,
                previous_state=e.previous_state,
                new_state=e.new_state,
                occurred_at=e.occurred_at,
            )
            for e in changes
        ],
    )


def _statuses(db: Session, org: uuid.UUID) -> dict[str, str]:
    rows = db.execute(
        select(Incident.id, Incident.status).where(Incident.organization_id == org)
    )
    return {str(i): s for i, s in rows}


def _view(db: Session, row: SituationReport) -> SituationView:
    outdated: list[uuid.UUID] = []
    if row.status == SituationReportStatus.DRAFT:
        now = _statuses(db, row.organization_id)
        outdated = [
            uuid.UUID(i) for i, s in row.content["incident_statuses"].items() if now.get(i) != s
        ]
    return SituationView(
        id=row.id,
        status=row.status,
        created_by=row.created_by,
        draft=SituationReportDraft.model_validate(row.content["draft"]),
        outdated_incident_ids=outdated,
    )


def create_draft(db: Session, actor: Principal, llm: LLM | None) -> SituationView:
    actor.require(Permission.DECIDE_SITUATION_REPORT)
    org = actor.organization_id
    statuses = _statuses(db, org)
    draft = build_draft(_gather(db, org))
    db.commit()  # no transaction is held open while a model writes
    if llm is not None:
        draft = add_overview(draft, llm)
    row = SituationReport(
        organization_id=org,
        status=SituationReportStatus.DRAFT,
        created_by=actor.user_id,
        content={"draft": draft.model_dump(mode="json"), "incident_statuses": statuses},
    )
    db.add(row)
    db.flush()
    audit.record(
        db,
        organization_id=org,
        actor_id=actor.user_id,
        action="situation_report.drafted",
        target_type="situation_report",
        target_id=row.id,
        previous_state=None,
        new_state=SituationReportStatus.DRAFT,
        reason="Generated draft",
    )
    db.commit()
    return _view(db, row)


def list_reports(db: Session, actor: Principal, limit: int, offset: int) -> list[SituationView]:
    actor.require(Permission.VIEW_INCIDENTS)
    rows = db.scalars(
        scoped(SituationReport, actor.organization_id)
        .order_by(SituationReport.created_at.desc(), SituationReport.id)
        .limit(limit)
        .offset(offset)
    )
    return [_view(db, r) for r in rows]


def decide(
    db: Session, actor: Principal, report_id: uuid.UUID, decision: SituationReportDecision
) -> SituationView:
    actor.require(Permission.DECIDE_SITUATION_REPORT)
    get_scoped(db, SituationReport, actor.organization_id, report_id)
    row = db.get_one(SituationReport, report_id, with_for_update=True, populate_existing=True)
    before = SituationReportStatus(row.status)
    try:
        sm.ensure_transition(sm.SITUATION_REPORT, before, decision.status)
    except sm.InvalidTransition as error:
        raise Conflict(f"This report is already '{before}'.") from error
    if decision.status is SituationReportStatus.APPROVED and _view(db, row).outdated_incident_ids:
        raise Conflict("Incidents changed since this draft. Generate a new one.")
    row.status = decision.status
    audit.record(
        db,
        organization_id=actor.organization_id,
        actor_id=actor.user_id,
        action=f"situation_report.{decision.status}",
        target_type="situation_report",
        target_id=row.id,
        previous_state=before,
        new_state=decision.status,
        reason=decision.reason,
    )
    db.commit()
    return _view(db, row)


def export(db: Session, actor: Principal, report_id: uuid.UUID) -> str:
    actor.require(Permission.VIEW_INCIDENTS)
    row = get_scoped(db, SituationReport, actor.organization_id, report_id)
    if row.status != SituationReportStatus.APPROVED:
        raise Conflict("Only an approved report can be exported.")
    approved = db.execute(
        select(func.max(AuditEvent.occurred_at)).where(
            AuditEvent.organization_id == actor.organization_id,
            AuditEvent.target_id == row.id,
            AuditEvent.action == "situation_report.approved",
        )
    ).scalar_one()
    text = to_markdown(SituationReportDraft.model_validate(row.content["draft"]), approved)
    audit.record(
        db,
        organization_id=actor.organization_id,
        actor_id=actor.user_id,
        action="situation_report.exported",
        target_type="situation_report",
        target_id=row.id,
        previous_state=row.status,
        new_state=row.status,
        reason="Exported",
    )
    db.commit()
    return text


TITLES = (
    ("overview", "Overview (machine-written)"),
    ("verified_incidents", "Verified incidents"),
    ("unverified_reports", "NOT VERIFIED: incidents and reports"),
    ("geographic_distribution", "Geographic distribution"),
    ("resource_availability", "Resource availability"),
    ("resource_shortages", "Resource shortages"),
    ("recent_changes", "Changes in the last 24 hours"),
    ("unresolved_issues", "Unresolved issues"),
)
_SPECIAL = str.maketrans({c: f"\\{c}" for c in "\\`*_[]<>#|!"})


def _plain(text: str) -> str:
    """Typed-in names must not become headings, links or HTML in the exported file."""
    return " ".join(text.split()).translate(_SPECIAL)


def to_markdown(draft: SituationReportDraft, approved_at: datetime) -> str:
    sources: dict[tuple[str, str], int] = {}
    lines = [
        "# Situation report",
        "",
        f"Data as of {draft.generated_at:%Y-%m-%d %H:%M} UTC. "
        f"Approved {approved_at.astimezone(UTC):%Y-%m-%d %H:%M} UTC.",
        "",
    ]
    for name, title in TITLES:
        claims = getattr(draft, name)
        if name == "overview" and not claims:
            continue
        lines += [f"## {title}", ""]
        for claim in claims:
            marks = [
                sources.setdefault((r.source_type, r.source_id), len(sources) + 1)
                for r in claim.sources
            ]
            lines.append(f"- {_plain(claim.text)} \\[{', '.join(map(str, marks))}\\]")
        if not claims:
            lines.append("Nothing recorded.")
        lines.append("")
    lines += ["## Sources", ""]
    lines += [f"{n}. {kind.replace('_', ' ')} {i}" for (kind, i), n in sources.items()]
    return "\n".join(lines) + "\n"
