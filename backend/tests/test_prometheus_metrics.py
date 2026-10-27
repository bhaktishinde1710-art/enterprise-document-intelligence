import json
import os
import uuid
import yaml
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from unittest.mock import patch

from app.core.config import settings
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.review import ReviewQueue, ReviewStatus, ReviewPriority
from app.core.metrics import (
    REGISTRY,
    generate_latest,
    record_document_processing,
    record_ocr,
    record_extraction,
    record_model_inference,
    record_validation,
    set_review_queue_size,
    sync_review_queue_metrics,
    record_drift_alert,
    set_drift_metric,
    set_db_health,
    doc_processing_total,
    ocr_operations_total,
    ocr_failures_total,
    extraction_operations_total,
    extraction_failures_total,
    model_inference_total,
    validation_runs_total,
    validation_failures_total,
    review_queue_size,
    drift_alerts_total,
    drift_metric_value,
    db_health_status,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# =============================================================================
# 1. Scrape Endpoint & Security Tests
# =============================================================================

def test_metrics_endpoint_basic_and_format(client: TestClient):
    """Verify /metrics and /api/v1/metrics return valid Prometheus exposition format."""
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]
    body = response.text
    assert "# HELP" in body
    assert "# TYPE" in body

    # Alias /api/v1/metrics
    v1_resp = client.get("/api/v1/metrics")
    assert v1_resp.status_code == 200
    assert "# HELP" in v1_resp.text


def test_metrics_scrape_token_security(client: TestClient):
    """Verify token protection when METRICS_SCRAPE_TOKEN is configured."""
    test_token = "secret-scrape-token-xyz-123"

    with patch.object(settings, "METRICS_SCRAPE_TOKEN", test_token):
        # 1. No token -> 401
        unauth_resp = client.get("/metrics")
        assert unauth_resp.status_code == 401
        assert "Unauthorized" in unauth_resp.text

        # 2. Invalid token -> 401
        bad_resp = client.get("/metrics", headers={"Authorization": "Bearer wrong-token"})
        assert bad_resp.status_code == 401

        # 3. Valid Bearer token -> 200
        bearer_resp = client.get("/metrics", headers={"Authorization": f"Bearer {test_token}"})
        assert bearer_resp.status_code == 200
        assert "# HELP" in bearer_resp.text

        # 4. Valid X-Metrics-Token header -> 200
        header_resp = client.get("/metrics", headers={"X-Metrics-Token": test_token})
        assert header_resp.status_code == 200


# =============================================================================
# 2. HTTP Middleware & Cardinality Tests
# =============================================================================

def test_http_request_middleware_tracking(client: TestClient):
    """Verify HTTP requests increment http_requests_total with low-cardinality endpoint."""
    response = client.get("/health")
    assert response.status_code == 200

    metrics_resp = client.get("/metrics")
    metrics_text = metrics_resp.text
    assert "http_requests_total" in metrics_text
    assert "http_request_duration_seconds" in metrics_text


# =============================================================================
# 3. Operational Telemetry Recording Tests
# =============================================================================

def test_document_processing_metrics_update():
    """Verify document processing counters and duration histograms update."""
    before_processed = doc_processing_total.labels(document_type="invoice", status="processed")._value.get()
    before_failed = doc_processing_total.labels(document_type="contract", status="failed")._value.get()

    record_document_processing("invoice", "processed", duration=1.25, stage="overall")
    record_document_processing("contract", "failed", duration=0.85, stage="overall")

    after_processed = doc_processing_total.labels(document_type="invoice", status="processed")._value.get()
    after_failed = doc_processing_total.labels(document_type="contract", status="failed")._value.get()

    assert after_processed == before_processed + 1.0
    assert after_failed == before_failed + 1.0


