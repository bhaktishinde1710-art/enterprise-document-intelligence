# Cross-Document Validation & Error Detection Engine (Phase 12)

## 1. Executive Summary

Phase 12 introduces the **Cross-Document Validation & Error Detection Engine** for the Enterprise Document Intelligence Platform. Operating on top of OCR tokens (Phase 6), document classifications (Phase 7), spatial layout structures (Phase 8), and structured entity extractions (Phases 9, 10, and 11), this service evaluates deterministic business rules, arithmetic reconciliations, chronological timelines, and structural completeness across Invoices, Contracts, and Forms.

Key architectural tenets include:
- **Modular & Extensible Validator Framework**: Built upon an abstract `BaseValidator` interface with specialized domain validators: `InvoiceValidator`, `ContractValidator`, and `FormValidator`, orchestrated by `ValidationService`.
- **Decimal-Safe Financial Arithmetic**: All financial calculations use `decimal.Decimal` with a configurable currency tolerance ($\pm 0.05$) to eradicate IEEE 754 floating-point inaccuracies.
- **Standardized Status & Severity Vocabulary**:
  - Rule Status: `PASS`, `WARNING`, `REVIEW_REQUIRED`, `ERROR`.
  - Rule Severity: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`.
- **Neutral & Objective Phrasing**: Diagnostic messages use non-accusatory, audit-safe phrasing (e.g., *"Potential arithmetic discrepancy detected"*, *"Manual review recommended to verify credit application"*) without claiming fraud or legal conclusions.
- **Immutable Evidence Preservation**: Never mutates source OCR tokens or extracted entity records. Original observed values, expected targets, mathematical deltas, and textual excerpts are captured as forensic audit evidence.
- **Relational Persistence & Historical Auditability**: Validation executions persist snapshot records in `validation_runs` and individual findings in `validation_results`. Prior runs are deactivated while retaining historical traceability. Emits immutable `VALIDATION_EXECUTION_SUCCESS` audit log events.
- **Interactive Frontend UI**: Fully integrated in `DocumentDetailPage.tsx` with a dedicated Validation & Consistency Card, KPI summary counters, status filter tabs, affected field chips, forensic evidence drawers, and historical execution browsing.

---

## 2. Architecture & Execution Flow

```
+-----------------------------------------------------------------------------+
|                                Uploaded Document                            |
|             (Requires Classification + Extraction Completion)               |
+-----------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                           ValidationService Router                          |
|  - Authenticates user permissions (RBAC DOCUMENT_VIEW)                      |
|  - Verifies classification & prerequisite extraction completion             |
|  - Selects domain validator based on DocumentType                           |
+-----------------------------------------------------------------------------+
                                       |
         +-----------------------------+-----------------------------+
         |                             |                             |
         v                             v                             v
+------------------+         +-------------------+         +------------------+
| InvoiceValidator |         | ContractValidator |         |  FormValidator   |
| (9 Rules)        |         | (8 Rules)         |         |  (7 Rules)       |
+------------------+         +-------------------+         +------------------+
         |                             |                             |
         +-----------------------------+-----------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                     Composite Status & Severity Aggregator                  |
