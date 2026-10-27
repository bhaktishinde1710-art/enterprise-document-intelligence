# Prometheus & Grafana Monitoring Architecture & Deployment

## 1. Executive Summary

This document specifies the architecture, metric catalog, scrape security, alerting rules, and Grafana dashboard provisioning for **Phase 21: Prometheus & Grafana Monitoring** on the Enterprise Document Intelligence Platform.

Phase 21 delivers enterprise observability across the platform by integrating `prometheus_client` into FastAPI, capturing low-cardinality operational telemetry across ingestion, OCR, extraction, classification, validation, human review, and data drift, providing isolated `/metrics` and `/ready` probes, and provisioning production-ready Grafana dashboards.

---

## 2. Observability Architecture Overview

```
                                         +------------------------------------+
                                         |         Grafana Service            |
                                         |      (Port 3001:3000 / Alpine)     |
                                         |   Provisioned from dashboards/*.json|
                                         +-----------------+------------------+
                                                           |
                                                PromQL     | Real-time Queries
                                                           v
                                         +------------------------------------+
                                         |        Prometheus Server           |
                                         |       (Port 9090 / v2.52.0)        |
                                         | Scrapes every 15s via prometheus.yml|
                                         +-----------------+------------------+
                                                           |
                                                           | HTTP GET /metrics
                                                           | (Optional Bearer Token)
                                                           v
+-----------------------------------------------------------------------------+
| FastAPI Application Backend (:8000)                                         |
|                                                                             |
|  +------------------------+  +-------------------+  +--------------------+  |
|  | PrometheusMiddleware   |  | Ingestion & OCR   |  | ML Inference Engine|  |
|  | - http_requests_total  |  | - doc_processing  |  | - model_inference  |  |
|  | - http_duration_seconds|  | - ocr_operations  |  | - inference_latency|  |
|  | - http_errors_total    |  | - ocr_failures    |  +--------------------+  |
|  +------------------------+  +-------------------+                          |
|                                                                             |
|  +------------------------+  +-------------------+  +--------------------+  |
|  | Extraction & Validation|  | Review Queue Work |  | Drift & Health     |  |
|  | - extraction_operations|  | - review_queue_   |  | - drift_alerts     |  |
|  | - validation_runs      |  |   size (Gauge)    |  | - drift_metric_val |  |
|  | - validation_failures  |  +-------------------+  | - db_health_status |  |
|  +------------------------+                         +--------------------+  |
+-----------------------------------------------------------------------------+
```

---

## 3. Metric Catalog & Semantic Types

All metrics follow standard Prometheus naming conventions (`_total` for monotonic counters, `_seconds` for durations, gauges for instantaneous values). High-cardinality labels (document IDs, filenames, user IDs, raw texts) are strictly forbidden.

| Metric Name | Type | Label Names | Description |
|:---|:---|:---|:---|
| `doc_processing_total` | Counter | `document_type`, `status` | Total document processing pipeline executions. |
| `doc_processing_duration_seconds` | Histogram | `document_type`, `stage` | Pipeline execution latency by processing stage (`overall`, `ocr`, `validation`). |
| `ocr_operations_total` | Counter | `engine`, `status` | Total OCR execution attempts by engine (`paddleocr`, `tesseract`). |
| `ocr_failures_total` | Counter | `engine`, `error_type` | OCR failures categorized by error domain. |
| `ocr_duration_seconds` | Histogram | `engine` | Latency distribution of OCR page text extraction in seconds. |
| `extraction_operations_total` | Counter | `document_type`, `status` | Total structured field extraction operations. |
| `extraction_failures_total` | Counter | `document_type`, `error_type` | Extraction parsing or rule matching failures. |
| `model_inference_total` | Counter | `model_name`, `model_version`, `status` | Total ML classifier and entity extraction inferences. |
| `model_inference_duration_seconds` | Histogram | `model_name`, `model_version` | Model inference latency distribution in seconds. |
| `validation_runs_total` | Counter | `document_type`, `status` | Deterministic validation rule engine executions. |
| `validation_failures_total` | Counter | `document_type`, `rule_category`, `severity` | Validation rule failures by category (`checksum`, `date_order`, etc.). |
| `review_queue_size` | Gauge | `document_type`, `priority`, `status` | Current active human review workload grouped by priority and status. |
| `drift_alerts_total` | Counter | `metric_name`, `category`, `severity` | Model and statistical data drift alerts raised. |
| `drift_metric_value` | Gauge | `metric_name`, `category` | Current calculated statistical drift value (PSI, KS D-stat). |
| `http_requests_total` | Counter | `method`, `endpoint`, `status_code` | Total inbound HTTP requests processed. |
| `http_request_duration_seconds` | Histogram | `method`, `endpoint` | HTTP request latency distribution by normalized endpoint route. |
| `http_errors_total` | Counter | `method`, `endpoint`, `error_class` | Total HTTP errors categorized by `4xx` and `5xx`. |
| `doc_intelligence_app_info` | Gauge | `version`, `environment` | Application version, runtime, and build metadata. |
| `db_health_status` | Gauge | `engine` | Database connectivity state (1.0 = healthy, 0.0 = degraded). |

