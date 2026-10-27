# Enterprise Document Intelligence Platform — Current State Architecture

**Audit Timestamp:** October 2026  
**Repository Root:** `D:\EnterpriseDocumentPlatform\enterprise-document-intelligence`  
**Baseline Environment:** Docker Compose on Windows (Linux Containers) + Local Development Tooling  

---

## 1. Executive Architecture Overview

The **Enterprise Document Intelligence Platform** is a multi-tier document processing and intelligence platform built with **FastAPI (Python 3.10)**, **PostgreSQL 15**, **React 18 / Vite 5 / TypeScript**, **MLflow 2.14.1**, **Prometheus 2.52.0**, and **Grafana 11.0.0**.

It provides OCR extraction, spatial layout parsing, AI classification, deterministic arithmetic validation, PII redaction, human-in-the-loop review, and enterprise search for invoices, contracts, and forms.

```
+----------------------------------------------------------------------------------------------------+
|                                      Enterprise Users / Browsers                                    |
+----------------------------------------------------------------------------------------------------+
                                                  |
                                                  v
                                     [Frontend (React 18 / Vite)]
                                        Port: 3000 (Internal: 80)
                                                  |
                      +---------------------------+---------------------------+
                      |                                                       |
                      v                                                       v
       [API Gateway / Reverse Proxy]                             [Prometheus Scrape: 9090]
                      |                                                       |
                      v                                                       v
        [FastAPI Backend Server] <-------------------------------> [Grafana Dashboards: 3001]
             Port: 8000                                                       
                      |
    +-----------------+-----------------+-----------------+-----------------+
    |                 |                 |                 |                 |
    v                 v                 v                 v                 v
[PostgreSQL 15]  [Storage Volume]   [Model Registry]  [MLflow Server]   [Background Scheduler]
   Port: 5432    /app/storage       /app/models       Port: 5000        DeadlineScheduler
```

---

## 2. Backend Architecture (FastAPI & Services)

### 2.1 Application Entry Point & Middleware
- **Entry File:** `backend/app/main.py`
- **Application Factory:** `create_application()` creates the FastAPI instance with lifecycle manager (`lifespan`).
- **Lifespan Routine:** Initializes background `deadline_scheduler` on startup and terminates gracefully on shutdown; initializes Prometheus `app_info` telemetry.
- **Middleware:**
  - `PrometheusMiddleware` (`backend/app/core/metrics.py`): Tracks low-cardinality HTTP request counts, durations, and 4xx/5xx status code distributions using normalized route templates (`/api/v1/documents/{id}`). Excludes `/health` and `/metrics` from traffic noise.
  - `CORSMiddleware`: Governs allowed origins via `settings.BACKEND_CORS_ORIGINS`.
- **Exception Handlers:**
  - `AppException`: Standardized JSON response `{"error": {"code": ..., "message": ..., "extra": ...}}`.
  - `RequestValidationError`: 422 Unprocessable Entity formatting with Pydantic JSON-safe errors.
  - `Exception`: 500 Internal Server Error catch-all protecting internal stack traces from client exposure.

### 2.2 API Routing Topology
Routes are exposed under `/api/v1` and aliased under `/api` for backward compatibility:
- `GET /health`: Operational health check returning status, database connectivity, engine, latency in ms, environment, and version.
- `GET /ready`: Readiness probe verifying backend and database readiness.
- `GET /metrics` and `GET /api/v1/metrics`: Protected Prometheus exposition scrape endpoint.
- `/api/v1/auth` & `/api/auth`: Login, registration, token refresh, current user profile (`/me`), and user management.
- `/api/v1/documents` & `/api/documents`: Multi-part document upload, retrieval, pagination, OCR status, layout extraction, and classification.
- `/api/v1/reviews` & `/api/reviews`: Human-in-the-loop review queue, item locking, correction submission, and approval audit.
- `/api/v1/documents/{id}/pii` & `/api/documents/{id}/pii`: PII entity detection, masking previews, and synthetic redaction artifact generation.
- `/api/v1/search` & `/api/search`: Multi-faceted structured document search with date, amount, vendor, and entity filters.
- `/api/v1/notifications` & `/api/notifications`: Alert center querying overdue invoices and contract expirations.
- `/api/v1/deadlines` & `/api/deadlines`: Actionable date extraction and reminder tracking.
- `/api/v1/audit-logs` & `/api/audit-logs`: Immutable compliance audit trail.
- `/api/v1/models` & `/api/models`: Model registry catalog, lifecycle state management, and artifact validation.
- `/api/v1/monitoring` & `/api/v1/drift`: Data drift detection (PSI, KS-test) and latency monitoring.
- `/api/v1/retraining` & `/api/retraining`: Controlled model retraining pipeline triggers and promotion gates.

