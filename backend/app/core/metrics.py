"""
Enterprise Document Intelligence Platform - Prometheus Metrics Engine.
Defines standardized, low-cardinality Prometheus metrics, request tracking middleware,
and telemetry recording helpers for Phase 21: Prometheus & Grafana Monitoring.
"""

import logging
import re
import time
from typing import Any, Dict, List, Optional
from fastapi import Request, Response, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.routing import Match
from sqlalchemy.orm import Session
from sqlalchemy import func

from prometheus_client import (
    REGISTRY,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    CONTENT_TYPE_LATEST,
)

from app.core.config import settings

logger = logging.getLogger("enterprise_document_intelligence.metrics")


# =============================================================================
# 1. Idempotent Metric Factory (prevents Duplicate Timeseries errors on reload)
# =============================================================================

def _get_or_create_counter(name: str, documentation: str, labelnames=()) -> Counter:
    """Safely retrieves or registers a Prometheus Counter."""
    total_name = f"{name}_total" if not name.endswith("_total") else name
    base_name = name[:-6] if name.endswith("_total") else name

    if base_name in REGISTRY._names_to_collectors:
        collector = REGISTRY._names_to_collectors[base_name]
        if isinstance(collector, Counter):
            return collector
    if total_name in REGISTRY._names_to_collectors:
        collector = REGISTRY._names_to_collectors[total_name]
        if isinstance(collector, Counter):
            return collector

    return Counter(name, documentation, labelnames=labelnames, registry=REGISTRY)


def _get_or_create_gauge(name: str, documentation: str, labelnames=()) -> Gauge:
    """Safely retrieves or registers a Prometheus Gauge."""
    if name in REGISTRY._names_to_collectors:
        collector = REGISTRY._names_to_collectors[name]
        if isinstance(collector, Gauge):
            return collector
    return Gauge(name, documentation, labelnames=labelnames, registry=REGISTRY)


def _get_or_create_histogram(
    name: str,
    documentation: str,
    labelnames=(),
    buckets=Histogram.DEFAULT_BUCKETS,
) -> Histogram:
    """Safely retrieves or registers a Prometheus Histogram."""
    if name in REGISTRY._names_to_collectors:
        collector = REGISTRY._names_to_collectors[name]
        if isinstance(collector, Histogram):
            return collector
    return Histogram(name, documentation, labelnames=labelnames, buckets=buckets, registry=REGISTRY)


# =============================================================================
# 2. Metric Definitions (Low Cardinality & Proper Semantics)
# =============================================================================

# --- A. Document Processing Totals, Failures & Durations ---
doc_processing_total = _get_or_create_counter(
    "doc_processing_total",
    "Total document processing executions by document type and terminal status",
    labelnames=["document_type", "status"],
)

doc_processing_duration_seconds = _get_or_create_histogram(
    "doc_processing_duration_seconds",
    "Document pipeline processing execution latency in seconds",
    labelnames=["document_type", "stage"],
    buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0],
)

# --- B. OCR Operations, Durations & Failures ---
ocr_operations_total = _get_or_create_counter(
    "ocr_operations_total",
    "Total OCR engine execution runs by engine name and status",
    labelnames=["engine", "status"],
)

ocr_failures_total = _get_or_create_counter(
    "ocr_failures_total",
    "OCR engine failures by engine name and error categorization",
    labelnames=["engine", "error_type"],
)

ocr_duration_seconds = _get_or_create_histogram(
    "ocr_duration_seconds",
    "OCR inference and page extraction duration in seconds",
    labelnames=["engine"],
    buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0],
)

# --- C. Field Extraction Operations & Failures ---
extraction_operations_total = _get_or_create_counter(
    "extraction_operations_total",
    "Total field extraction attempts by document type and status",
    labelnames=["document_type", "status"],
)

extraction_failures_total = _get_or_create_counter(
    "extraction_failures_total",
    "Field extraction errors by document type and failure category",
    labelnames=["document_type", "error_type"],
)

# --- D. Model Inference Counts & Latency ---
model_inference_total = _get_or_create_counter(
    "model_inference_total",
    "Total machine learning model inference executions by model and status",
    labelnames=["model_name", "model_version", "status"],
)

model_inference_duration_seconds = _get_or_create_histogram(
    "model_inference_duration_seconds",
    "Model inference latency distribution in seconds",
    labelnames=["model_name", "model_version"],
    buckets=[0.002, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5],
)

# --- E. Deterministic Validation Operations & Failures ---
validation_runs_total = _get_or_create_counter(
    "validation_runs_total",
    "Total validation rule evaluations by document type and outcome",
    labelnames=["document_type", "status"],
)

validation_failures_total = _get_or_create_counter(
    "validation_failures_total",
    "Validation rule violations by document type, rule category, and severity",
    labelnames=["document_type", "rule_category", "severity"],
)

# --- F. Human-in-the-Loop Review Queue Workload ---
review_queue_size = _get_or_create_gauge(
    "review_queue_size",
    "Current active human review queue items by document type, priority, and status",
    labelnames=["document_type", "priority", "status"],
)

# --- G. Data Drift & Model Monitoring Alerts ---
drift_alerts_total = _get_or_create_counter(
    "drift_alerts_total",
    "Statistical data and model drift alerts triggered by metric and category",
    labelnames=["metric_name", "category", "severity"],
)

drift_metric_value = _get_or_create_gauge(
    "drift_metric_value",
    "Current calculated statistical drift value by metric name and category",
    labelnames=["metric_name", "category"],
)

# --- H. HTTP Request Traffic, Latency & Error Counts ---
http_requests_total = _get_or_create_counter(
    "http_requests_total",
    "Total inbound HTTP requests processed by method, endpoint, and status code",
    labelnames=["method", "endpoint", "status_code"],
)

http_request_duration_seconds = _get_or_create_histogram(
    "http_request_duration_seconds",
    "HTTP request latency distribution in seconds by method and endpoint template",
    labelnames=["method", "endpoint"],
    buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
)

http_errors_total = _get_or_create_counter(
    "http_errors_total",
    "Total HTTP response errors categorized by method, endpoint, and error class",
    labelnames=["method", "endpoint", "error_class"],
)

# --- I. Application & Database Health Telemetry ---
app_info = _get_or_create_gauge(
    "doc_intelligence_app_info",
    "Static application build, version, and environment metadata",
    labelnames=["version", "environment"],
)

db_health_status = _get_or_create_gauge(
    "db_health_status",
    "Database connectivity health state (1.0 = connected/healthy, 0.0 = degraded/disconnected)",
    labelnames=["engine"],
)

# --- J. AP Reconciliation & Discrepancies ---
reconciliation_duration_seconds = _get_or_create_histogram(
    "reconciliation_duration_seconds",
    "AP three-way and two-way reconciliation execution latency in seconds",
    labelnames=["match_type", "status"],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
)

discrepancies_total = _get_or_create_counter(
    "discrepancies_total",
    "AP matching discrepancies detected by rule category and severity",
    labelnames=["rule_category", "severity"],
)

# --- K. Workflow Backlog, Queue Age & Turnaround ---
workflow_backlog_total = _get_or_create_gauge(
    "workflow_backlog_total",
    "Active workflow queue backlog size by queue type and status",
    labelnames=["queue_name", "status"],
)

workflow_oldest_item_seconds = _get_or_create_gauge(
    "workflow_oldest_item_seconds",
    "Age in seconds of the oldest pending item in the workflow queue",
    labelnames=["queue_name"],
)

approval_turnaround_seconds = _get_or_create_histogram(
    "approval_turnaround_seconds",
    "Approval workflow completion turnaround time in seconds",
    labelnames=["policy_level"],
    buckets=[60.0, 300.0, 900.0, 3600.0, 14400.0, 86400.0, 259200.0],
)

# --- L. Webhook Delivery & Integrations ---
webhook_delivery_failures_total = _get_or_create_counter(
    "webhook_delivery_failures_total",
    "Failed outbound webhook deliveries by event type and failure reason",
    labelnames=["event_type", "reason"],
)

# --- M. Agent Observability & Costs ---
agent_request_duration_seconds = _get_or_create_histogram(
    "agent_request_duration_seconds",
    "DocOps agent request processing duration in seconds",
    labelnames=["model", "status"],
    buckets=[0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 20.0, 60.0],
)

agent_tool_failures_total = _get_or_create_counter(
    "agent_tool_failures_total",
    "DocOps agent tool execution failures by tool name and error category",
    labelnames=["tool_name", "error_category"],
)

model_usage_tokens_total = _get_or_create_counter(
    "model_usage_tokens_total",
    "Total token consumption by model name and token category (prompt vs completion)",
    labelnames=["model_name", "token_type"],
)

model_cost_dollars_total = _get_or_create_counter(
    "model_cost_dollars_total",
    "Estimated operational model inference cost in US Dollars",
    labelnames=["model_name"],
)

# --- M2. Multi-Agent Enterprise Intelligence Metrics ---
multi_agent_investigations_total = _get_or_create_counter(
    "multi_agent_investigations_total",
    "Total multi-agent investigations executed by terminal status, risk level, and recommendation",
    labelnames=["status", "risk_level", "recommendation"],
)

multi_agent_risk_scores_histogram = _get_or_create_histogram(
    "multi_agent_risk_scores_histogram",
    "Distribution of multi-agent synthesized composite risk scores",
    labelnames=["risk_level"],
    buckets=[0.0, 10.0, 25.0, 50.0, 75.0, 90.0, 100.0],
)

multi_agent_findings_total = _get_or_create_counter(
    "multi_agent_findings_total",
    "Total specialist agent findings classified by specialist persona, finding type, and severity",
    labelnames=["persona", "finding_type", "severity"],
)

# --- N. Worker Reliability ---
worker_failures_total = _get_or_create_counter(
    "worker_failures_total",
    "Background worker task execution failures by task name and error category",
    labelnames=["task_name", "error_category"],
)

worker_retries_total = _get_or_create_counter(
    "worker_retries_total",
    "Background worker task retries triggered by task name",
    labelnames=["task_name"],
)


# =============================================================================
# 3. Telemetry Helper Functions
# =============================================================================

def record_document_processing(
    document_type: str,
    status: str,
    duration: float,
    stage: str = "overall",
) -> None:
    """Records a document processing execution event and duration."""
    doc_type = (document_type or "unknown").lower()
    st = (status or "unknown").lower()
    doc_processing_total.labels(document_type=doc_type, status=st).inc()
    doc_processing_duration_seconds.labels(document_type=doc_type, stage=stage).observe(max(0.0, duration))


def record_ocr(
    engine: str,
    status: str,
    duration: float,
    error_type: Optional[str] = None,
) -> None:
    """Records an OCR processing execution event, duration, and optional failure."""
    eng = (engine or "unknown").lower()
    st = (status or "unknown").lower()
    ocr_operations_total.labels(engine=eng, status=st).inc()
    ocr_duration_seconds.labels(engine=eng).observe(max(0.0, duration))
    if error_type or st in ["failed", "ocr_failed", "failure"]:
        err = (error_type or "unknown_error").lower()
        ocr_failures_total.labels(engine=eng, error_type=err).inc()


def record_extraction(
    document_type: str,
    status: str,
    error_type: Optional[str] = None,
) -> None:
    """Records a structured field extraction execution event and optional failure."""
    doc_type = (document_type or "unknown").lower()
    st = (status or "unknown").lower()
    extraction_operations_total.labels(document_type=doc_type, status=st).inc()
    if error_type or st in ["failed", "extraction_failed", "failure"]:
        err = (error_type or "general_error").lower()
        extraction_failures_total.labels(document_type=doc_type, error_type=err).inc()