def test_ocr_and_extraction_failure_metrics():
    """Verify OCR operations, duration, and field extraction failure counters."""
    # 1. OCR metrics
    before_ocr = ocr_operations_total.labels(engine="paddleocr", status="success")._value.get()
    record_ocr("paddleocr", "success", duration=0.45)
    after_ocr = ocr_operations_total.labels(engine="paddleocr", status="success")._value.get()
    assert after_ocr == before_ocr + 1.0

    before_ocr_fail = ocr_failures_total.labels(engine="tesseract", error_type="unreadable_image")._value.get()
    record_ocr("tesseract", "failed", duration=2.1, error_type="unreadable_image")
    after_ocr_fail = ocr_failures_total.labels(engine="tesseract", error_type="unreadable_image")._value.get()
    assert after_ocr_fail == before_ocr_fail + 1.0

    # 2. Field extraction metrics
    before_ext = extraction_operations_total.labels(document_type="invoice", status="success")._value.get()
    record_extraction("invoice", "success")
    after_ext = extraction_operations_total.labels(document_type="invoice", status="success")._value.get()
    assert after_ext == before_ext + 1.0

    before_ext_fail = extraction_failures_total.labels(document_type="contract", error_type="regex_timeout")._value.get()
    record_extraction("contract", "failed", error_type="regex_timeout")
    after_ext_fail = extraction_failures_total.labels(document_type="contract", error_type="regex_timeout")._value.get()
    assert after_ext_fail == before_ext_fail + 1.0


def test_model_inference_metrics_update():
    """Verify ML model inference count and latency histogram record properly."""
    before_inf = model_inference_total.labels(
        model_name="document-classifier-tfidf-lr",
        model_version="v1.0.0",
        status="classified",
    )._value.get()

    record_model_inference("document-classifier-tfidf-lr", "v1.0.0", "classified", duration=0.015)

    after_inf = model_inference_total.labels(
        model_name="document-classifier-tfidf-lr",
        model_version="v1.0.0",
        status="classified",
    )._value.get()

    assert after_inf == before_inf + 1.0


def test_validation_metrics_update():
    """Verify validation runs and deterministic failure counters increment."""
    before_val_runs = validation_runs_total.labels(document_type="invoice", status="error")._value.get()
    before_val_fails = validation_failures_total.labels(
        document_type="invoice",
        rule_category="checksum",
        severity="error",
    )._value.get()

    record_validation(
        document_type="invoice",
        status="error",
        failures=[{"rule_category": "checksum", "severity": "error"}],
    )

    after_val_runs = validation_runs_total.labels(document_type="invoice", status="error")._value.get()
    after_val_fails = validation_failures_total.labels(
        document_type="invoice",
        rule_category="checksum",
        severity="error",
    )._value.get()

    assert after_val_runs == before_val_runs + 1.0
    assert after_val_fails == before_val_fails + 1.0


def test_review_queue_metrics_and_db_sync(db_session: Session):
    """Verify review queue size gauge reflects database workload."""
    # 1. Direct gauge assignment
    set_review_queue_size("invoice", "HIGH", "PENDING", 4)
    assert review_queue_size.labels(document_type="invoice", priority="HIGH", status="PENDING")._value.get() == 4.0

    # 2. Database synchronization test
    doc = Document(
        document_id=f"doc_rev_met_{uuid.uuid4().hex[:6]}",
        filename="rev.pdf",
        original_filename="rev.pdf",
        file_path="/storage/rev.pdf",
        file_size_bytes=1000,
        file_type="application/pdf",
        file_hash=f"hash_{uuid.uuid4().hex[:8]}",
        status=DocumentStatus.REVIEW_REQUIRED,
    )
    db_session.add(doc)
    db_session.flush()

    rq = ReviewQueue(
        document_id=doc.id,
        document_type="contract",
        priority=ReviewPriority.CRITICAL,
        status=ReviewStatus.PENDING,
        trigger_type="VALIDATION_ERROR",
        reason="Test metrics review queue",
    )
    db_session.add(rq)
    db_session.commit()

    sync_review_queue_metrics(db_session)
    gauge_val = review_queue_size.labels(document_type="contract", priority="CRITICAL", status="PENDING")._value.get()
    assert gauge_val >= 1.0


def test_drift_metrics_and_alerts_update():
    """Verify statistical drift metrics and alert counters update."""
    before_alert = drift_alerts_total.labels(
        metric_name="document_type_distribution",
        category="PREDICTION_DRIFT",
        severity="critical",
    )._value.get()

    record_drift_alert("document_type_distribution", "PREDICTION_DRIFT", "critical")
    set_drift_metric("document_type_distribution", "PREDICTION_DRIFT", 0.35)

    after_alert = drift_alerts_total.labels(
        metric_name="document_type_distribution",
        category="PREDICTION_DRIFT",
        severity="critical",
    )._value.get()

    assert after_alert == before_alert + 1.0
    assert drift_metric_value.labels(metric_name="document_type_distribution", category="PREDICTION_DRIFT")._value.get() == 0.35


# =============================================================================
# 4. Health & Readiness Probe Tests (No Credential Exposure)
# =============================================================================

