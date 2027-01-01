import hmac
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import func, select, text

from app import telemetry
from app.api.deps import Db
from app.api.limits import BodyLimit
from app.api.ratelimit import RateLimiter
from app.api.v1 import admin, auth, incidents, operations, reports, resources, situation
from app.config import get_settings
from app.db.models import Job, JobStatus
from app.services.errors import ServiceError

log = logging.getLogger("app.requests")


_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    # Map tile servers require the origin; paths are never sent to them.
    "Referrer-Policy": "strict-origin-when-cross-origin",
}
_CSP = (
    "default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; "
    "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'self'; "
    "form-action 'self'"
)


def _serve_web_app(app: FastAPI, folder: Path) -> None:
    app.mount("/assets", StaticFiles(directory=folder / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def web_app(path: str) -> Response:
        if path.startswith("api/"):
            return Response(status_code=404)
        # Client-side routes all load the same page; the path is never used to open a file.
        return FileResponse(folder / "index.html")


def _configure_logging() -> None:
    root = logging.getLogger("app")
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        root.addHandler(handler)
        root.setLevel(logging.INFO)


def create_app() -> FastAPI:
    _configure_logging()
    settings = get_settings()
    app = FastAPI(
        title="ReliefOps API",
        version="0.1.0",
        docs_url="/docs" if settings.api_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.api_docs else None,
    )
    app.state.limiter = RateLimiter()
    app.add_middleware(BodyLimit, upload_limit=settings.max_evidence_bytes)

    @app.middleware("http")
    async def request_log(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = uuid.uuid4().hex
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        # Built assets have content hashes in their names; everything else is private.
        if not request.url.path.startswith("/assets/"):
            response.headers["Cache-Control"] = "no-store"
        for name, value in _SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if not request.url.path.startswith("/docs"):  # the docs page loads from a CDN
            response.headers.setdefault("Content-Security-Policy", _CSP)
        if settings.cookie_secure:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        route = request.scope.get("route")
        template = getattr(route, "path", "unmatched")
        elapsed = time.perf_counter() - started
        telemetry.REQUESTS.labels(request.method, template, str(response.status_code)).inc()
        telemetry.LATENCY.labels(request.method, template).observe(elapsed)
        # The route template, never the query string or body.
        log.info(
            "request_id=%s method=%s route=%s status=%s ms=%.0f",
            request_id,
            request.method,
            template,
            response.status_code,
            elapsed * 1000,
        )
        return response

    @app.exception_handler(ServiceError)
    def service_error(_: Request, error: ServiceError) -> JSONResponse:
        body = {"code": error.code, "message": error.message, **error.details}
        headers = {}
        if "retry_after" in error.details:
            headers["Retry-After"] = str(error.details["retry_after"])
        return JSONResponse({"error": body}, status_code=error.status, headers=headers)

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

    @app.get("/metrics", include_in_schema=False)
    def metrics(request: Request, db: Db) -> Response:
        token = settings.metrics_token.get_secret_value()
        if not token:
            return Response(status_code=404)
        given = request.headers.get("Authorization", "")
        if not hmac.compare_digest(given.encode(), f"Bearer {token}".encode()):
            return Response(status_code=401)
        queue = dict(
            db.execute(select(Job.status, func.count()).group_by(Job.status)).all()
        )
        lines = "".join(
            f'reliefops_queue_jobs{{status="{s.value}"}} {queue.get(s, 0)}\n' for s in JobStatus
        )
        body = generate_latest() + ("# TYPE reliefops_queue_jobs gauge\n" + lines).encode()
        return Response(body, media_type=CONTENT_TYPE_LATEST)

    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    app.include_router(reports.router, prefix="/api/v1")
    app.include_router(incidents.router, prefix="/api/v1")
    app.include_router(resources.router, prefix="/api/v1")
    app.include_router(situation.router, prefix="/api/v1")
    app.include_router(operations.router, prefix="/api/v1")
    if settings.static_dir:
        _serve_web_app(app, settings.static_dir)
    telemetry.setup_tracing(settings, "reliefops-api", app)
    return app


app = create_app()
