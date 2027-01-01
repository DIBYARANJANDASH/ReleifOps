from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Header, Query, Response, UploadFile

from app.api.deps import Actor, Config, Db, limit_submissions
from app.domain.enums import ReportStatus
from app.providers.storage import Storage, build_storage
from app.schemas.reports import EvidenceView, ReportSubmission, ReportView
from app.services import reports

router = APIRouter(tags=["reports"])


def get_storage(settings: Config) -> Storage:
    return build_storage(settings)


Store = Annotated[Storage, Depends(get_storage)]
IdempotencyKey = Annotated[
    str, Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9_-]{8,100}$")
]


@router.post("/reports", status_code=201, dependencies=[Depends(limit_submissions)])
def submit(
    body: ReportSubmission, key: IdempotencyKey, actor: Actor, db: Db, response: Response
) -> ReportView:
    view, created = reports.submit_report(db, actor, body, key)
    if not created:
        response.status_code = 200
    return view


@router.get("/reports")
def list_reports(
    actor: Actor,
    db: Db,
    status: ReportStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ReportView]:
    return reports.list_reports(db, actor, status, limit, offset)


@router.get("/reports/{report_id}")
def get_report(report_id: UUID, actor: Actor, db: Db) -> ReportView:
    return reports.get_report(db, actor, report_id)


@router.post(
    "/reports/{report_id}/evidence", status_code=201, dependencies=[Depends(limit_submissions)]
)
def upload(
    report_id: UUID,
    file: Annotated[UploadFile, File()],
    actor: Actor,
    db: Db,
    storage: Store,
    settings: Config,
    response: Response,
) -> EvidenceView:
    data = file.file.read(settings.max_evidence_bytes + 1)
    view, created = reports.add_evidence(db, actor, report_id, data, storage, settings)
    if not created:
        response.status_code = 200
    return view


@router.get("/evidence/{evidence_id}")
def download(evidence_id: UUID, actor: Actor, db: Db, storage: Store) -> Response:
    asset, data = reports.read_evidence(db, actor, evidence_id, storage)
    extension = asset.storage_key.rsplit(".", 1)[-1]
    return Response(
        data,
        media_type=asset.content_type,
        headers={
            # Downloaded, never rendered in our site's origin.
            "Content-Disposition": f'attachment; filename="evidence-{asset.id}.{extension}"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )
