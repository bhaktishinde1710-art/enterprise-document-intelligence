# Controlled Automated Model Retraining Pipeline

## Executive Overview
The **Controlled Automated Model Retraining Pipeline** enables reproducible, continuous fine-tuning of the enterprise document classification model (`document-classifier-tfidf-lr`) using authorized human-reviewed corrections and versioned DVC datasets (`v1.0.0-synthetic-base`).

To ensure strict enterprise compliance and production stability, the retraining pipeline enforces a **Strict Non-Auto-Deploy Policy**: candidate models are never automatically activated into production. Instead, every candidate undergoes rigorous pre-training validation, baseline benchmarking, and MLflow telemetry logging, and must pass through an explicit human administrator governance gate before promotion.

---

## 1. Controlled Retraining Lifecycle Architecture

```mermaid
flowchart TD
    subgraph Data Governance
        RC["Approved Review Corrections\n(is_training_candidate=True)"] --> SENS_FILTER{"Sensitive & PII Filter\n(Exclude unverified PII & sensitive fields)"}
        DVC["Versioned DVC Dataset\n(v1.0.0-synthetic-base)"] --> SENS_FILTER
    end

    subgraph Phase 1: Pre-Training Validation
        SENS_FILTER --> VAL["Schema, Label & Leakage Checks"]
        VAL --> CHECK{"Checks Passed?\n(N >= 30, Class >= 5)"}
        CHECK -- No --> FAIL["Job Status: FAILED\nRecord Data Limitation"]
    end

    subgraph Phase 2: Training & MLflow Tracking
        CHECK -- Yes --> TRAIN["Train Candidate Model\n(TF-IDF + Logistic Regression)"]
        TRAIN --> MLFLOW["Log Run, Params & Artifacts to MLflow"]
    end

    subgraph Phase 3: Evaluation & Baseline Benchmark
        MLFLOW --> EVAL["Evaluate Candidate vs Baseline\non Identical test.jsonl"]
        EVAL --> CM["Compute Confusion Matrix\n& Per-Class Precision, Recall, F1"]
        CM --> CRIT{"Acceptance Criteria\n(Delta F1 >= -0.02, Per-class >= 0.80)"}
        CRIT -- Pass --> MEETS["Acceptance: MEETS_CRITERIA"]
        CRIT -- Fail --> INFERIOR["Acceptance: INFERIOR_CANDIDATE"]
    end

    subgraph Phase 4: Candidate Registration (Non-Auto-Deploy)
        MEETS --> REG["Register ModelVersion\n(approval_status: CANDIDATE, is_production: False)"]
        INFERIOR --> REG
    end

    subgraph Phase 5: Human Governance Gate
        REG --> GOV{"Admin Review"}
        GOV -- Reject --> REJ["Status: REJECTED\nArchive Model Version\nAudit Log Recorded"]
        GOV -- Approve --> APP["Status: APPROVED\nPromote to ACTIVE\nHot-Reload Inference Engine\nAudit Log Recorded"]
    end

    subgraph Phase 6: Rollback Support
        APP --> ROLL["Admin Rollback API\nRevert to Previous Approved Model\nAudit Log Recorded"]
    end
```

---

## 2. Pre-Training Data Validation & Limitations Reporting

Prior to initiating model fitting, the pipeline executes automated validation gates on the training, validation, and test datasets:

| Check Name | Target Criteria | Failure Action |
| :--- | :--- | :--- |
| **Schema Integrity** | All samples must contain non-empty `text` and `label` strings. | Fails validation; training aborted. |
| **Taxonomy Verification** | Labels must strictly belong to supported classes (`INVOICE`, `CONTRACT`, `FORM`). | Fails validation; unauthorized labels rejected. |
| **Cross-Split Leakage** | Hashes of samples in `test.jsonl` and `val.jsonl` must never appear in `train.jsonl`. | Fails validation to preserve generalization validity. |
| **Duplicate Detection** | Exact duplicate document texts within the training set are flagged and logged. | Logged in validation report. |
| **Sample Size & Balance** | Requires total $N \ge 30$ training samples and minimum $\ge 5$ samples per class. | Fails validation with explicit limitation report. Success is never fabricated. |

---

## 3. Human Review Corrections Ingestion & Sensitive Data Protection

The pipeline incorporates high-value human annotations generated during document review workflows:

1. **Eligibility Criteria**:
   - `ReviewQueue.status == ReviewStatus.APPROVED`
   - `ReviewCorrection.is_training_candidate == True`
2. **Sensitive & PII Protection**:
   - Documents with unverified PII (`doc.has_pii == True and not doc.redaction_verified`) are automatically excluded.
   - High-risk sensitive field names (`password`, `ssn`, `bank_account`, `account_number`, `credit_card`, `token`, `secret`) are stripped from training candidates.
3. **Format Normalization**:
   - Classification corrections (e.g. `document_type`) are uppercase-normalized and mapped to the standard class taxonomy.
   - Corrections are deduplicated against existing DVC training samples using SHA-256 text fingerprints.

---

## 4. Objective Evaluation & Documented Acceptance Criteria

