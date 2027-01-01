import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.deps import Db
from app.api.limits import BodyLimit
from app.api.v1 import admin, auth, incidents, reports, resources, situation
from app.config import get_settings
from app.services.errors import ServiceError

log = logging.getLogger("app.requests")


def _configure_logging() -> None:
    root = logging.getLogger("app")
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        root.addHandler(handler)
        root.setLevel(logging.INFO)


def create_app() -> FastAPI:
    _configure_logging()
    app = FastAPI(title="ReliefOps API", version="0.1.0")
    app.add_middleware(BodyLimit, upload_limit=get_settings().max_evidence_bytes)

    @app.middleware("http")
    async def request_log(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = uuid.uuid4().hex
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["Cache-Control"] = "no-store"
        route = request.scope.get("route")
        # The route template, never the query string or body.
        log.info(
            "request_id=%s method=%s route=%s status=%s ms=%.0f",
            request_id,
            request.method,
            getattr(route, "path", "unmatched"),
            response.status_code,
            (time.perf_counter() - started) * 1000,
        )
        return response

    @app.exception_handler(ServiceError)
    def service_error(_: Request, error: ServiceError) -> JSONResponse:
        body = {"code": error.code, "message": error.message, **error.details}
        return JSONResponse({"error": body}, status_code=error.status)

    @app.exception_handler(RequestValidationError)
    def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        # FastAPI's default echoes the input back, which would include passwords.
        fields = [{"field": list(e["loc"]), "message": e["msg"]} for e in error.errors()]
        body = {"code": "invalid_request", "message": "Invalid request.", "fields": fields}
        return JSONResponse({"error": body}, status_code=422)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready(db: Db) -> dict[str, str]:
        db.execute(text("SELECT 1"))
        return {"status": "ready"}

    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    app.include_router(reports.router, prefix="/api/v1")
    app.include_router(incidents.router, prefix="/api/v1")
    app.include_router(resources.router, prefix="/api/v1")
    app.include_router(situation.router, prefix="/api/v1")
    return app


app = create_app()
