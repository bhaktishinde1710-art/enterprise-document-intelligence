# Contract Intelligence & Information Extraction Engine (Phase 10)

## 1. Executive Summary

Phase 10 implements the **Contract Intelligence & Information Extraction Engine** for the Enterprise Document Intelligence Platform. Operating on OCR tokens produced in Phase 6, document classifications from Phase 7, and spatial layout structures reconstructed in Phase 8, this service extracts structured contract metadata, counterparties, commercial terms, and key legal clauses with automated risk scoring from uploaded legal documents.

The contract intelligence engine features:
- **Strict Classification Gate**: Enforces that only documents verified as `CONTRACT` can undergo contract intelligence extraction (rejecting invoices, forms, or unclassified documents with HTTP 400).
- **Comprehensive Metadata & Counterparty Parsing**: Identifies contract titles, agreement numbers, executing parties (names and legal roles), key milestones (effective date, expiration date, renewal date), notice periods (in days), governing law, and dispute jurisdictions.
- **Commercial & Financial Term Extraction**: Extracts total contract values, currency codes, payment schedules, and payment frequencies with numerical normalization.
- **Clause Detection & Risk Analysis**: Classifies 8 standard corporate legal clause types (`TERMINATION`, `CONFIDENTIALITY`, `LIABILITY`, `INDEMNIFICATION`, `INTELLECTUAL_PROPERTY`, `DATA_PROTECTION`, `DISPUTE_RESOLUTION`, `RENEWAL`), assigning granular risk assessments (`LOW`, `MEDIUM`, `HIGH`) and human attention flags.
- **Signature Status Detection**: Evaluates signature blocks to classify execution status as `SIGNED`, `UNSIGNED`, or `UNKNOWN`.
- **Evidence-Based Confidence Scoring**: Calibrates field-level confidence using OCR certainty, spatial zone bounds, and regex validation. Flags chronological conflicts (e.g., expiration date preceding effective date), missing critical clauses, or low confidence ($< 0.75$) as `REVIEW_REQUIRED`.
- **Full Database Persistence & Provenance Traceability**: Populates `contract_details`, `contract_clauses`, and `extracted_fields` with spatial bounding box coordinates, source extraction methods, and immutable audit logs.
- **Interactive Frontend UI**: Provides a multi-tabbed Contract Intelligence Card on the Document Detail view with an interactive Clause Risk Explorer and Field Provenance viewer.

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
|  - Classification Gate: Must be classified as 'CONTRACT' (400 if non-contract)|
|  - OCR Availability: Must have raw text / OCR results                       |
|  - Layout Structure: Loads DocumentLayoutResult (auto-triggers if missing)  |
+-----------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                             ContractExtractor Engine                        |
|  1. Metadata & Counterparty Extractor (ContractMetadataExtractor)           |
|     - contract_title, contract_type, contract_number                        |
|     - parties (JSON list of counterparties and roles: Client, Provider, etc.)|
|     - effective_date, expiration_date, renewal_date (ISO 8601 normalization) |
|     - notice_period & notice_period_days                                    |
|     - governing_law & jurisdiction                                          |
|     - contract_value, currency, payment_terms, payment_frequency            |
|     - signature_status (SIGNED, UNSIGNED, UNKNOWN)                          |
|  2. Clause Intelligence Detector (ContractClauseDetector)                   |
|     - Scans layout blocks and bounded sections for 8 clause definitions     |
|     - Extracts clause text, page numbers, and bounding box coordinates      |
|     - Performs risk scoring: LOW, MEDIUM, HIGH + human attention flags      |
+-----------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                     Confidence Scorer & Review Evaluator                    |
|  - Validates essential metadata (parties, effective_date)                   |
|  - Checks critical clauses presence (CONFIDENTIALITY, TERMINATION)         |
|  - Detects chronological anomalies (expiration_date < effective_date)       |
|  - Evaluates high-risk clauses requiring legal review                       |
|  - Aggregates overall confidence against enterprise threshold (0.75)        |
+-----------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                                Persistence                                  |
|  - contract_details: Commercial terms, dates, venue, and JSON party array   |
|  - contract_clauses: Granular clause entries with risk levels & coordinates |
|  - extracted_fields: Field-level provenance, confidence, and bounding boxes  |
|  - audit_logs: CONTRACT_EXTRACTION_SUCCESS immutable audit record           |
|  - documents.status: Set to REVIEW_REQUIRED or EXTRACTION_COMPLETED         |
+-----------------------------------------------------------------------------+
```

---

## 3. Modular Service Architecture

The contract extraction module is cleanly decoupled under `backend/app/services/extraction/contract/`:

```
backend/app/services/extraction/
├── base.py                            # BaseExtractor abstract interface
├── service.py                         # Invoice extraction orchestrator
├── contract_service.py                # ContractExtractionService orchestrator
└── contract/
    ├── __init__.py                    # Contract extraction exports
    ├── base.py                        # ExtractedParty, ExtractedClause, ContractExtractionResult
    ├── metadata_extractor.py          # ContractMetadataExtractor (parties, dates, value, terms)
    ├── clause_detector.py             # ContractClauseDetector (8 clause types & risk heuristics)
    ├── confidence.py                  # ContractConfidenceScorer & chronological sanity checks
    └── extractor.py                   # ContractExtractor pipeline coordinator
