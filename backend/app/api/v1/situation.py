import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import Actor, Config, Db
from app.providers.llm import LLM, build_llm
from app.schemas.decisions import SituationReportDecision
from app.schemas.situation import SituationView
from app.services import situation

router = APIRouter(prefix="/situation-reports", tags=["situation reports"])
log = logging.getLogger("app.situation")


def get_overview_llm(settings: Config) -> LLM | None:
    """The stand-in provider cannot write prose, so it adds no overview."""
    if settings.llm_provider == "fake":
        return None
    try:
        return build_llm(settings)
    except ValueError:
        log.error("the model provider is not fully configured; drafting without an overview")
        return None


Model = Annotated[LLM | None, Depends(get_overview_llm)]


@router.post("/drafts", status_code=201)
def create_draft(actor: Actor, db: Db, llm: Model) -> SituationView:
    return situation.create_draft(db, actor, llm)


@router.get("")
def list_reports(
    actor: Actor,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[SituationView]:
    return situation.list_reports(db, actor, limit, offset)


@router.post("/{report_id}/decision")
def decide(
    report_id: UUID, body: SituationReportDecision, actor: Actor, db: Db
) -> SituationView:
    return situation.decide(db, actor, report_id, body)


@router.get("/{report_id}/export")
def export(report_id: UUID, actor: Actor, db: Db) -> Response:
    return Response(
        situation.export(db, actor, report_id),
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="situation-report-{report_id}.md"',
            "X-Content-Type-Options": "nosniff",
        },
    )