---

## 4. Cardinality Defenses & Route Normalization

To prevent Prometheus memory exhaustion from high-cardinality labels:
1. **Dynamic Path Sanitization**: `PrometheusMiddleware` normalizes request paths to their FastAPI route templates (e.g. `/api/v1/documents/{id}` instead of `/api/v1/documents/doc_9a8b7c6d`).
2. **Regex Fallbacks**: Any unrecognized UUIDs or sequential numeric IDs are automatically substituted with `{id}` tokens.
3. **Constrained Enum Labels**: Label values for `document_type`, `status`, `stage`, `engine`, `priority`, and `severity` are restricted to predefined static lowercase/uppercase constants.

---

## 5. Security & Isolation of Scrape Endpoints

1. **Scrape Route**: Available at `GET /metrics` and alias `GET /api/v1/metrics`.
2. **Optional Token Authentication**:
   - Controlled via `METRICS_SCRAPE_TOKEN` in `Settings` / `.env`.
   - If set, requests must supply `Authorization: Bearer <token>` or `X-Metrics-Token: <token>`.
   - Unauthorized requests receive `HTTP 401 Unauthorized`.
   - If `METRICS_SCRAPE_TOKEN` is unset or empty, scraping is open to internal VPC / Docker networks.

---

## 6. Health & Readiness Probes

The platform distinguishes liveness and readiness:
- **Liveness Probe (`GET /health`)**:
  - Validates basic application execution and PostgreSQL database connectivity.
  - Updates Prometheus gauge `db_health_status`.
- **Readiness Probe (`GET /ready`)**:
  - Validates full service readiness to accept traffic:
    1. Database connectivity (`database: "connected"`)
    2. Disk storage accessibility (`storage: "writable"`)
    3. Model registry status (`models: "loaded"`)
  - If any subsystem fails, returns `HTTP 503 Service Unavailable` with `status: "not_ready"`.
  - **Zero Credential Exposure**: Passwords, connection strings, secret keys, and credentials are never exposed in health or readiness responses.

---

## 7. Prometheus Configuration & Alerting Rules

### 7.1 Scrape Configuration (`monitoring/prometheus/prometheus.yml`)
- Scrape interval: 15s
- Targets:
  - `backend:8000` (Docker compose internal network)
  - `host.docker.internal:8000` (Docker host network)
  - `localhost:8000` (Local direct development)

