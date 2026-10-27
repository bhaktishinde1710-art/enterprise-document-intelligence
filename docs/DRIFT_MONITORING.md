# Data Drift & Model Monitoring

## 1. Executive Summary

This document specifies the architecture, statistical algorithms, governance policies, API contracts, and user interface for **Phase 20: Data Drift & Model Monitoring** on the Enterprise Document Intelligence Platform.

Production ML models degrade when operational input distributions diverge from training distributions or when system dependencies experience pipeline failures. Phase 20 establishes continuous, time-windowed monitoring across live production documents, classifications, extractions, validations, and human review corrections.

Key design principles enforced in this implementation:
1. **Mathematical Rigor**: Uses standard statistical methods—Population Stability Index (PSI), two-sample Kolmogorov–Smirnov (KS) tests, and Chi-Square goodness-of-fit.
2. **Sample Size Validity**: Requires minimum sample sizes ($N \ge 30$) before reporting statistical conclusions. When $N < 30$, results are marked `INSUFFICIENT_DATA` with zero fabricated metrics.
3. **Four-Pillar Categorization**: Explicitly segregates `INPUT_DATA_DRIFT`, `PREDICTION_DRIFT`, `OPERATIONAL_FAILURE`, and `PERFORMANCE_DEGRADATION`.
4. **Ground-Truth Policy**: Real model accuracy and performance degradation claims strictly require verified ground-truth labels from human review corrections.
5. **Non-Auto-Deploy Guarantee**: Detected drift raises alerts (`NotificationType.MODEL_DRIFT`) and creates review recommendations, but **never automatically replaces or redeploys production models**.

---

## 2. Architectural Overview

```
                                      +------------------------------------+
                                      |   Stored Reference Distributions   |
                                      | (data/evaluation/ref_dist.json)    |
                                      |   v1.0.0-synthetic-base / v1.0.0   |
                                      +-----------------+------------------+
                                                        |
                                                        v
+--------------------------+  Time Window Filter   +------------------------------------+
| Production Telemetry     | ===================> | MonitoringService                  |
| - Documents (OCR qual)   |    (Last 7/14/30d)   | - PSI (Categorical Type Shift)     |
| - Classifications (Conf) |                      | - KS-Test (Continuous Conf/OCR)    |
| - Fields (Extraction)    |                      | - Chi-Square (Goodness-of-Fit)     |
| - Validation Runs        |                      | - Operational Failure Thresholds   |
| - Review Corrections     |                      | - Ground-Truth Accuracy Assessor   |
+--------------------------+                      +-----------------+------------------+
                                                                    |
                                                                    v
+--------------------------+   Drift Detected?    +------------------------------------+
| Non-Auto-Deploy Notice   | <================== | Governance & Alerting Gate         |
| (Active Model Remains    |      (Alert Only)    | - In-App Notification              |
|  Serving Safely)         |                      | - drift_metrics Table Persistence  |
+--------------------------+                      +-----------------+------------------+
                                                                    |
                                                                    v
                                                  +------------------------------------+
                                                  | Frontend Drift Dashboard           |
                                                  | (/monitoring/drift)                |
                                                  +------------------------------------+
```

---

## 3. The Four-Pillar Drift Framework

Monitoring distinguishes distinct failure domains to provide root-cause clarity rather than a generic "drift" score:

| Pillar | Category | Tracked Metrics | Statistical Method | Reference Baseline | Alert Threshold |
|:---|:---|:---|:---|:---|:---|
| **1. Input Data Drift** | `INPUT_DATA_DRIFT` | OCR quality and character confidence | Two-sample Kolmogorov–Smirnov (KS) test | Baseline OCR confidence distribution ($N=360$) | $D \ge 0.15$ and $p < 0.05$ |
| **2. Prediction Drift** | `PREDICTION_DRIFT` | Document type distribution (`INVOICE`, `CONTRACT`, `FORM`) | Population Stability Index (PSI) & Chi-Square test | Reference proportions: $33.3\%$ each | $\text{PSI} \ge 0.25$ (Drift), $\ge 0.10$ (Warning) |
| **2b. Prediction Drift** | `PREDICTION_DRIFT` | Classification confidence distribution | Two-sample KS-test | Baseline classifier confidence distribution | $D \ge 0.15$ and $p < 0.05$ |
| **2c. Prediction Drift** | `PREDICTION_DRIFT` | Extracted field confidence | Two-sample KS-test | Baseline extraction confidence distribution | $D \ge 0.15$ and $p < 0.05$ |
| **3. Operational Failures**| `OPERATIONAL_FAILURE`| Validation failure rate | Operational Threshold | Baseline pass rate ($95\%+$) | Failure Rate $\ge 25\%$ |
| **3b. Operational Failures**| `OPERATIONAL_FAILURE`| Human review routing rate | Operational Threshold | Baseline review rate ($< 15\%$) | Review Rate $\ge 30\%$ |
| **4. Performance Degradation**| `PERFORMANCE_DEGRADATION`| Classification accuracy drop | Ground-Truth Verification | Baseline accuracy ($1.00$ on synthetic benchmark) | Human ground-truth required ($N \ge 10$) |

