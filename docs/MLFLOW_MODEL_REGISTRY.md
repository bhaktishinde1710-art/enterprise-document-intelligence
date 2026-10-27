# MLflow Experiment Tracking & Model Registry Governance

## 1. Executive Summary

This document specifies the architecture, governance policies, API contracts, and operational procedures for **Phase 19: MLflow & Model Registry** on the Enterprise Document Intelligence Platform.

Model management integrates **MLflow (v3.14.0)** for experiment tracking and artifact lineage with a database-backed **Model Registry** enforcing strict lifecycle stage transitions, automated pre-flight artifact validation, zero-downtime dynamic inference reloads, immutable audit compliance logging, and role-based access control (RBAC).

---

## 2. Architectural Overview

```
                                  +------------------------------------+
                                  |     MLflow Experiment Tracking     |
                                  |  (SQLite: storage/mlflow/mlflow.db |
                                  |   or configured Remote Server)     |
                                  +-----------------+------------------+
                                                    |
                                                    v
+------------------------+      Train Run     +--------------------------------+
| DVC Dataset Lineage    | =================> | Candidate Model Registration   |
| (v1.0.0-synthetic-base)|                    | (CANDIDATE, is_active=False)   |
+------------------------+                    +----------------+---------------+
                                                               |
                                            Pre-flight Check   | (Required)
                                            + Admin Approval   v
+------------------------+  Promote/Rollback  +--------------------------------+
| Active Inference Engine| <================= | Model Registry Governance Gate |
| (MLClassifierEngine)   |   Dynamic Reload   | (ACTIVE, APPROVED, ARCHIVED)   |
+------------------------+                    +----------------+---------------+
                                                               |
                                              Audit Trail      v
                                              +--------------------------------+
                                              | Immutable Audit Logging        |
                                              | (MODEL_OPERATION / ML_MODEL)   |
                                              +--------------------------------+
```

### 2.1 Dual-Store Persistence Architecture
1. **MLflow Tracking Backend**:
   - Configured via environment variable `MLFLOW_TRACKING_URI`.
   - Local fallback automatically resolves to a SQLite database: `sqlite:///{PROJECT_ROOT}/storage/mlflow/mlflow.db`.
   - *Rationale*: MLflow's native Model Registry requires a database-backed store (SQLAlchemy URI) rather than file-based directory storage (`file:///`). Local SQLite enables complete Model Registry capabilities in air-gapped or developer environments without requiring an external server daemon.
2. **Relational Model Catalog**:
   - The platform database persists relational entities (`models`, `model_versions`, `experiments`) for instant indexed querying, foreign-key relationships to documents and audits, and unified RBAC enforcement.
3. **Artifact Directory Conventions**:
   - Base model artifacts: `models/registry/classifier/v1.0.0/`
   - Active serving mirror: `models/registry/classifier/active/`
   - MLflow artifact store: `storage/mlflow/artifacts/`
   - `.gitignore` prevents model binary artifacts from leaking into Git version control.

---

## 3. Model Lifecycle State Machine

Each model version transitions through distinct, formally governed states:

| Lifecycle State | Description | Serving Status | Allowed Operations |
|:---|:---|:---|:---|
| `CANDIDATE` | Newly trained model or fine-tuning run. Evaluated against validation splits. | Inactive (`is_production=False`) | `APPROVE`, `PROMOTE_ACTIVE`, `ARCHIVE` |
| `APPROVED` | Verified by ML engineers or reviewers; benchmark metrics confirmed acceptable. | Inactive (`is_production=False`) | `PROMOTE_ACTIVE`, `ARCHIVE` |
| `ACTIVE` | Currently deployed in production inference serving. | Active (`is_production=True`) | None (cannot be archived or re-promoted) |
| `ARCHIVED` | Deprecated, superseded, or retired version. Preserved for audit reproducibility. | Inactive (`is_production=False`) | `ROLLBACK` (Re-activate) |

### 3.1 Strict Deployment Gate Policy
- **No Auto-Deployment**: Training completion **never** deploys a candidate model to production automatically, regardless of evaluation scores.
- **Admin Authorization Required**: State transitions (`APPROVE`, `PROMOTE_ACTIVE`, `ROLLBACK`, `ARCHIVE`) strictly require `ADMIN` role authentication.
- **Mandatory Pre-Flight Validation**: A model version cannot be promoted to `ACTIVE` unless all pre-flight artifact validation checks pass.

---

## 4. Pre-Flight Artifact Validation Engine

Before any model version is activated for live inference, the validation engine (`model_registry_service.validate_model_artifacts`) executes an automated inspection:

```python
result = model_registry_service.validate_model_artifacts(model_directory)
```

### Automated Validation Checks
1. **Artifact Files Integrity**:
   - Verifies existence and non-zero byte size of `model.joblib` and `vectorizer.joblib`.
2. **Metadata Schema Validation**:
   - Parses `metadata.json` and ensures `model_name`, `model_version`, and `classes` fields are present.
3. **Joblib Deserialization**:
   - Tests unpickling and object instantiation under current Python and library runtime.
4. **Interface Compatibility**:
   - Verifies the classifier exposes required inference methods: `.predict()` and `.predict_proba()`.
5. **Output Class Coverage**:
   - Confirms the model predicts the mandatory platform document classes: `{"INVOICE", "CONTRACT", "FORM"}`.
6. **Inference Smoke Test**:
   - Executes a test prediction against standard synthetic document text to measure execution latency and verify probability distributions sum to 1.0.

---

