# Form Information Extraction Engine (Phase 11)

## 1. Executive Summary

Phase 11 implements the **Form Information Extraction Engine** for the Enterprise Document Intelligence Platform. Operating on OCR tokens produced in Phase 6, document classifications from Phase 7, and spatial layout structures reconstructed in Phase 8, this service extracts structured field labels, raw values, completion statuses, person/organization entities, and checkbox/radio selections from uploaded form documents.

Key capabilities include:
- **Strict Classification Gate**: Enforces that only documents verified as `FORM` can undergo form extraction (rejecting invoices, contracts, or unclassified documents with HTTP 400).
- **Dual-Pass Spatial & Sequential Field Detection**:
  - **Pass 1 (Spatial Layout)**: Ingests `DocumentLayoutResult` key-value pairs reconstructed in Phase 8.
  - **Pass 2 (Sequential Reading)**: Ingests colon-delimited lines, stacked/adjacent label-value lines, fill-in blanks (`___`, `...`), and checkbox options (`[X]`, `[ ]`, `[✓]`).
- **Form Metadata & Entity Extraction**:
  - `form_name`, `form_type` (e.g. `REGISTRATION_FORM`, `APPLICATION_FORM`, `TAX_FORM`, `SURVEY_FORM`, `FEEDBACK_FORM`, `GENERAL_FORM`).
  - `form_number`, `organization_name`, `reference_number`, `department`, `designation`.
  - Person entity details: `person_name`, `email`, `phone`, `address` (with multi-line address lookahead assembly).
- **Date Normalization & Ambiguity Detection**:
  - Normalizes unambiguous dates into ISO 8601 (`YYYY-MM-DD`).
  - Flags ambiguous date formats (e.g. `05/06/2026` where both parts $\le 12$) as `NEEDS_REVIEW` while preserving verbatim OCR evidence.
- **Form Completion Intelligence**:
  - Evaluates form completeness across four states: `COMPLETE`, `INCOMPLETE`, `NEEDS_REVIEW`, and `UNREADABLE`.
  - Distinguishes missing required fields (`*`, `(Required)`) from optional fields, routing incomplete forms to human review.
- **Evidence-Based Confidence Scoring**: Calibrates field-level confidence using actual OCR certainty and layout provenance. Never hardcodes or fabricates confidence scores.
- **Full Relational Persistence & Provenance**: Stores data in `form_details`, individual `form_fields`, and `extracted_fields` with spatial bounding box coordinates and extraction methods.
- **Audit Logging**: Emits immutable `FORM_EXTRACTION_SUCCESS` audit records.
- **Interactive Frontend UI**: Provides a 3-tab Form Information Extraction & Completion Intelligence Card with completion badges, structured fields table, and field provenance viewer.

---

## 2. Architecture & Pipeline

```
+-----------------------------------------------------------------------------+
|                                Uploaded Document                            |
+-----------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                           Prerequisite Validation                           |
|  - Classification Gate: Must be classified as 'FORM' (400 if non-form)      |
|  - OCR Availability: Must have raw text / OCR results                       |
|  - Layout Structure: Loads DocumentLayoutResult (auto-triggers if missing)  |
+-----------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                               FormExtractor Engine                          |
|  1. FormFieldDetector (Dual-Pass Key-Value & Selection Extraction)          |
|     - Pass 1: Layout KeyValuePair associations (layout_key_value)           |
|     - Pass 2: Sequential line scan (colon_delimiter, adjacent_line)         |
|     - Multi-line address expansion (Street -> Suite -> City/State/Zip)      |
|     - Checkbox & selection parser ([X] Yes, [ ] No, [✓])                    |
|     - Unreadable token detection ([unreadable], ???, low OCR confidence)    |
|  2. FormMetadataExtractor                                                   |
|     - form_name & form_type categorization                                 |
|     - form_number, reference_number, organization_name                      |
|     - form_date & submission_deadline with ambiguity verification           |
|     - person_name, email, phone, address, department, designation           |
+-----------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                     Confidence Scorer & Completion Evaluator                |
|  - Validates required fields (*, required, mandatory)                       |
|  - Checks unreadable fields ([unreadable], degraded OCR < 0.40)            |
|  - Detects date ambiguities (e.g. 05/06/2026 warning)                       |
|  - Assigns completion status: COMPLETE | INCOMPLETE | NEEDS_REVIEW | UNREADABLE|
|  - Aggregates overall confidence against enterprise threshold (0.75)        |
+-----------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                                Persistence                                  |
|  - form_details: Master record with entities, completion status & warnings  |
|  - form_fields: Relational items per field (label, value, type, confidence) |
|  - extracted_fields: Field-level provenance, bounding boxes, & coordinates   |
|  - audit_logs: FORM_EXTRACTION_SUCCESS immutable audit record               |
|  - documents.status: Set to REVIEW_REQUIRED or EXTRACTION_COMPLETED         |
+-----------------------------------------------------------------------------+
```