|  - Compiles overall status: ERROR > REVIEW_REQUIRED > WARNING > PASS       |
|  - Updates Document.status to REVIEW_REQUIRED if discrepancies exist        |
+-----------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                        Transactional Persistence & Audit                    |
|  - Deactivates previous active run for this document                       |
|  - Inserts new ValidationRun & associated ValidationResult records          |
|  - Writes immutable AuditLog (VALIDATION_EXECUTION_SUCCESS)                 |
+-----------------------------------------------------------------------------+
```

---

## 3. Validation Rule Families & Logic Breakdown

### 3.1 Invoice Validation Rules (`InvoiceValidator`)

| Rule ID | Name | Severity | Type | Description |
| :--- | :--- | :--- | :--- | :--- |
| `INV_REQ_FIELDS` | Required Invoice Metadata | `HIGH` | `COMPLETENESS` | Verifies presence of essential invoice metadata (`invoice_number`, `vendor_name`, `invoice_date`, `total_amount`). |
| `INV_ARITH_TOTAL` | Subtotal + Tax = Total | `HIGH` | `ARITHMETIC` | Reconciles: $\text{subtotal} + \text{tax\_amount} == \text{total\_amount}$ within tolerance ($\pm 0.05$). |
| `INV_ARITH_LINES` | Line Item Arithmetic | `HIGH` | `ARITHMETIC` | For each line item: $\text{quantity} \times \text{unit\_price} == \text{line\_total}$ within tolerance ($\pm 0.05$). |
| `INV_LINE_SUM_SUBTOTAL`| Sum of Lines = Subtotal | `MEDIUM` | `ARITHMETIC` | Verifies that $\sum \text{line\_totals} == \text{subtotal}$ within tolerance ($\pm 0.05$). |
| `INV_DUPLICATE_LINES` | Duplicate Line Items | `MEDIUM` | `CONSISTENCY` | Detects redundant identical line item descriptions and quantities that may indicate double-billing. |
| `INV_DATE_ORDER` | Chronological Date Order | `HIGH` | `TIMELINE` | Enforces that $\text{invoice\_date} \le \text{due\_date}$. Flags inverted timelines as errors. |
| `INV_DATE_FORMAT` | Date Format & Ambiguity | `LOW` | `FORMAT` | Validates standard date formatting and flags ambiguous formats (e.g. `04/05/2026`). |
| `INV_NON_NEGATIVE` | Non-Negative Amount / Credit Note | `HIGH` / `MEDIUM` | `RANGE` | Checks for negative amounts. If document text reflects a *"credit memo"* or *"refund"*, routes to `REVIEW_REQUIRED` rather than a fatal error. |
| `INV_CURRENCY_CONSISTENCY`| Currency Code Validity | `LOW` | `CONSISTENCY` | Validates that the currency code conforms to standard 3-letter ISO 4217 specifications. |

### 3.2 Contract Validation Rules (`ContractValidator`)

| Rule ID | Name | Severity | Type | Description |
| :--- | :--- | :--- | :--- | :--- |
| `CON_ESSENTIAL_METADATA` | Essential Contract Metadata | `HIGH` | `COMPLETENESS` | Checks for contract title, contracting parties, and effective date. |
| `CON_TIMELINE_ORDER` | Effective vs Expiration Order | `CRITICAL` | `TIMELINE` | Enforces that $\text{effective\_date} \le \text{expiration\_date}$. Inverted dates produce deterministic `ERROR`. |
| `CON_RENEWAL_TIMELINE` | Renewal Chronology | `MEDIUM` | `TIMELINE` | Verifies that renewal dates occur on or after the contract effective date. |
| `CON_DATE_AMBIGUITY` | Contract Date Ambiguity | `LOW` | `FORMAT` | Flags date fields formatted with dual-interpretation representations ($D \le 12, M \le 12$). |
| `CON_NOTICE_PERIOD` | Notice Period Plausibility | `LOW` | `RANGE` | Validates that termination notice periods fall within plausible operational ranges ($1 \le \text{days} \le 365$). |
| `CON_CRITICAL_CLAUSES` | Critical Legal Clauses | `HIGH` | `COMPLETENESS` | Inspects whether core legal clauses (`TERMINATION`, `LIABILITY`, `GOVERNING_LAW`) are present. |
| `CON_HIGH_RISK_CLAUSES` | High-Risk Clause Indicators | `MEDIUM` | `RISK` | Identifies clauses flagged with high legal risk (e.g. indemnification, unlimited liability) as informational review items. |
| `CON_SIGNATURE_STATUS` | Execution & Signature Status | `MEDIUM` | `COMPLETENESS` | Checks whether contract indicates signature execution or remains in draft/unsigned state. |

### 3.3 Form Validation Rules (`FormValidator`)

| Rule ID | Name | Severity | Type | Description |
| :--- | :--- | :--- | :--- | :--- |
| `FORM_REQ_FIELDS` | Explicitly Required Fields | `HIGH` | `COMPLETENESS` | Detects fields explicitly marked with `is_required=True` that are missing or left empty. |
| `FORM_EMAIL_FORMAT` | Email Address Syntax | `MEDIUM` | `FORMAT` | Validates email values against standard RFC-compliant pattern (`name@domain.tld`). |
| `FORM_PHONE_STRUCT` | Phone Number Structure | `LOW` | `FORMAT` | Structural validation allowing international formats ($+1$, spaces, dashes, parentheses) without over-rejection. |
| `FORM_DATE_AMBIGUITY` | Form Date Ambiguity | `LOW` | `FORMAT` | Flags ambiguous date entries in form submissions. |
| `FORM_CONFLICTING_VALUES` | Logical Field Consistency | `MEDIUM` | `CONSISTENCY` | Evaluates mutual consistency across related form fields (e.g. conflicting dates or designations). |
| `FORM_UNREADABLE_FIELDS` | Degraded OCR Fields | `MEDIUM` | `QUALITY` | Identifies fields populated with unreadable markers (`[unreadable]`, `???`) or sub-threshold OCR confidence. |
| `FORM_COMPLETION_CONSISTENCY`| Completion Status Alignment | `LOW` | `CONSISTENCY` | Verifies that declared completion status (`COMPLETE` vs `INCOMPLETE`) aligns with actual observed field fill rates. |

---

## 4. Composite Status Compilation & Severity Aggregation

The validation engine determines composite document status using the following strict priority hierarchy:

$$\text{Overall Status} = \begin{cases} 
\text{ERROR} & \text{if any rule returns } \text{ERROR} \\
\text{REVIEW\_REQUIRED} & \text{else if any rule returns } \text{REVIEW\_REQUIRED} \\
\text{WARNING} & \text{else if any rule returns } \text{WARNING} \\
\text{PASS} & \text{otherwise}
\end{cases}$$

When an evaluation produces `ERROR` or `REVIEW_REQUIRED`, the orchestrator marks `requires_review = True` and automatically updates `Document.status` to `REVIEW_REQUIRED`, seamlessly notifying review workflows.

---

## 5. Database Schema & Persistence

### 5.1 `validation_runs` Table
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | Primary Key, Auto-increment | Internal surrogate key. |
| `run_id` | `VARCHAR(64)` | Unique, Indexed, Not Null | Unique execution identifier (e.g. `val_run_074c44f56e844862`). |
| `document_id` | `INTEGER` | Foreign Key (`documents.id`), Indexed | Referenced enterprise document. |
| `document_type` | `VARCHAR(50)` | Not Null | Evaluated document type (`INVOICE`, `CONTRACT`, `FORM`). |
| `overall_status` | `VARCHAR(50)` | Indexed, Not Null | `PASS`, `WARNING`, `REVIEW_REQUIRED`, or `ERROR`. |
| `rule_set_version` | `VARCHAR(20)` | Default `'1.0.0'`, Not Null | Semantic version of applied rules. |
| `total_rules` | `INTEGER` | Not Null | Total number of evaluated rules. |
| `passed_rules` | `INTEGER` | Not Null | Count of passed rules. |
| `warning_rules` | `INTEGER` | Not Null | Count of warning rules. |
| `review_required_rules`| `INTEGER`| Not Null | Count of review-required rules. |
| `error_rules` | `INTEGER` | Not Null | Count of deterministic error rules. |
| `requires_review` | `BOOLEAN` | Default `False`, Not Null | Whether document requires human intervention. |
| `is_active` | `BOOLEAN` | Default `True`, Indexed, Not Null | Whether this is the active run for the document. |
| `created_at` | `DATETIME` | Not Null | UTC timestamp of validation execution. |

### 5.2 `validation_results` Table
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | Primary Key, Auto-increment | Internal surrogate key. |
| `run_id` | `VARCHAR(64)` | Foreign Key (`validation_runs.run_id`), Indexed | Parent execution run identifier. |
| `document_id` | `INTEGER` | Foreign Key (`documents.id`), Indexed | Referenced document. |
| `document_type` | `VARCHAR(50)` | Not Null | Document type under evaluation. |
| `rule_id` | `VARCHAR(100)` | Indexed, Not Null | Deterministic rule identifier (e.g. `INV_ARITH_TOTAL`). |
| `validation_type` | `VARCHAR(50)` | Indexed, Not Null | Type category (`ARITHMETIC`, `TIMELINE`, etc.). |
| `field_name` | `VARCHAR(100)` | Nullable | Primary field associated with the finding. |
| `affected_fields` | `TEXT` | Nullable | JSON-serialized array of all implicated fields. |
| `status` | `VARCHAR(50)` | Not Null | Rule status (`PASS`, `WARNING`, `REVIEW_REQUIRED`, `ERROR`). |
| `severity` | `VARCHAR(50)` | Not Null | Rule severity (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`). |
| `message` | `TEXT` | Not Null | Neutral, objective explanation of findings. |
| `observed_value` | `TEXT` | Nullable | Actual extracted value observed. |
| `expected_value` | `TEXT` | Nullable | Expected value target or mathematical constraint. |
| `evidence` | `TEXT` | Nullable | Forensic evidence, deltas, or textual excerpts. |
| `rule_set_version` | `VARCHAR(20)` | Default `'1.0.0'` | Version of rule definition. |
| `requires_review` | `BOOLEAN` | Default `False` | Individual rule review flag. |
| `is_resolved` | `BOOLEAN` | Default `False` | Human resolution status. |
| `created_at` | `DATETIME` | Not Null | Timestamp of result generation. |

