# Enterprise Document Intelligence Platform — Architecture Reference

## 1. Executive Architectural Overview

The **Enterprise Document Intelligence Platform** is engineered as a modular, decoupled, cloud-native document processing and MLOps system. It ingests unstructured enterprise documents (PDFs, TIFFs, JPG, PNG), performs OCR and spatial layout analysis, classifies documents via ML models, extracts structured field hierarchies, executes deterministic business validation rules, routes edge-cases to human reviewers, protects PII through non-destructive redactions, tracks contract/invoice deadlines, monitors data drift, and provides governed automated retraining workflows.

```mermaid
graph TD
    subgraph Ingress & Presentation
        Client([Web Browser / Client]) -->|HTTP :3000| Nginx[Frontend Nginx Proxy]
        Nginx -->|Static UI Bundle| SPA[React 18 + Vite SPA]
        Nginx -->|Reverse Proxy /api/, /health, /metrics| FastAPI[FastAPI Backend :8000]
    end

    subgraph Backend Core Services
        FastAPI --> AuthSvc[Authentication & RBAC Service]
        FastAPI --> StorageSvc[File & Storage Service]
        FastAPI --> OCRSvc[OCR Pipeline: Tesseract / Paddle]
        FastAPI --> ClassSvc[Document Classification: TF-IDF + LR]
        FastAPI --> LayoutSvc[Spatial Layout Analysis Engine]
        FastAPI --> ExtractSvc[Extraction Engines: Invoice / Contract / Form]
        FastAPI --> ValidSvc[Deterministic Validation Engine]
        FastAPI --> ReviewSvc[Human-in-the-Loop Review Queue]
        FastAPI --> PIISvc[PII Detection & Redaction Service]
        FastAPI --> SearchSvc[Faceted & Full-Text Search Engine]
        FastAPI --> DeadlineSvc[Deadline Tracking & Notification Engine]
        FastAPI --> AuditSvc[Immutable Audit Logging Service]
        FastAPI --> RetrainSvc[Controlled Retraining Pipeline]
    end

    subgraph Data & Storage Persistence
        FastAPI --> Postgres[(PostgreSQL 15 Relational DB)]
        StorageSvc --> DocStorage[(Named Volume: doc_storage)]
        ClassSvc --> ModelStore[(Named Volume: model_artifacts)]
    end

    subgraph MLOps & Observability
        RetrainSvc --> DVC[DVC Dataset Versioning]
        RetrainSvc --> MLflow[MLflow Tracking Server :5000]
        ClassSvc --> MLflow
        FastAPI -->|/metrics| Prometheus[Prometheus Monitoring :9090]
        Prometheus --> Grafana[Grafana Dashboards :3001]
    end
```

---

## 2. Component Architecture

### A. Frontend Layer (`frontend/`)
- **Technology Stack**: React 18, TypeScript, Vite 5, Tailwind CSS, Lucide Icons, Recharts.
- **State & Networking**:
  - `AuthContext.tsx`: Manages authentication state, user roles, and bearer token storage.
  - `api.ts`: Central Axios client with bearer token injection and 401 automatic redirect handling.
  - Single Page Application (SPA) with React Router v6.
- **Role-Gated Views**:
  - Unauthenticated: `/login`, `/register`.
  - Employee: `/dashboard`, `/documents`, `/documents/upload`, `/contracts`, `/search`, `/deadlines`, `/notifications`.
  - Reviewer: `/reviews`, `/reviews/:id`.
  - Auditor: `/audit-logs`, `/monitoring`, `/drift`.
  - Administrator: `/models`, `/models/retraining`, `/retraining`, `/users`, `/settings`.

### B. API & Backend Application (`backend/app/`)
- **Framework**: FastAPI (Python 3.10) with asynchronous lifespan routines and structured exception handlers.
- **Authentication**: JWT access tokens signed with `HS256`, 480-minute expiry, and `bcrypt` 12-round password hashing.
- **RBAC Engine**: Enforces role hierarchy (`ADMIN`, `REVIEWER`, `EMPLOYEE`, `AUDITOR`) and granular `Permission` scopes across endpoints.
- **Row-Level Scoping**: Non-admin employees are strictly scoped to their own uploaded documents (`Document.uploader_id == user.id`).
- **Scheduled Background Services**: `DeadlineScheduler` (APScheduler/threading) periodically sweeps approaching invoice due dates and contract notice periods without emitting duplicate notifications.