---

## 3. Modular Service Architecture

The form extraction engine is located under `backend/app/services/extraction/form/`:

```
backend/app/services/extraction/
├── base.py                            # BaseExtractor abstract interface
├── service.py                         # Invoice extraction orchestrator
├── contract_service.py                # Contract extraction orchestrator
├── form_service.py                    # FormExtractionService orchestrator
└── form/
    ├── __init__.py                    # Form extraction exports
    ├── base.py                        # ExtractedFormFieldItem, FormExtractionResult
    ├── field_detector.py              # FormFieldDetector (key-values, checkboxes, addresses)
    ├── metadata_extractor.py          # FormMetadataExtractor (entities, taxonomy, dates)
    ├── confidence.py                  # FormConfidenceScorer & completion status engine
    └── extractor.py                   # FormExtractor pipeline coordinator
```

---

## 4. Supported Form Fields & Completion Taxonomy

### Core Form Metadata & Entities

| Field Name | Extraction Source | Normalization / Type | Validation Rule |
| :--- | :--- | :--- | :--- |
| `form_name` | Top-of-page header scan | `string` | Form / Application title |
| `form_type` | Keyword taxonomy regex | `string` | `REGISTRATION_FORM`, `APPLICATION_FORM`, `TAX_FORM`, `SURVEY_FORM`, `FEEDBACK_FORM`, `GENERAL_FORM` |
| `form_number` | Structured field or regex | `string` | Form ID / document code |
| `organization_name` | Structured field or corporate pattern | `string` | Issuing organization / company |
| `form_date` | Date regex & ISO parser | `YYYY-MM-DD` | Flags ambiguous `MM/DD` vs `DD/MM` |
| `submission_deadline` | Deadline pattern & ISO parser | `YYYY-MM-DD` | Date normalization |
| `reference_number` | Structured field or tracking regex | `string` | Tracking / reference ID |
| `person_name` | Name field labels | `string` | Person / applicant / employee name |
| `email` | Email label or regex pattern | `email` | Validated RFC email pattern |
| `phone` | Phone label or regex pattern | `phone` | Validated E.164 / formatted telephone |
| `address` | Address label + multi-line lookahead | `address` | Street, suite, city, state, zip |
| `department` | Dept / division labels | `string` | Department or unit |
| `designation` | Title / job / role labels | `string` | Job title or position |

### Completion Status States

1. **`COMPLETE`**: All required fields are filled with high confidence, no unreadable tokens, no ambiguous dates.
2. **`INCOMPLETE`**: One or more fields explicitly marked required (`*`, `(Required)`) are empty. Automatically flags `requires_review = True`.
3. **`NEEDS_REVIEW`**: Ambiguous date detected (`05/06/2026`), or overall extraction confidence falls below enterprise threshold ($< 0.75$).
4. **`UNREADABLE`**: One or more form fields contained degraded OCR, illegible characters (`[unreadable]`, `???`), or confidence $< 0.40$.

---

## 5. REST API Endpoints

### 1. Trigger Form Extraction
- **Route**: `POST /api/documents/{id}/extract/form`
- **Permissions**: `ADMIN`, `OPERATOR`, `ANALYST`
- **Response**: `200 OK` with `FormExtractionResponse`
- **Error Codes**:
  - `400 Bad Request`: Document is not classified as `FORM` or has not undergone OCR.
  - `404 Not Found`: Document ID does not exist.

### 2. Retrieve Stored Form Details
- **Route**: `GET /api/documents/{id}/form`
- **Permissions**: `ADMIN`, `OPERATOR`, `ANALYST`, `REVIEWER`, `AUDITOR`
- **Response**: `200 OK` with `FormExtractionResponse`
- **Error Codes**:
  - `404 Not Found`: No form extraction record exists for the given document.

---

## 6. Verification & Test Coverage

- **Unit Test Suite** (`backend/tests/test_form_extraction.py`): 12 automated unit tests covering all components:
  - FormExtractor execution with and without layout analysis
  - Checkbox and selection parsing
  - Required field missing detection (`INCOMPLETE` status)
  - Degraded OCR and unreadable marker handling (`UNREADABLE` status)
  - Ambiguous date preservation and warning emission
  - Form taxonomy classification across standard categories
  - Address continuation assembly
  - Low confidence penalty calculation
- **End-to-End Verification Suite** (`backend/tests/verify_phase11_e2e.py`): 9 end-to-end scenarios covering complete forms, missing fields, multi-line addresses, date ambiguity, degraded OCR, classification gate rejection (HTTP 400), REST API retrieval, reprocessing idempotency, and audit logging.
- **Full Backend Regression Suite**: 115 tests passed across Phases 1 through 11 with 0 regressions.
- **Frontend Production Build**: `npm run build` compiles cleanly with 0 TypeScript/Vite errors (1,596 modules transformed).
