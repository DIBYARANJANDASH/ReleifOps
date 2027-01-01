from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.deps import Actor, Db
from app.domain.enums import IncidentStatus, ReportStatus
from app.schemas.common import Contract
from app.schemas.decisions import IncidentVerification, ReportReview
from app.schemas.incidents import IncidentDetail, IncidentSummary
from app.schemas.risk import RiskAssessmentResult
from app.schemas.verification import AnalysisView
from app.services import incidents, review

router = APIRouter()


class ReviewResult(Contract):
    report_status: ReportStatus
    incident_id: UUID | None


@router.get("/reports/{report_id}/analysis", tags=["review"])
def analysis(report_id: UUID, actor: Actor, db: Db) -> AnalysisView:
    return review.analyse(db, actor, report_id)


@router.post("/reports/{report_id}/review", tags=["review"])
def review_report(report_id: UUID, body: ReportReview, actor: Actor, db: Db) -> ReviewResult:
    status, incident_id = review.review_report(db, actor, report_id, body)
    return ReviewResult(report_status=status, incident_id=incident_id)


@router.get("/incidents", tags=["incidents"])
def list_incidents(
    actor: Actor,
    db: Db,
    status: IncidentStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[IncidentSummary]:
    return incidents.list_incidents(db, actor, status, limit, offset)


@router.get("/incidents/{incident_id}", tags=["incidents"])
def get_incident(incident_id: UUID, actor: Actor, db: Db) -> IncidentDetail:
    return incidents.get_incident(db, actor, incident_id)


@router.post("/incidents/{incident_id}/verification", tags=["incidents"])
def verify(
    incident_id: UUID, body: IncidentVerification, actor: Actor, db: Db
) -> IncidentDetail:
    return incidents.verify_incident(db, actor, incident_id, body)


@router.post("/incidents/{incident_id}/risk-assessments", status_code=201, tags=["incidents"])
def assess(incident_id: UUID, actor: Actor, db: Db) -> RiskAssessmentResult:
    return incidents.assess(db, actor, incident_id)