### C. Storage & File System
- **Directories & Volumes**:
  - `/app/storage/uploads`: Ingested original files stored with UUID-prefixed safe filenames (`doc_{uuid}_{safe_name}`).
  - `/app/storage/processed`: Rendered pages, OCR intermediate representations, and separate redacted artifacts.
  - `/app/models/registry`: Serialized model weights, TF-IDF vectorizers, and configuration metadata.
- **Immutability Guarantee**: Original uploaded documents are strictly preserved; visual redactions generate distinct separate artifacts.

### D. Relational Database Schema (`PostgreSQL 15`)
The data model uses SQLAlchemy ORM with foreign key cascades:
- `users`: User credentials, roles, status, and audit timestamps.
- `documents`: Master document metadata, SHA-256 hashes, status enum, and uploader foreign key.
- `classifications`: Document classification predictions, confidence scores, model versions, and reviewer overrides.
- `invoice_details` & `invoice_line_items`: Structured invoice header fields, tax, totals, due dates, and line item grids.
- `contract_details` & `contract_clauses`: Contract metadata, parties, effective/expiry dates, governing law, and extracted clause text.
- `form_details` & `form_fields`: Key-value form fields, applicant info, checkboxes, and completeness analysis.
- `validation_runs` & `validation_results`: Deterministic validation rules, severity levels, error messages, and pass/fail statuses.
- `review_queues` & `review_corrections`: Human review queue items, reviewer assignments, before/after corrections, and audit notes.
- `pii_detections`: Identified PII entities, bounding box coordinates, mask previews, and redaction verification states.
- `notifications`: User notifications, categories, read flags, and document references.
- `models`, `model_versions`, `experiments`: MLflow model registry records, lifecycle states (`CANDIDATE`, `ACTIVE`, `ARCHIVED`), and metric snapshots.
- `retraining_jobs`: Retraining run metadata, hyperparameters, baseline comparisons, confusion matrices, and approval audit trails.
- `audit_logs`: Immutable security and compliance event records.

---

## 3. Data Processing & Pipeline Lifecycle

```mermaid
sequenceDiagram
    autonumber
    actor User as Client / User
    participant API as FastAPI Backend
    participant DB as PostgreSQL
    participant OCR as OCR & Layout Engine
    participant ML as ML Classifier
    participant Ext as Extraction & Validation
    participant Rev as Review Queue

    User->>API: POST /api/v1/documents/upload (Multipart PDF/Image)
    API->>API: Magic byte check, sanitize filename, SHA-256 hash
    API->>DB: Insert Document (status: UPLOADED)
    API-->>User: HTTP 201 Created (document_id)

    API->>OCR: Trigger OCR & Layout Analysis
    OCR-->>API: Raw text, word boxes, layout structure
    API->>DB: Update Document (status: OCR_COMPLETED)

    API->>ML: Classify Document Text
    ML-->>API: Predicted type (INVOICE, CONTRACT, FORM) + confidence
    API->>DB: Insert Classification record

    API->>Ext: Extract Fields & Execute Validation Rules
    Ext-->>API: Extracted structured hierarchy + Validation outcomes
    API->>DB: Insert Extraction & ValidationResult records

    alt Validation Failed OR Low Confidence
        API->>DB: Set Document status: REVIEW_REQUIRED
        API->>Rev: Enqueue in ReviewQueue (status: PENDING)
    else High Confidence & Passed Validation
        API->>DB: Set Document status: PROCESSED
    end
```

---

## 4. MLOps, Drift & Observability Architecture

1. **DVC (Data Version Control)**:
   - Version-controls synthetic datasets (`data/raw`, `data/interim`, `data/processed`).
   - Ensures reproducibility of training, validation, and test splits without committing raw document data to Git.
2. **MLflow Model Registry**:
   - Tracks retraining runs, hyperparameters, metrics (validation/test accuracy, Macro F1, confusion matrices).
   - Enforces explicit governance states (`CANDIDATE`, `ACTIVE`, `ARCHIVED`).
   - Non-auto-deploy policy: Candidate models require explicit Admin approval before promotion.
3. **Drift Monitoring**:
   - Evaluates real-time inference distributions using Population Stability Index (PSI) and Kolmogorov-Smirnov (KS) tests.
   - Enforces minimum sample size gates ($N \ge 30$) before reporting statistical drift conclusions.
4. **Prometheus & Grafana Observability**:
   - Backend exposes standard `/metrics` endpoint instrumented via Prometheus client.
   - High-cardinality labels (passwords, tokens, document IDs) are strictly filtered.
   - Grafana automatically provisions Prometheus datasources and operational dashboards.