def record_model_inference(
    model_name: str,
    model_version: str,
    status: str,
    duration: float,
) -> None:
    """Records a machine learning model inference execution and latency."""
    m_name = model_name or "unknown_model"
    m_ver = model_version or "v1.0.0"
    st = (status or "unknown").lower()
    model_inference_total.labels(model_name=m_name, model_version=m_ver, status=st).inc()
    model_inference_duration_seconds.labels(model_name=m_name, model_version=m_ver).observe(max(0.0, duration))


def record_validation(
    document_type: str,
    status: str,
    failures: Optional[List[Dict[str, Any]]] = None,
) -> None:
    """Records a deterministic validation run and individual rule failures."""
    doc_type = (document_type or "unknown").lower()
    st = (status or "unknown").lower()
    validation_runs_total.labels(document_type=doc_type, status=st).inc()

    if failures:
        for f in failures:
            cat = str(f.get("rule_category", f.get("category", "general"))).lower()
            sev = str(f.get("severity", "error")).lower()
            validation_failures_total.labels(
                document_type=doc_type,
                rule_category=cat,
                severity=sev,
            ).inc()


def set_review_queue_size(
    document_type: str,
    priority: str,
    status: str,
    count: int,
) -> None:
    """Updates the review queue gauge for a specific category."""
    doc_type = (document_type or "unknown").lower()
    prio = str(priority or "medium").upper()
    st = str(status or "pending").upper()
    review_queue_size.labels(document_type=doc_type, priority=prio, status=st).set(max(0, count))


def sync_review_queue_metrics(db: Session) -> None:
    """
    Synchronizes the review_queue_size gauge with actual database state.
    Groups counts by document_type, priority, and status.
    """
    try:
        from app.models.review import ReviewQueue
        results = (
            db.query(
                ReviewQueue.document_type,
                ReviewQueue.priority,
                ReviewQueue.status,
                func.count(ReviewQueue.id),
            )
            .group_by(ReviewQueue.document_type, ReviewQueue.priority, ReviewQueue.status)
            .all()
        )

        # Clear existing labels and update with fresh counts
        for doc_type, priority, status_val, count in results:
            d_type = doc_type.value if hasattr(doc_type, "value") else str(doc_type)
            p_val = priority.value if hasattr(priority, "value") else str(priority)
            s_val = status_val.value if hasattr(status_val, "value") else str(status_val)
            set_review_queue_size(d_type, p_val, s_val, count)

    except Exception as exc:
        logger.debug(f"Unable to synchronize review queue gauge (expected during early startup or test teardown): {exc}")


def record_drift_alert(
    metric_name: str,
    category: str,
    severity: str = "warning",
) -> None:
    """Increments the drift alerts counter."""
    m_name = metric_name or "unknown"
    cat = (category or "unknown").upper()
    sev = (severity or "warning").lower()
    drift_alerts_total.labels(metric_name=m_name, category=cat, severity=sev).inc()


def set_drift_metric(
    metric_name: str,
    category: str,
    value: float,
) -> None:
    """Sets the current statistical drift gauge value."""
    m_name = metric_name or "unknown"
    cat = (category or "unknown").upper()
    drift_metric_value.labels(metric_name=m_name, category=cat).set(value if value is not None else 0.0)


def set_db_health(engine: str, is_healthy: bool) -> None:
    """Updates the database connectivity gauge."""
    eng = (engine or "postgresql").lower()
    db_health_status.labels(engine=eng).set(1.0 if is_healthy else 0.0)


def record_reconciliation(match_type: str, status: str, duration: float) -> None:
    """Records an AP two-way or three-way matching duration and terminal outcome."""
    m_type = (match_type or "three_way").lower()
    st = (status or "matched").lower()
    reconciliation_duration_seconds.labels(match_type=m_type, status=st).observe(max(0.0, duration))