### 2.3 Core Domain Services
| Service | Location | Responsibility |
| :--- | :--- | :--- |
| **OCR Service** | `app/services/ocr/service.py` | Renders PDF pages using `pypdfium2`, invokes Tesseract (`/usr/bin/tesseract`) with PaddleOCR fallback, produces word bounding boxes and consolidated text. |
| **Spatial Layout Analysis** | `app/services/layout/analysis.py` | Spatial clustering, reading order reconstruction, key-value pairing (horizontal, vertical, inline), table detection with inferred column headers. |
| **Document Classification** | `app/services/classification/` | TF-IDF + Logistic Regression model classifying documents into `INVOICE`, `CONTRACT`, `FORM`, or `UNKNOWN`. |
| **Invoice Extraction** | `app/services/extraction/invoice/` | Extracts invoice numbers, dates, payment terms, vendor, customer, line items (with dynamic arithmetic column inference), tax, subtotal, and total amount. |
| **Contract Extraction** | `app/services/extraction/contract/` | Extracts contracting parties, effective/expiration dates, governing law, commercial terms, and key clauses. |
| **Form Extraction** | `app/services/extraction/form/` | Maps form name, numbers, completion status, and structured key-value fields. |
| **Validation Engine** | `app/services/validation/` | Executes decimal-safe arithmetic checks ($Subtotal + Tax = Total$), line item sums, required fields, date chronologies, and cross-field consistency. |
| **PII Service** | `app/services/pii/service.py` | Modular regex and spatial detectors (`EmailDetector`, `PhoneDetector`, `IdDetector`, `FinancialDetector`, `AddressDetector`, `NameDetector`) with bounding box redaction. |
| **Search Service** | `app/services/search/service.py` | Structured field search, text containment, faceted aggregation, and confidence threshold filtering. |
| **Storage Service** | `app/services/storage.py` | Local filesystem storage abstraction handling raw uploads, processed derivatives, and redaction artifacts. |

---

## 3. Database & Persistence Layer

### 3.1 Configuration & Driver
- **Engine:** PostgreSQL 15 (`postgres:15-alpine`).
- **Connection URL:** Configured via `DATABASE_URL` environment variable (`postgresql://postgres:...@postgres:5432/document_intelligence`).
- **ORM:** SQLAlchemy 2.0 with typed `Mapped` attributes and `DeclarativeBase`.
- **Connection Pooling:** `DATABASE_POOL_SIZE=20`, `DATABASE_MAX_OVERFLOW=10`, `DATABASE_POOL_TIMEOUT=30`, `DATABASE_POOL_RECYCLE=1800`.

### 3.2 Schema Architecture & Models
1. **`users`** (`User`): User credentials, role (`ADMIN`, `REVIEWER`, `EMPLOYEE`, `AUDITOR`), active flag, superuser flag.
2. **`documents`** (`Document`): Core document entity storing original filename, storage paths, file hash, status, OCR metadata, and classifications.
3. **`document_ocr_results`** (`DocumentOCRResult`): Granular token bounding boxes, text elements, and per-token confidence scores.
4. **`classifications`** (`Classification`): Document category predictions, model versions, and confidence scores.
5. **`invoice_details`** (`InvoiceDetails`): Extracted invoice metadata, monetary amounts, vendor, customer, terms, and currency.
6. **`invoice_line_items`** (`InvoiceLineItem`): Discrete line items with description, quantity, unit price, line total, and line number.
7. **`contract_details`** (`ContractDetails`): Contract title, parties, dates, values, and signature status.
8. **`contract_clauses`** (`ContractClause`): Extracted clauses by type with classification confidence.
9. **`form_details`** & **`form_fields`** (`FormDetails`, `FormField`): Structured form fields and completion indicators.
10. **`extracted_fields`** (`ExtractedField`): Normalized field-level provenance with bounding boxes and reviewer corrections.
11. **`validation_runs`** & **`validation_results`** (`ValidationRun`, `ValidationResult`): Deterministic validation rule outputs and severity classifications.
12. **`review_queue`** & **`review_corrections`** (`ReviewQueue`, `ReviewCorrection`): Document review lifecycle, locking, and human corrections.
13. **`pii_detections`** (`PIIDetection`): Detected PII items with spatial coordinates, entity types, and masking status.
14. **`notifications`** (`Notification`): Actionable system notifications and alert acknowledgements.
15. **`audit_logs`** (`AuditLog`): Immutable audit trail recording user, action, entity, timestamp, and client IP.
16. **`ml_models`** & **`model_versions`** (`MLModel`, `ModelVersion`): Catalog of registered ML models, active production versions, and evaluation metrics.
17. **`drift_metrics`** & **`drift_alerts`** (`DriftMetric`, `DriftAlert`): Data drift tracking (PSI, KS-test) and threshold alerts.
18. **`retraining_runs`** (`RetrainingRun`): Historical tracking of retraining runs, candidate performance, and promotion gates.