### 7.2 Alerting Rules (`monitoring/prometheus/alert.rules.yml`)
| Alert | Condition | Severity | Description |
|:---|:---|:---:|:---|
| `BackendServiceDown` | `up == 0` for 1m | `critical` | FastAPI backend is unreachable. |
| `HighHttpErrorRate` | 5xx error rate > 5% for 2m | `critical` | Elevated HTTP 5xx error rate. |
| `HighHttpLatency` | P95 latency > 2.0s for 5m | `warning` | 95th percentile HTTP request latency exceeds 2 seconds. |
| `ModelDriftDetected` | `sum(drift_alerts_total) > 0` | `warning` | Statistical data or model prediction drift detected. |
| `ExcessiveReviewBacklog` | Pending reviews > 50 for 10m | `warning` | Human-in-the-loop review queue backlog elevated. |
| `HighValidationFailureRate`| Failure rate > 30% for 5m | `warning` | Deterministic validation rule failure spike. |
| `DatabaseConnectionDegraded`| `db_health_status == 0` for 1m | `critical` | Database connectivity lost or degraded. |

---

## 8. Provisioned Grafana Dashboards

Six modular, importable Grafana dashboards are provisioned in `monitoring/grafana/dashboards/` using real PromQL queries:

1. **`application-health.json` (`doc-intel-app-health`)**:
   - Backend uptime, DB connectivity status, inbound request rate.
   - P95 latency, traffic rate by HTTP status code, latency percentiles (P50, P90, P99).
   - 4xx & 5xx error class distribution, top endpoint activity table.
2. **`document-processing.json` (`doc-intel-processing`)**:
   - Total processed documents, failed documents, overall pipeline success rate.
   - P95 end-to-end processing duration, throughput by document type.
   - Processing duration by stage (`ocr`, `validation`, `overall`).
   - Validation runs by outcome, validation rule failures by category and severity.
3. **`ocr-and-extraction.json` (`doc-intel-ocr-extract`)**:
   - Total OCR operations, OCR failure rate gauge, P95 OCR latency.
   - OCR throughput by engine (`paddleocr`, `tesseract`), OCR errors by category.
   - Field extraction operations and field extraction failures by document type.
4. **`review-workload.json` (`doc-intel-review`)**:
   - Total pending review queue items, critical priority count, high priority count.
   - In-review active workload, review queue by document type over time.
   - Workload distribution by priority, live snapshot table of queue items.
5. **`model-inference-and-drift.json` (`doc-intel-model-drift`)**:
   - Total inferences, inference rate (inf/s), P95 inference latency.
   - Total drift alerts, inference calls by model version and status.
   - Model latency percentiles (P50, P90, P99).
   - Current statistical drift metric values (PSI, KS D-stat) with threshold alert markers.
   - Drift alerts breakdown by pillar (`INPUT_DATA_DRIFT`, `PREDICTION_DRIFT`, `OPERATIONAL_FAILURE`).
6. **`overview-master.json` (`doc-intel-overview`)**:
   - Executive master dashboard unifying top-level indicators from health, pipeline throughput, review queue backlog, model inference volume, and active drift alerts.

---

## 9. Verification & Deployment Prerequisites

### 9.1 Test Verification Summary
- **Prometheus Unit & Integration Suite**: 13 / 13 passed in [`backend/tests/test_prometheus_metrics.py`](file:///d:/EnterpriseDocumentPlatform/enterprise-document-intelligence/backend/tests/test_prometheus_metrics.py).
- **End-to-End Verification**: 8 / 8 suites passed in [`backend/tests/verify_phase21_e2e.py`](file:///d:/EnterpriseDocumentPlatform/enterprise-document-intelligence/backend/tests/verify_phase21_e2e.py).
- **Full Backend Regression**: **228 / 228 passed** across all 21 phases (`python -m pytest tests/`).
- **Frontend Build**: **1,605 modules transformed cleanly in 7.81s with 0 errors** (`npm run build`).

### 9.2 Environment Execution Note
- Docker Engine was detected as not currently running on the local Windows host.
- Consequently, static configuration validation, YAML linting, JSON schema parsing, and in-process HTTP simulation tests were executed cleanly.
- To launch live containerized Prometheus and Grafana instances once the Docker Desktop engine is started:
  ```bash
  docker compose up -d prometheus grafana
  ```
- Prometheus UI will be accessible at: `http://localhost:9090`
- Grafana UI will be accessible at: `http://localhost:3001` (Default credentials: `admin` / `admin`)