def record_discrepancy(rule_category: str, severity: str = "warning") -> None:
    """Records detected AP matching discrepancies by category and severity."""
    cat = (rule_category or "general").lower()
    sev = (severity or "warning").lower()
    discrepancies_total.labels(rule_category=cat, severity=sev).inc()


def record_workflow_backlog(
    queue_name: str,
    count: int,
    status: str = "pending",
    oldest_age_seconds: float = 0.0,
) -> None:
    """Updates workflow queue backlog gauge and oldest item latency."""
    q_name = (queue_name or "review_queue").lower()
    st = (status or "pending").lower()
    workflow_backlog_total.labels(queue_name=q_name, status=st).set(max(0, count))
    if oldest_age_seconds > 0:
        workflow_oldest_item_seconds.labels(queue_name=q_name).set(max(0.0, oldest_age_seconds))


def record_approval_turnaround(policy_level: str, duration_seconds: float) -> None:
    """Records elapsed turnaround time for approval case completion."""
    pol = (policy_level or "standard").lower()
    approval_turnaround_seconds.labels(policy_level=pol).observe(max(0.0, duration_seconds))


def record_webhook_failure(event_type: str, reason: str = "unknown") -> None:
    """Records outbound webhook delivery failure by event type and failure categorization."""
    ev = (event_type or "document.processed").lower()
    res = (reason or "timeout").lower()
    webhook_delivery_failures_total.labels(event_type=ev, reason=res).inc()


def record_agent_turn(
    model: str,
    status: str,
    duration: float,
    tokens: int = 0,
    cost: float = 0.0,
) -> None:
    """Records DocOps agent operational turn duration, token usage, and cost."""
    mod = (model or "gemini-1.5-pro").lower()
    st = (status or "success").lower()
    agent_request_duration_seconds.labels(model=mod, status=st).observe(max(0.0, duration))
    if tokens > 0:
        model_usage_tokens_total.labels(model_name=mod, token_type="total").inc(tokens)
    if cost > 0.0:
        model_cost_dollars_total.labels(model_name=mod).inc(cost)


def record_agent_tool_failure(tool_name: str, error_category: str = "execution_error") -> None:
    """Records an agent tool invocation failure."""
    t_name = (tool_name or "unknown_tool").lower()
    err_cat = (error_category or "execution_error").lower()
    agent_tool_failures_total.labels(tool_name=t_name, error_category=err_cat).inc()


def record_worker_failure(task_name: str, error_category: str = "runtime_exception") -> None:
    """Records a background worker task failure."""
    t_name = (task_name or "background_task").lower()
    err_cat = (error_category or "runtime_exception").lower()
    worker_failures_total.labels(task_name=t_name, error_category=err_cat).inc()


def record_worker_retry(task_name: str) -> None:
    """Records a background worker task retry."""
    t_name = (task_name or "background_task").lower()
    worker_retries_total.labels(task_name=t_name).inc()


def record_multi_agent_investigation(
    status: str,
    risk_level: str,
    recommendation: str,
    score: float = 0.0,
) -> None:
    """Records multi-agent ensemble investigation status, risk rating, and recommendation."""
    st = (status or "completed").lower()
    rl = (risk_level or "low").upper()
    rec = (recommendation or "human_review").upper()
    multi_agent_investigations_total.labels(status=st, risk_level=rl, recommendation=rec).inc()
    multi_agent_risk_scores_histogram.labels(risk_level=rl).observe(max(0.0, min(100.0, score)))


def record_multi_agent_finding(
    persona: str,
    finding_type: str,
    severity: str,
) -> None:
    """Records specialist finding classified by agent persona, finding type, and severity."""
    p = (persona or "unknown_specialist").upper()
    ft = (finding_type or "general_finding").upper()
    sev = (severity or "info").upper()
    multi_agent_findings_total.labels(persona=p, finding_type=ft, severity=sev).inc()


# =============================================================================
# 4. HTTP Metrics Middleware (Normalized Routes, Low Cardinality)
# =============================================================================