Every retrained candidate is benchmarked on the identical evaluation set (`data/processed/classification/test.jsonl`) against the currently approved active production model.

### Acceptance Criteria Checklist:
1. **Validation Checks Passed**: All pre-flight schema, taxonomy, leakage, and adequacy checks passed.
2. **Macro F1 Regression Tolerance**: $\Delta \text{Macro F1} \ge -0.02$ (candidate cannot regress more than 2% relative to the baseline).
3. **Per-Class F1 Floor**: Candidate $F_1 \ge 0.80$ across all document types (`INVOICE`, `CONTRACT`, `FORM`).
4. **Overall Macro F1 Floor**: Candidate test Macro $F_1 \ge 0.85$.

Candidates meeting all criteria are marked `MEETS_CRITERIA`; candidates failing any criteria are marked `INFERIOR_CANDIDATE`.

---

## 5. Strict Non-Auto-Deploy Governance Policy

Under no circumstances is a newly trained model bundle automatically promoted to active serving:
- The candidate model is registered in the database table `model_versions` with:
  - `approval_status = "CANDIDATE"`
  - `is_production = False`
- Model artifacts are stored in an isolated candidate directory: `models/registry/classifier/<version_tag>/`.
- Active production traffic continues to serve the existing approved model until explicit administrator promotion.

### Human Governance Gates:
- **Approval (`POST /api/v1/retraining/jobs/{job_id}/approve`)**:
  - Restrict to `ADMIN` role.
  - Promotes candidate version to `ACTIVE`.
  - Demotes previous active version to `APPROVED`.
  - Synchronizes active storage (`models/registry/classifier/active`).
  - Hot-reloads runtime inference engine (`MLClassifierEngine.get_instance().reload()`).
  - Emits audit log entry (`MODEL_PROMOTED`).
- **Rejection (`POST /api/v1/retraining/jobs/{job_id}/reject`)**:
  - Restrict to `ADMIN` role.
  - Updates job status to `REJECTED`.
  - Sets candidate version `approval_status = "ARCHIVED"` in model registry.
  - Emits audit log entry (`CANDIDATE_REJECTED`).
- **Rollback (`POST /api/v1/retraining/rollback`)**:
  - Restrict to `ADMIN` role.
  - Rolls back active serving to the designated target or previous approved version.
  - Emits audit log entry (`MODEL_ROLLBACK`).

---

## 6. Concurrency Locking & Timeout Handling

- The singleton `RetrainingManager` enforces an in-process thread lock (`threading.Lock`) combined with active database status checks.
- If a retraining job is already running (`PENDING`, `DATA_VALIDATION`, `TRAINING`, `EVALUATING`, `CANDIDATE_REGISTRATION`), any subsequent trigger request is rejected immediately with **409 Conflict**:
  ```json
  {
    "detail": "Retraining job 'retrain-xxxxxxxx' is currently executing. Concurrent runs are rejected."
  }
  ```

---

## 7. REST API Reference

| Endpoint | Method | Role | Description |
| :--- | :--- | :--- | :--- |
| `/api/v1/retraining/trigger` | `POST` | `ADMIN` | Trigger retraining pipeline (supports `?sync=true` for testing). |
| `/api/v1/retraining/jobs` | `GET` | Authenticated | List all retraining jobs with pagination and status filter. |
| `/api/v1/retraining/jobs/{job_id}` | `GET` | Authenticated | Retrieve job details, validation report, metrics, and comparisons. |
| `/api/v1/retraining/corrections-summary` | `GET` | Authenticated | Summary of approved human corrections vs excluded sensitive data. |
| `/api/v1/retraining/jobs/{job_id}/approve` | `POST` | `ADMIN` | Approve and deploy candidate model to ACTIVE production. |
| `/api/v1/retraining/jobs/{job_id}/reject` | `POST` | `ADMIN` | Reject candidate and archive model version. |
| `/api/v1/retraining/rollback` | `POST` | `ADMIN` | Revert active model to previous approved version. |

---

## 8. Frontend Dashboard

The frontend interface (`/retraining` and `/models/retraining`) provides an interactive dashboard:
- **Summary Metrics**: Retraining job history, approved review corrections counter, base DVC dataset tag, and active model status.
- **Workflow Pipeline Visualizer**: Progress indicator through validation, training, MLflow tracking, evaluation, approval gate, and deployment.
- **Retraining Jobs Table**: Real-time status badges, candidate version tags, acceptance status, and approval decision tracking.
- **Deep Inspection Drawer**:
  - Pre-training data validation report with individual check results.
  - Candidate vs baseline evaluation delta table ($\Delta$ Macro F1, $\Delta$ Accuracy).
  - 3x3 Confusion matrix with interactive heat styling.
  - Per-class precision, recall, and F1 comparison.
  - MLflow Run ID reference.
- **Admin Governance Modals**:
  - Retraining trigger configuration with hyperparameter tuning and human corrections toggle.
  - Candidate approval modal with governance justification input.
  - Candidate rejection modal with mandatory rejection reason.
  - Model rollback modal with target version selection and audit rationale.