## 5. Dynamic Inference Serving & Zero-Downtime Rollback

### 5.1 Preservation of Phase 7 Classifier Interface
The runtime classifier engine (`app.services.classification.inference.MLClassifierEngine`) maintains 100% backwards compatibility with the Phase 7 singleton pattern and prediction contract:

```python
engine = MLClassifierEngine.get_instance()
result = engine.predict(cleaned_text, confidence_threshold=0.85)
```

### 5.2 Dynamic Reload Without Service Downtime
When a model version is promoted to `ACTIVE` or rolled back:
1. Target artifacts (`model.joblib`, `vectorizer.joblib`, `metadata.json`) are copied atomically into `models/registry/classifier/active/`.
2. `engine.reload(active_dir)` is invoked in-process.
3. Deserialized objects are swapped atomically in memory without restarting FastAPI or interrupting concurrent inference requests.

### 5.3 One-Click Rollback
In the event of runtime anomalies or domain drift:
1. An administrator can trigger a rollback to any previous version (e.g., `v1.0.0`).
2. The current active model is automatically demoted to `APPROVED`.
3. The target version is promoted to `ACTIVE`.
4. An immutable audit log entry is recorded with action `MODEL_OPERATION` and operation `MODEL_ROLLBACK`.

---

## 6. Synthetic Dataset Baseline Evaluation Disclaimer

> [!WARNING]
> **Synthetic Baseline Evaluation Notice**:
> The baseline classifier (`document-classifier-tfidf-lr:v1.0.0`) was trained and evaluated on a synthetic dataset (**360 samples, v1.0.0-synthetic-base**).
> 
> **Known Limitations**:
> 1. The dataset lacks real-world scanned document degradation, camera skew, sensor noise, compression artifacts, and human handwriting.
> 2. Evaluation metrics ($F_1 = 98.3\%$, Accuracy $= 98.3\%$) reflect structured synthetic distributions and will not translate identically to noisy enterprise production environments.
> 3. Models must undergo benchmarking against vetted, diverse, and licensed real-world enterprise documents before being authorized for unassisted mission-critical workflows.

### Missing Metrics Integrity
Per platform governance policy, performance metrics are **never fabricated or assumed**. When a model version lacks empirical evaluation data:
- Backend returns `metrics: null` and `metrics_available: false`.
- Frontend displays an explicit `"Metrics Unavailable"` indicator.

---

## 7. REST API Reference

All endpoints are mounted under `/api/v1/models` (with `/api/models` provided as a backwards-compatible alias).

| Method | Endpoint | Access Role | Description |
|:---|:---|:---|:---|
| `GET` | `/api/v1/models` | Authenticated | List all registered model architectures, active versions, and evaluation summaries. |
| `GET` | `/api/v1/models/{name}/versions` | Authenticated | List all versions, lifecycle states, and parameters for a specific model. |
| `GET` | `/api/v1/models/{name}/versions/{tag}` | Authenticated | Retrieve full metadata and metrics for a specific version. |
| `POST` | `/api/v1/models/{name}/versions/{tag}/validate` | Authenticated | Trigger on-demand pre-flight artifact validation checks. |
| `POST` | `/api/v1/models/{name}/versions/{tag}/promote` | `ADMIN` Only | Promote model lifecycle state (`APPROVED` or `ACTIVE`). Requires reason. |
| `POST` | `/api/v1/models/{name}/versions/{tag}/rollback` | `ADMIN` Only | Roll back active deployment to specified version. |
| `POST` | `/api/v1/models/{name}/versions/{tag}/archive` | `ADMIN` Only | Archive a non-active version. |
| `POST` | `/api/v1/models/train` | `ADMIN` Only | Train a candidate model, log MLflow run, and register as `CANDIDATE`. |

---

## 8. Compliance & Audit Logging

Every governance operation generates an immutable audit event in the `audit_logs` table:

```json
{
  "user_id": 1,
  "actor_username": "admin_user",
  "action": "MODEL_OPERATION",
  "resource_type": "ML_MODEL",
  "resource_id": "document-classifier-tfidf-lr:v1.0.0",
  "outcome": "SUCCESS",
  "details": {
    "operation": "MODEL_PROMOTED",
    "model_name": "document-classifier-tfidf-lr",
    "promoted_version": "v1.0.0",
    "previous_active_version": null,
    "target_state": "ACTIVE",
    "reason": "Production baseline initialization",
    "validation_latency_ms": 33.34
  },
  "timestamp": "2026-10-14T08:52:30Z"
}
```

Database-level event hooks (`@event.listens_for(AuditLog, "before_update")` and `"before_delete"`) ensure audit records cannot be mutated or purged by application users.

---

## 9. Verification & Testing

The implementation is verified through:
1. **Unit & Integration Suite**: [`backend/tests/test_model_registry.py`](file:///d:/EnterpriseDocumentPlatform/enterprise-document-intelligence/backend/tests/test_model_registry.py)
   - 16 automated tests covering seeding, validation passes/failures, promotion gates, rollback, archiving, missing metrics safety, and RBAC 403 enforcement.
2. **End-to-End Suite**: [`backend/tests/verify_phase19_e2e.py`](file:///d:/EnterpriseDocumentPlatform/enterprise-document-intelligence/backend/tests/verify_phase19_e2e.py)
   - 12 comprehensive steps covering client connection, experiment tracking, validation, candidate training, promotion, dynamic reload, rollback, and audit logging.
3. **Frontend Production Build**: `npm run build`
   - Full TypeScript type-checking and bundling verified with Vite.
