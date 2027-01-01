"""Metrics and traces. Labels and spans carry identifiers and outcomes, never report content."""

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import Counter, Histogram

from app.config import Settings

tracer = trace.get_tracer("reliefops")

REQUESTS = Counter("reliefops_http_requests_total", "HTTP requests", ["method", "route", "status"])
LATENCY = Histogram("reliefops_http_request_seconds", "Request duration", ["method", "route"])
JOBS = Counter("reliefops_jobs_total", "Background job results", ["outcome"])
EXTRACTIONS = Counter("reliefops_extractions_total", "Report extraction results", ["outcome"])


def setup_tracing(settings: Settings, service: str, app: FastAPI | None = None) -> None:
    if not settings.otlp_endpoint:
        return
    provider = TracerProvider(resource=Resource.create({"service.name": service}))
    url = settings.otlp_endpoint.rstrip("/") + "/v1/traces"
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=url)))
    trace.set_tracer_provider(provider)
    if app is not None:
        FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)