### 3.3 Startup Seeding & Idempotency
- **Mechanism:** `backend/entrypoint.sh` executes `python -m app.database.init_db` prior to launching `uvicorn`.
- `init_db()` calls `wait_for_db()`, `Base.metadata.create_all(bind=engine)`, and `seed_initial_data()`.
- **Admin Seeding:** Synchronizes credentials from `ADMIN_EMAIL`, `ADMIN_USERNAME`, and `ADMIN_PASSWORD` idempotently without creating duplicates.
- **Model Registry Seeding:** Registers default baseline models (`document-classifier-tfidf-lr`, `invoice-extractor-rules-v1`, `layout-parser-spatial-v1`) if not present.

---

## 4. Frontend Architecture (React 18 / Vite / TypeScript)

### 4.1 Technology Stack
- **Framework:** React 18.3.1 with TypeScript 5.4.5 and Vite 5.2.13.
- **Styling:** Tailwind CSS 3.4.4 with PostCSS and Lucide Icons.
- **Routing:** React Router v6.23.1 with layout wrapper and route guards.
- **HTTP Client:** Centralized Axios instance (`src/services/api.ts`) with request interceptors injecting JWT bearer tokens and response interceptors handling 401 redirects.

### 4.2 Views & Components
The application implements 17 enterprise views:
- `/login` & `/register`: Authentication and session initialization.
- `/dashboard`: Operational document processing metrics and throughput.
- `/documents`: Document catalog with filtering and search.
- `/documents/upload`: Drag-and-drop document upload interface (validated up to 25MB).
- `/documents/:id`: Side-by-side verification interface (document scan preview on left; extracted fields, confidence scores, validation flags, PII masking, and reviewer inputs on right).
- `/reviews`: Human-in-the-Loop review queue.
- `/contracts`: Dedicated contract intelligence tracking.
- `/search`: Multi-faceted structured document search.
- `/notifications`: Overdue invoices and contract expiration alerts.
- `/monitoring`: Observability dashboard for Prometheus metrics and system health.
- `/drift`: Feature drift monitoring (PSI and KS statistics).
- `/models`: Model registry catalog and benchmark scores.
- `/retraining`: Retraining visualizer and candidate promotion workflow.
- `/audit-logs`: Immutable compliance audit trail.
- `/users`: Role-based user administration.
- `/settings`: Diagnostics and profile configuration.

### 4.3 Production Build
- Command: `npm run build` (`tsc && vite build`).
- Output: `dist/index.html`, `dist/assets/index-*.css`, `dist/assets/index-*.js`.
- Clean compilation: Zero TypeScript errors.

---

## 5. Docker Topology & Infrastructure

### 5.1 Service Inventory
| Service Name | Container Name | Image | Port Mapping | Health Check |
| :--- | :--- | :--- | :--- | :--- |
| **`postgres`** | `doc_intelligence_postgres` | `postgres:15-alpine` | `5432:5432` | `pg_isready` (every 5s) |
| **`backend`** | `doc_intelligence_backend` | `enterprise-document-intelligence-backend` | `8000:8000` | `curl -f http://localhost:8000/health` (every 10s) |
| **`frontend`** | `doc_intelligence_frontend` | `enterprise-document-intelligence-frontend` | `3000:80` | `wget -q --spider http://127.0.0.1:80/` (every 15s) |
| **`mlflow`** | `doc_intelligence_mlflow` | `ghcr.io/mlflow/mlflow:v2.14.1` | `5000:5000` | `urllib.request http://localhost:5000/` (every 15s) |
| **`prometheus`** | `doc_intelligence_prometheus` | `prom/prometheus:v2.52.0` | `9090:9090` | `wget -q --spider http://localhost:9090/-/healthy` (every 15s) |
| **`grafana`** | `doc_intelligence_grafana` | `grafana/grafana:11.0.0` | `3001:3000` | `wget -q --spider http://localhost:3000/api/health` (every 15s) |