---

## 6. REST API Endpoints

### 6.1 `POST /api/v1/documents/{id}/validate`
Triggers cross-document validation for the specified document.

**Prerequisites**:
- Document must be classified and have completed domain extraction (`InvoiceDetails`, `ContractDetails`, or `FormDetails`). If unextracted, returns `HTTP 400 Bad Request`.
- Requires `DOCUMENT_VIEW` RBAC permission.

**Response (`ValidationRunResponse`)**:
```json
{
  "run_id": "val_run_074c44f56e844862",
  "document_id": "doc_p12_inv_clean",
  "document_type": "INVOICE",
  "overall_status": "PASS",
  "rule_set_version": "1.0.0",
  "total_rules": 9,
  "passed_rules": 9,
  "warning_rules": 0,
  "review_required_rules": 0,
  "error_rules": 0,
  "requires_review": false,
  "results": [
    {
      "rule_id": "INV_ARITH_TOTAL",
      "validation_type": "ARITHMETIC",
      "affected_fields": ["subtotal", "tax_amount", "total_amount"],
      "status": "PASS",
      "severity": "HIGH",
      "message": "Subtotal (2000.00) + Tax (200.00) reconciles with Total (2200.00) within tolerance.",
      "observed_value": "2200.00",
      "expected_value": "2200.00",
      "evidence": "Delta: 0.00 <= 0.05",
      "requires_review": false
    }
  ],
  "created_at": "2026-10-12T13:15:31Z"
}
```

### 6.2 `GET /api/v1/documents/{id}/validation`
Retrieves the active validation execution run and results for the document.

### 6.3 `GET /api/v1/documents/{id}/validation/history`
Retrieves all historical validation execution runs for audit and revision tracking.

---

## 7. Verification & Test Metrics

| Test Suite | Scenarios / Test Cases | Duration | Status |
| :--- | :--- | :--- | :--- |
| `tests/test_validation.py` | 15 unit tests covering all rules across invoice, contract, and form validators | 0.68s | `15 passed` |
| `tests/verify_phase12_e2e.py` | 9 end-to-end integration scenarios (clean invoice, bad math, credit note, timeline conflict, risk flags, missing required fields, email syntax, guards, history & audit log) | 1.82s | `9 passed` |
| Full Pytest Regression Suite | 130 tests across 13 test modules covering Phases 1 through 12 | 31.19s | `130 passed` |
| Frontend TypeScript Build | `tsc && vite build` (1596 modules transformed) | 7.41s | `✓ built` |