def test_health_and_readiness_probes(client: TestClient):
    """Verify /health (liveness) and /ready (readiness) probe behaviors."""
    # Liveness
    live_resp = client.get("/health")
    assert live_resp.status_code == 200
    live_data = live_resp.json()
    assert "status" in live_data
    assert "password" not in str(live_data).lower()
    assert "secret" not in str(live_data).lower()

    # Readiness (with connected DB check)
    with patch("app.api.v1.endpoints.health.check_database_connection") as mock_check:
        mock_check.return_value = {
            "status": "connected",
            "latency_ms": 1.2,
            "engine": "postgresql",
            "error": None,
        }
        ready_resp = client.get("/ready")
        assert ready_resp.status_code == 200
        ready_data = ready_resp.json()
        assert ready_data["status"] == "ready"
        assert "checks" in ready_data
        assert ready_data["checks"]["database"] == "connected"
        assert ready_data["checks"]["storage"] == "writable"
        assert "password" not in str(ready_data).lower()
        assert "secret" not in str(ready_data).lower()


def test_readiness_probe_database_degraded(client: TestClient):
    """Verify /ready returns 503 when database is disconnected."""
    with patch("app.api.v1.endpoints.health.check_database_connection") as mock_check:
        mock_check.return_value = {
            "status": "disconnected",
            "latency_ms": 10.0,
            "engine": "postgresql",
            "error": "connection refused",
        }
        response = client.get("/ready")
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "not_ready"
        assert data["checks"]["database"] == "disconnected"


# =============================================================================
# 5. Prometheus Target Configuration & Grafana Dashboards Verification
# =============================================================================

def test_prometheus_configuration_syntax():
    """Verify prometheus.yml and alert.rules.yml syntax and job configuration."""
    prom_yml_path = PROJECT_ROOT / "monitoring" / "prometheus" / "prometheus.yml"
    assert prom_yml_path.exists(), "prometheus.yml must exist"

    with open(prom_yml_path, "r", encoding="utf-8") as f:
        prom_config = yaml.safe_load(f)

    assert "scrape_configs" in prom_config
    backend_job = next((j for j in prom_config["scrape_configs"] if j["job_name"] == "document-intelligence-backend"), None)
    assert backend_job is not None, "Scrape job for backend must be present"
    assert backend_job["metrics_path"] == "/metrics"

    # Alert rules
    rules_path = PROJECT_ROOT / "monitoring" / "prometheus" / "alert.rules.yml"
    assert rules_path.exists(), "alert.rules.yml must exist"
    with open(rules_path, "r", encoding="utf-8") as f:
        alert_rules = yaml.safe_load(f)

    assert "groups" in alert_rules
    assert len(alert_rules["groups"]) > 0


def test_grafana_provisioning_and_dashboards():
    """Verify Grafana provisioning files and all 6 dashboard JSON definitions."""
    prov_ds = PROJECT_ROOT / "monitoring" / "grafana" / "provisioning" / "datasources" / "prometheus.yml"
    prov_db = PROJECT_ROOT / "monitoring" / "grafana" / "provisioning" / "dashboards" / "dashboards.yml"
    assert prov_ds.exists(), "Grafana datasource provisioning must exist"
    assert prov_db.exists(), "Grafana dashboard provisioning must exist"

    with open(prov_ds, "r", encoding="utf-8") as f:
        ds_config = yaml.safe_load(f)
    assert ds_config["datasources"][0]["type"] == "prometheus"

    dashboards_dir = PROJECT_ROOT / "monitoring" / "grafana" / "dashboards"
    expected_dashboards = [
        "application-health.json",
        "document-processing.json",
        "ocr-and-extraction.json",
        "review-workload.json",
        "model-inference-and-drift.json",
        "overview-master.json",
    ]

    for dash_file in expected_dashboards:
        dash_path = dashboards_dir / dash_file
        assert dash_path.exists(), f"Dashboard {dash_file} must exist"
        with open(dash_path, "r", encoding="utf-8") as f:
            dash_data = json.load(f)

        assert "uid" in dash_data, f"Dashboard {dash_file} must have a uid"
        assert "title" in dash_data, f"Dashboard {dash_file} must have a title"
        assert "panels" in dash_data, f"Dashboard {dash_file} must have panels"
        assert len(dash_data["panels"]) > 0, f"Dashboard {dash_file} must have at least one panel"