```

---

## 4. Extracted Contract Fields & Counterparties

| Field Name | Extraction Source | Normalization / Type | Validation Rule |
| :--- | :--- | :--- | :--- |
| `contract_title` | Layout header zone, document title regex | `string` | Cleaned of generic file prefixes |
| `contract_type` | Detected agreement category | `string` | MSA, NDA, SLA, SOW, DPA, etc. |
| `contract_number` | Key-value pairs (`Agreement No:`, `Contract #`) | `string` | Alphanumeric identifier |
| `parties` | Preamble / recitals parsing (`by and between`) | `JSON List[ContractPartyItem]` | Extracted counterparties & corporate roles |
| `effective_date` | Key-value pairs (`Effective Date:`, preamble) | `date` (`YYYY-MM-DD`) | ISO 8601 normalization with validation |
| `expiration_date` | Section bounds (`Term:`, `Expiration:`) | `date` (`YYYY-MM-DD`) | ISO 8601 normalization |
| `renewal_date` | Renewal terms parsing | `date` (`YYYY-MM-DD`) | ISO 8601 normalization |
| `notice_period` | Termination notice regex (`X days notice`) | `string` | Standardized text descriptor |
| `notice_period_days`| Termination notice regex | `integer` | Numerical integer parsed from notice string |
| `governing_law` | Governing law section (`laws of [State/Country]`) | `string` | Normalized state/jurisdiction name |
| `jurisdiction` | Venue / courts section | `string` | Normalized judicial venue |
| `contract_value` | Commercial consideration / fees zone | `Numeric(14, 2)` | Stripped numeric value |
| `currency` | Currency symbols (`$`, `EUR`, `GBP`) | `string` (ISO 4217) | Default `USD` |
| `payment_terms` | Payment schedule section (`Net 30`) | `string` | Normalized standard terms |
| `payment_frequency`| Fee schedule (`monthly`, `annually`, `milestone`) | `string` | Frequency category |
| `signature_status` | Signature block examination | `string` | `SIGNED`, `UNSIGNED`, or `UNKNOWN` |

---

## 5. Clause Intelligence & Risk Taxonomy

The `ContractClauseDetector` detects 8 standardized clause families, extracts full clause text and spatial bounding boxes, and performs risk scoring:

| Clause Family | Typical Keyword Triggers | High-Risk Indicators | Medium-Risk Indicators |
| :--- | :--- | :--- | :--- |
| **TERMINATION** | `termination`, `term and termination`, `cancellation` | `immediate termination`, `without cause`, `for convenience` | `notice period < 30 days`, `cure period` |
| **CONFIDENTIALITY** | `confidentiality`, `non-disclosure`, `proprietary information` | `perpetual confidentiality`, `indefinite`, `non-compete` | `exceeds 5 years` |
| **LIABILITY** | `limitation of liability`, `liability`, `damages` | `unlimited liability`, `sole remedy`, `consequential damages` | `liability cap > 2x fees` |
| **INDEMNIFICATION**| `indemnification`, `indemnify`, `hold harmless` | `sole indemnity`, `unlimited indemnity`, `third-party claims` | `mutual indemnification` |
| **INTELLECTUAL_PROPERTY** | `intellectual property`, `ip rights`, `ownership of work` | `assignment of pre-existing ip`, `exclusive assignment` | `broad license grant` |
| **DATA_PROTECTION** | `data protection`, `privacy`, `gdpr`, `security` | `no audit rights`, `international transfer without sccs` | `breach notification > 72 hours` |
| **DISPUTE_RESOLUTION** | `dispute resolution`, `arbitration`, `governing law` | `binding arbitration`, `waiver of jury trial`, `foreign venue` | `mandatory mediation` |
| **RENEWAL** | `renewal`, `term`, `automatic renewal`, `extension` | `auto-renew without notice`, `automatic renewal clause` | `renewal price escalation` |