def _normalize_route_path(request: Request) -> str:
    """
    Extracts a low-cardinality endpoint template from the incoming request.
    Uses matched route path (e.g. '/api/v1/documents/{id}') or regex sanitized fallback.
    """
    # 1. Attempt matched route template extraction from FastAPI scope
    try:
        app = request.app
        for route in getattr(app, "routes", []):
            match, _ = route.matches(request.scope)
            if match == Match.FULL:
                return getattr(route, "path", request.url.path)
    except Exception:
        pass

    # 2. Fallback: sanitize path against UUIDs and IDs to prevent label explosion
    raw_path = request.url.path
    # Replace UUID patterns
    sanitized = re.sub(
        r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
        "{id}",
        raw_path,
    )
    # Replace document IDs like doc_1234abcd
    sanitized = re.sub(r"doc_[a-zA-Z0-9_\-]+", "{id}", sanitized)
    # Replace numeric path segments like /123/ -> /{id}/
    sanitized = re.sub(r"/\d+(?=/|$)", "/{id}", sanitized)
    return sanitized or "/"


class PrometheusMiddleware(BaseHTTPMiddleware):
    """
    High-performance Starlette/FastAPI middleware tracking HTTP request volume,
    latency distributions, and error classifications with strict label constraints.
    """

    async def dispatch(self, request: Request, call_next):
        # Exclude scrape endpoint itself from polluting traffic metrics
        if request.url.path in ["/metrics", "/api/v1/metrics", "/health", "/api/v1/health"]:
            return await call_next(request)

        method = request.method
        endpoint = _normalize_route_path(request)
        start_time = time.perf_counter()

        try:
            response = await call_next(request)
            duration = max(0.0, time.perf_counter() - start_time)
            status_code = str(response.status_code)

            http_requests_total.labels(
                method=method,
                endpoint=endpoint,
                status_code=status_code,
            ).inc()

            http_request_duration_seconds.labels(
                method=method,
                endpoint=endpoint,
            ).observe(duration)

            if response.status_code >= 400:
                err_class = "5xx" if response.status_code >= 500 else "4xx"
                http_errors_total.labels(
                    method=method,
                    endpoint=endpoint,
                    error_class=err_class,
                ).inc()

            return response

        except Exception as exc:
            duration = max(0.0, time.perf_counter() - start_time)
            http_requests_total.labels(
                method=method,
                endpoint=endpoint,
                status_code="500",
            ).inc()

            http_request_duration_seconds.labels(
                method=method,
                endpoint=endpoint,
            ).observe(duration)

            http_errors_total.labels(
                method=method,
                endpoint=endpoint,
                error_class="5xx",
            ).inc()
            raise exc


# =============================================================================
# 5. Protected Prometheus Scraping Endpoint Handler
# =============================================================================

async def metrics_endpoint(request: Request) -> Response:
    """
    Exposes standard Prometheus metric text format.
    Enforces optional bearer token authentication if METRICS_SCRAPE_TOKEN is configured.
    """
    expected_token = getattr(settings, "METRICS_SCRAPE_TOKEN", None)

    if expected_token:
        # Check Authorization header (Bearer <token>) or X-Metrics-Token
        auth_header = request.headers.get("Authorization", "")
        token_header = request.headers.get("X-Metrics-Token", "")

        bearer_token = ""
        if auth_header.startswith("Bearer "):
            bearer_token = auth_header[7:].strip()

        provided_token = bearer_token or token_header
        if provided_token != expected_token:
            return Response(
                content="Unauthorized metrics scrape request.\n",
                status_code=status.HTTP_401_UNAUTHORIZED,
                headers={"WWW-Authenticate": "Bearer"},
                media_type="text/plain",
            )

    # Sync live dynamic review queue gauges from DB if available
    try:
        from app.database.session import SessionLocal
        with SessionLocal() as db:
            sync_review_queue_metrics(db)
    except Exception:
        pass

    # Export Prometheus formatted metrics
    content = generate_latest(REGISTRY)
    return Response(content=content, media_type=CONTENT_TYPE_LATEST)