### 5.2 Network
- Dedicated bridge network: `doc_intelligence_net`.
- Services communicate strictly via internal DNS names (`postgres`, `backend`, `mlflow`, `prometheus`, `grafana`), never `localhost`.

### 5.3 Persistent Volumes & Bind Mounts
- **Named Volumes:**
  - `postgres_data` -> `/var/lib/postgresql/data` in `postgres`
  - `doc_storage` -> `/app/storage` in `backend`
  - `model_artifacts` -> `/app/models` in `backend`
  - `mlflow_data` -> `/mlflow` in `mlflow`
  - `prometheus_data` -> `/prometheus` in `prometheus`
  - `grafana_data` -> `/var/lib/grafana` in `grafana`
- **Bind Mounts:**
  - `./monitoring/prometheus/prometheus.yml` -> `/etc/prometheus/prometheus.yml:ro`
  - `./monitoring/prometheus/alert.rules.yml` -> `/etc/prometheus/alert.rules.yml:ro`
  - `./monitoring/grafana/provisioning` -> `/etc/grafana/provisioning:ro`
  - `./monitoring/grafana/dashboards` -> `/var/lib/grafana/dashboards:ro`

---

## 6. Test Suite & Verification Baseline

| Test Suite File | Domain Covered | Tests Count | Status |
| :--- | :--- | :---: | :---: |
| `test_phase0_baseline_regression.py` | Unified Phase 0 Feature Regression Suite | 9 | ✅ 9/9 Passed |
| `test_invoice_extraction.py` | Invoice Parsing, Multi-Layout & Dynamic Table Columns | 15 | ✅ 15/15 Passed |
| `test_contract_extraction.py` | Contract Intelligence, Metadata & Clauses | 16 | ✅ 16/16 Passed |
| `test_form_extraction.py` | Form Field Extraction & Spatial Key-Values | 12 | ✅ 12/12 Passed |
| `test_validation.py` | Deterministic Decimal-Safe Arithmetic Rules | 13 | ✅ 13/13 Passed |
| `test_pii.py` | PII Detectors (Email, Phone, ID, Address) & Redaction | 13 | ✅ 13/13 Passed |
| `test_auth.py` | JWT Token Generation, Expiry & RBAC Permissions | 14 | ✅ 14/14 Passed |
| `test_documents.py` | Upload Validation, MIME Detection, Storage & Listing | 12 | ✅ 12/12 Passed |
| `test_ocr.py` | OCR Engines, Fallbacks & Bounding Box Extraction | 11 | ✅ 11/11 Passed |
| `test_layout.py` | Spatial Analysis, Zoning & Table Region Builders | 13 | ✅ 13/13 Passed |
| `test_classification.py` | AI Classifier Inference & Confidence Scoring | 14 | ✅ 14/14 Passed |
| `test_model_registry.py` | MLflow Integration, Version Catalogs & Artifact Validation | 15 | ✅ 15/15 Passed |
| `test_drift_monitoring.py` | Feature Drift Detection (PSI, KS-Test) & Alerting | 12 | ✅ 12/12 Passed |
| `test_prometheus_metrics.py` | Scrape Endpoints, Low-Cardinality Metrics & Health | 11 | ✅ 11/11 Passed |
| `test_retraining.py` | Controlled Retraining Pipeline & Candidate Promotion | 11 | ✅ 11/11 Passed |
| `test_reviews.py` | Human Review Queue Locking, Corrections & State Machine | 14 | ✅ 14/14 Passed |
| `test_deadlines.py` | Chronology Parsing, Overdue Detection & Alerts | 13 | ✅ 13/13 Passed |
| `test_search.py` | Multi-Faceted Structured Search & Query Filters | 14 | ✅ 14/14 Passed |
| `test_audit.py` | Immutable Compliance Logs & Traceability | 11 | ✅ 11/11 Passed |
| `test_dataset_versioning.py` | DVC Manifests, Split Leakage & Data Integrity | 7 | ✅ 7/7 Passed |
| `test_e2e_integration_phase24.py` | Multi-Stage End-to-End Enterprise Workflows (1–8) | 8 | ✅ 8/8 Passed |
| `test_health.py`, `test_config.py`, `test_schemas.py`, `test_models.py` | Core Configuration, Database Models & Schema Validation | 13 | ✅ 13/13 Passed |
| **Total Test Suite** | **Full Application Regression Baseline** | **257** | **✅ 257/257 Passed (100%)** |