---

## 4. Statistical Methods & Mathematical Definitions

### 4.1 Population Stability Index (PSI)
Used to measure shifts in categorical distributions (e.g. document types) between the baseline reference and the target production window.

$$\text{PSI} = \sum_{i=1}^{k} (T_i - R_i) \times \ln\left(\frac{T_i}{R_i}\right)$$

where:
- $R_i$ is the reference proportion for category $i$ (with smoothing $\epsilon = 10^{-4}$ applied to prevent division by zero).
- $T_i$ is the target window proportion for category $i$.

**Standard Interpretations**:
- $\text{PSI} < 0.10$: **Stable / Normal** (no significant distribution change).
- $0.10 \le \text{PSI} < 0.25$: **Warning / Moderate Shift** (distribution shift noted, review recommended).
- $\text{PSI} \ge 0.25$: **Drift Detected / Significant Shift** (action required; high divergence).

### 4.2 Two-Sample Kolmogorov–Smirnov (KS) Test
Used for continuous numeric distributions (OCR quality, classification confidence, field confidence) using `scipy.stats.ks_2samp`.

- **Null Hypothesis ($H_0$)**: The production sample and the baseline reference distribution are drawn from the same continuous probability distribution.
- **KS Statistic ($D$)**: The maximum vertical divergence between the empirical cumulative distribution functions (ECDFs):
  $$D = \sup_x |F_{\text{target}}(x) - F_{\text{reference}}(x)|$$
- **Decision Rule**: Drift is flagged if $p < 0.05$ AND $D \ge 0.15$. If $p < 0.05$ but $D < 0.15$, a `WARNING` is reported to avoid false positives on large sample sizes with minor practical differences.

### 4.3 Chi-Square Goodness-of-Fit Test
Used as a complementary test for categorical document type distributions using `scipy.stats.chisquare`.
- Compares observed frequencies against expected frequencies scaled to target sample size:
  $$\chi^2 = \sum_{i=1}^{k} \frac{(O_i - E_i)^2}{E_i}$$
- Rejects stability when $p < 0.05$.

---

## 5. Statistical Validity & Sample Size Policy

To avoid erroneous statistical conclusions, false alarms, and metric hallucination on sparse data, the monitoring service enforces strict sample size rules:

1. **Window Sample Size Threshold ($N \ge 30$)**:
   - Statistical tests (PSI, KS-test, Chi-square) require at least $30$ samples in the evaluation window (`DRIFT_MIN_SAMPLE_SIZE = 30`).
   - If $1 \le N < 30$, metrics report `status: "INSUFFICIENT_DATA"`, with `calculated_value: null`, `p_value: null`, and an explicit explanation:
     > *"Sample size (N) is below statistical validity threshold (30). Calculations withheld."*
2. **Zero-Data Windows ($N = 0$)**:
   - If no documents or validation runs exist in the selected window, metrics return `status: "NO_DATA"` and `calculated_value: null`.
   - **Zero fabricated values**: Missing data never produces synthetic or invented drift scores.
3. **Ground-Truth Requirement for Performance Claims**:
   - True accuracy degradation (Pillar 4) cannot be inferred from unverified model confidence scores alone.
   - Empirical accuracy is calculated strictly from verified review corrections where human reviewers confirmed or corrected the predicted document type.
   - At least $10$ human-verified ground-truth records are required. If fewer than 10 are available, the response returns `ground_truth_available: false`, `measured_accuracy: null`, and a compliance explanation.

---

## 6. Baseline Reference Store (`reference_distributions.json`)

Reference distributions are versioned and stored in `data/evaluation/reference_distributions.json`. They link directly to dataset version `v1.0.0-synthetic-base` and model version `v1.0.0`:

```json
{
  "dataset_version": "v1.0.0-synthetic-base",
  "model_version": "v1.0.0",
  "baseline_sample_size": 360,
  "document_type_distribution": {
    "INVOICE": 0.33333,
    "CONTRACT": 0.33333,
    "FORM": 0.33333,
    "UNKNOWN": 0.0
  },
  "classification_confidence": {
    "mean": 0.945,
    "sample_points": [0.85, 0.88, 0.90, 0.92, 0.93, 0.94, 0.95, 0.96, 0.96, 0.97, 0.97, 0.98, 0.98, 0.99, 0.99, 0.99]
  },
  "ocr_quality": {
    "mean": 0.955,
    "sample_points": [0.88, 0.91, 0.93, 0.94, 0.95, 0.95, 0.96, 0.96, 0.97, 0.97, 0.98, 0.98, 0.99, 0.99, 1.0, 1.0]
  },
  "field_confidence": {
    "mean": 0.92,
    "sample_points": [0.82, 0.85, 0.88, 0.90, 0.91, 0.92, 0.93, 0.94, 0.95, 0.96, 0.97, 0.98]
  }
}
```

---

## 7. Alerting & Non-Auto-Deploy Governance

When drift exceeds thresholds:
1. **Persistent Records**: Findings are persisted to the database table `drift_metrics` with timestamp, window, model version, calculated value, threshold, $p$-value, and `is_drift_detected = True`.
2. **Review Notifications**: In-app notifications are emitted with `notification_type: NotificationType.MODEL_DRIFT`.
3. **Strict Non-Auto-Deployment Guarantee**:
   > [!IMPORTANT]
   > Detection of data drift or operational failure **never automatically promotes, replaces, or rolls back the active production model**.
   > Automated model hot-swapping introduces critical risks of service instability or deployment of untested models. All model transitions require pre-flight validation and explicit administrative approval through the Model Registry governance gate (Phase 19).

---

## 8. REST API Reference

All monitoring endpoints are mounted under `/api/v1/monitoring` (with `/api/monitoring` and `/api/drift` backward-compatibility aliases):

### 8.1 `GET /api/v1/monitoring/drift`
Fetches the complete time-windowed drift evaluation report.
- **Parameters**: `window_days` (int, default 7, range 1–365).
- **Access**: Any authenticated user (`EMPLOYEE`, `REVIEWER`, `ADMIN`, `AUDITOR`).
- **Response**: `DriftReportResponse` containing overall status, 4-pillar metric results, operational telemetry, and performance ground-truth assessment.

### 8.2 `POST /api/v1/monitoring/drift/calculate`
Triggers an immediate on-demand drift calculation, persists telemetry to `drift_metrics`, and emits alerts.
- **Request Body**: `{"window_days": 7, "model_version": "v1.0.0", "save_to_db": true}`
- **Access**: Restricted to `ADMIN` and `REVIEWER` roles.

### 8.3 `GET /api/v1/monitoring/drift/history`
Returns time-series history of computed drift records and triggered alerts.
- **Parameters**: `limit` (int, default 50), `metric_name` (optional string filter).

### 8.4 `GET /api/v1/monitoring/reference`
Returns reference baseline distributions, sample sizes, and version metadata.

### 8.5 `GET /api/v1/monitoring/metrics`
Returns production operational metrics (OCR success rate, extraction rate, validation pass rate, P95 latency).

---

## 9. Frontend Monitoring Dashboard

Located at `frontend/src/pages/monitoring/DriftPage.tsx` and accessible via navigation under **Model Drift**:

1. **Overall Status Banner**: Clear badge indicator (`NORMAL`, `WARNING`, `DRIFT_DETECTED`, `INSUFFICIENT_DATA`, `NO_DATA`) with active alert counts and window selector (Last 7, 14, 30, 90 Days).
2. **Non-Auto-Deploy Assurance Notice**: Prominent banner explaining governance policies and manual promotion gates.
3. **Four-Pillar Tabbed Navigation**:
   - **All Metrics**: Consolidated summary with category filters.
   - **Input Data Drift**: OCR quality distributions and noise tracking.
   - **Prediction Drift**: Document type distribution bars comparing Reference vs Production, PSI values, and classification confidence KS-tests.
   - **Operational Failures**: Validation failure and review routing rate threshold cards.
   - **Model Accuracy (Ground Truth)**: Empirical accuracy based on human review corrections with sample count notices.
4. **Historical Alerts Drawer**: Interactive table of past drift measurements with timestamps, values, and threshold comparisons.

---

## 10. Automated Test & Verification Coverage

| Test Suite | File | Tests / Checks | Status |
|:---|:---|:---|:---|
| **Drift Monitoring Unit Tests** | `backend/tests/test_drift_monitoring.py` | 16 tests | **16 / 16 PASSED** |
| **End-to-End Verification** | `backend/tests/verify_phase20_e2e.py` | 8 multi-step suites | **8 / 8 PASSED** |
| **Full Backend Regression** | `backend/tests/` | 215 tests across 20 phases | **215 / 215 PASSED** |
| **Frontend Production Build** | `frontend/` (`npm run build`) | 1,605 modules transformed | **BUILD CLEAN** |