Each detected clause includes:
- `clause_type`: One of the 8 canonical clause categories.
- `clause_text`: Cleaned, bounded text content.
- `risk_level`: `LOW`, `MEDIUM`, or `HIGH`.
- `requires_attention`: Boolean flag indicating whether corporate counsel review is mandatory.
- `page_number`: First page on which the clause appears.
- `bounding_box`: Exact spatial coordinates `[ymin, xmin, ymax, xmax]` normalized to $[0, 1000]$.

---

## 6. Evidence-Based Confidence & Review Evaluation

Confidence is computed using multi-signal evidence calibration:
1. **Metadata Confidence**: Weighted average across available field scores (parties, title, dates, value, governing law).
2. **Clause Confidence**: Weighted average of clause detection certainty across identified sections.
3. **Overall Confidence Formula**:
   $$\text{Overall Confidence} = 0.50 \times \text{Metadata Confidence} + 0.50 \times \text{Clause Confidence}$$
4. **Chronological Sanity Check**:
   - If `expiration_date` $\le$ `effective_date`, an automatic penalty ($-0.15$) is applied, and the document is unconditionally flagged for human review (`Chronological conflict`).
5. **Critical Clauses Check**:
   - Both `CONFIDENTIALITY` and `TERMINATION` clauses are considered essential for standard corporate risk posture. Missing either deducts $-0.10$ and flags the contract for review.
6. **Threshold Enforcement**:
   - If overall confidence is $< 0.75$, `requires_review` is set to `True`.

---

## 7. Database Architecture

Three models in `backend/app/models/contract.py` persist contract intelligence:

- **`contract_details`**:
  Stores high-level contract metadata, legal counterparties (JSON), commercial value, governing jurisdiction, signature status, and extracted text for major clause categories.
- **`contract_clauses`**:
  Stores discrete clause instances with foreign key `contract_id`, `clause_type`, `risk_level`, `requires_attention`, `page_number`, `bounding_box`, and `source_method`.
- **`extracted_fields`**:
  Reuses the platform's universal provenance table to index individual contract fields with confidence scores and spatial bounding boxes for explainability.

---

## 8. REST API Endpoints

### `POST /api/v1/documents/{document_id}/extract/contract`
Executes end-to-end contract intelligence extraction on a document.

**Prerequisites:**
- Document must exist and be accessible.
- Document must have status `CLASSIFIED` or higher with predicted type `CONTRACT`. (Returns HTTP 400 otherwise).
- Document must have OCR and layout analysis results available.

**Response (HTTP 200):**
```json
{
  "document_id": "doc_p10_msa_001",
  "contract_type": "MASTER_SERVICES_AGREEMENT",
  "contract_title": "MASTER SERVICES AGREEMENT",
  "contract_number": "MSA-2026-9021",
  "parties": [
    {"name": "Acme Global Solutions Inc", "role": "Provider"},
    {"name": "Enterprise Holdings LLC", "role": "Client"}
  ],
  "effective_date": "2026-04-01",
  "expiration_date": "2028-03-31",
  "renewal_date": null,
  "notice_period": "60 days written notice",
  "notice_period_days": 60,
  "governing_law": "Delaware",
  "jurisdiction": "courts of Delaware",
  "contract_value": 750000.0,
  "currency": "USD",
  "payment_terms": "Net 30 days",
  "payment_frequency": "quarterly",
  "signature_status": "SIGNED",
  "clauses": [
    {
      "clause_type": "TERMINATION",
      "clause_text": "Either party may terminate this Agreement upon sixty (60) days prior written notice...",
      "risk_level": "LOW",
      "requires_attention": false,
      "page_number": 1,
      "bounding_box": [500, 50, 620, 950]
    }
  ],
  "overall_confidence": 0.888,
  "requires_review": false,
  "review_reasons": [],
  "missing_fields": [],
  "extraction_warnings": [],
  "processing_latency_ms": 12.4
}
```

### `GET /api/v1/documents/{document_id}/contract`
Retrieves existing stored contract extraction results, clauses, and field metadata without reprocessing.

---

## 9. Verification & Quality Metrics

Phase 10 has been comprehensively verified across both backend test suites and frontend production builds:

| Verification Stage | Suite | Result |
| :--- | :--- | :--- |
| **Unit Tests** | `tests/test_contract_extraction.py` | **12 / 12 Passed** (0.48s) |
| **End-to-End Verification** | `tests/verify_phase10_e2e.py` | **7 / 7 Passed** (MSA, NDA, Classification Gate, Dates, Reprocessing, Audit) |
| **Full Regression Suite** | `python -m pytest tests/` | **103 / 103 Passed** (All Phases 1–10, 0 regressions) |
| **Frontend Production Build** | `npm run build` | **0 Errors, 1,596 modules bundled** |
