# Invoice Information Extraction Engine (Phase 9)

## 1. Executive Summary

Phase 9 implements the **Invoice Information Extraction Engine** for the Enterprise Document Intelligence Platform. Operating on the OCR tokens produced in Phase 6, document classifications from Phase 7, and spatial layout structures reconstructed in Phase 8, this service extracts structured, standardized invoice data from uploaded enterprise documents.

The invoice extraction engine incorporates:
- **Strict Classification Gate**: Enforces that only documents verified as `INVOICE` can undergo invoice extraction (rejecting contracts, forms, or unclassified documents with HTTP 400).
- **Comprehensive Field Coverage**: Extracts `invoice_number`, `vendor_name`, `vendor_address`, `customer_name`, `customer_address`, `invoice_date`, `due_date`, `subtotal`, `tax_amount`, `total_amount`, `currency`, `payment_terms`, and line items.
- **Tabular Line Item Parsing**: Maps rows and columns from detected `TableRegion` structures into discrete `item_description`, `quantity`, `unit_price`, `tax`, and `line_total` records with mathematical cross-validation.
- **Evidence-Based Confidence Scoring**: Calibrates field-level confidence based on OCR certainty, layout spatial proximity, regex conformity, and cross-field arithmetic consistency ($subtotal + tax = total$).
- **Human-in-the-Loop Review Flagging**: Automatically flags extractions with overall confidence $< 0.75$, missing critical fields, or arithmetic discrepancies as `REVIEW_REQUIRED`.
- **Database Persistence**: Fully populates `invoice_details`, `invoice_line_items`, and `extracted_fields` with spatial bounding box traceability.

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
|  - Classification Gate: Must be classified as 'INVOICE' (400 if non-invoice)|
|  - OCR Availability: Must have raw text / OCR results                       |
|  - Layout Structure: Loads DocumentLayoutResult (auto-triggers if missing)  |
+-----------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                             InvoiceExtractor Engine                         |
|  1. Metadata Extraction (Key-Value Pairs & Structural Zoning)               |
|     - invoice_number, vendor_name, vendor_address, customer_name            |
|     - invoice_date, due_date (ISO 8601 YYYY-MM-DD normalization)            |
|     - subtotal, tax_amount, total_amount, currency (ISO 4217)               |
|     - payment_terms (Net 30, Due on receipt, etc.)                         |
|  2. Line Items Extraction (LineItemsExtractor)                              |
|     - Maps TableRegion column roles (description, qty, rate, amount)        |
|     - Fallback spatial line parsing in line_items_zone                      |
|     - Arithmetic cross-validation (qty * unit_price == line_total)          |
+-----------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                     Confidence Scorer & Review Evaluator                    |
|  - Subtotal + Tax == Total Amount validation (+5% boost or mismatch penalty)|
|  - Line items sum == Subtotal validation                                    |
|  - Critical fields check: invoice_number, total_amount, invoice_date        |
|  - Overall Confidence weighted aggregation against threshold (0.75)         |
+-----------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                                Persistence                                  |
|  - invoice_details: Master record with ISO dates & decimal totals           |
|  - invoice_line_items: Granular item rows with calculated totals            |
|  - extracted_fields: Field-level provenance, confidence, and bounding boxes  |
|  - audit_logs: INVOICE_EXTRACTION_EXECUTED record                           |
|  - documents.status: Updated to EXTRACTION_COMPLETED                         |
+-----------------------------------------------------------------------------+
```

---

## 3. Modular Service Architecture

The invoice extraction module is decoupled and located under `backend/app/services/extraction/`:

```
backend/app/services/extraction/
├── __init__.py                # Package exports
├── base.py                    # BaseExtractor abstract class
├── service.py                 # InvoiceExtractionService orchestrator
└── invoice/
    ├── __init__.py            # Invoice package exports
    ├── base.py                # ExtractedFieldValue, ExtractedLineItem, InvoiceExtractionResult
    ├── preprocessing.py       # Currency, date (ISO), and monetary amount normalizers
    ├── field_extractors.py    # Dedicated extractors for invoice header & summary fields
    ├── line_items.py          # TableRegion column mapper & spatial line item parser
    ├── confidence.py          # Evidence-based confidence scorer and review-flagging
    └── extractor.py           # Main InvoiceExtractor pipeline
```

---

## 4. Extracted Fields & Data Normalization

| Field Name | Extraction Source | Normalization / Type | Validation Rule |
| :--- | :--- | :--- | :--- |
| `invoice_number` | Key-value pairs (`invoice #`, `inv no`), metadata zone | `string` (alphanumeric) | Minimum length 2, non-generic title |
| `vendor_name` | Layout `vendor_zone`, corporate entity regex (`Inc`, `LLC`) | `string` | Cleans prefixes (`Vendor:`, `From:`) |
| `vendor_address` | Layout `vendor_zone` address heuristics, street/zip regex | `string` | Address tokens or City/State/ZIP format |
| `customer_name` | Key-value pairs (`Bill To:`, `Customer:`, `Sold To:`) | `string` | Cleans label prefixes |
| `invoice_date` | Key-value pairs (`Invoice Date:`), regex | `date` (`YYYY-MM-DD`) | Multiple format parsing to ISO date |
| `due_date` | Key-value pairs (`Due Date:`, `Payment Due:`), regex | `date` (`YYYY-MM-DD`) | Multiple format parsing to ISO date |
| `subtotal` | Key-value pairs (`Subtotal:`), totals zone | `Numeric(14, 2)` float | Strips symbols, commas, decimals |
| `tax_amount` | Key-value pairs (`Tax:`, `VAT:`, `GST:`), totals zone | `Numeric(14, 2)` float | Strips percentage labels, commas |
| `total_amount` | Key-value pairs (`Total Amount:`, `Grand Total:`) | `Numeric(14, 2)` float | Cross-validated against subtotal + tax |
| `currency` | Currency symbols (`$`, `€`, `£`, `₹`) and codes (`USD`, `INR`) | `string` (ISO 4217) | Standard 3-letter currency code |
| `payment_terms` | Key-value pairs (`Terms:`), regex (`Net \d+`, `Due on receipt`) | `string` | Cleaned terms string |
| `line_items` | `TableRegion` column detection / spatial line clustering | `List[InvoiceLineItem]` | Arithmetic verification: $qty \times rate = amount$ |

---

## 5. Confidence Scoring & Review Evaluation Formulas

### 5.1 Field Weighting Matrix
The overall document extraction confidence $C_{doc}$ is calculated as a weighted sum over critical invoice fields:

$$C_{doc} = \frac{\sum_{i} w_i \cdot c_i}{\sum_{i} w_i}$$

| Field | Weight ($w_i$) |
| :--- | :--- |
| `invoice_number` | 0.20 |
| `total_amount` | 0.20 |
| `invoice_date` | 0.15 |
| `vendor_name` | 0.15 |
| `subtotal` | 0.10 |
| `tax_amount` | 0.05 |
| `line_items` | 0.15 |

### 5.2 Cross-Field Consistency Checks
1. **Totals Consistency**:
   $$\Delta_{totals} = |(\text{subtotal} + \text{tax\_amount}) - \text{total\_amount}|$$
   - If $\Delta_{totals} \le 0.05$: Boost subtotal, tax, and total confidence by $+0.05$.
   - If $\Delta_{totals} > 0.05$: Trigger `requires_review = True`, apply $-0.15$ penalty to total confidence, record discrepancy explanation.

2. **Line Items Consistency**:
   $$\Delta_{items} = |\sum \text{line\_total} - \text{subtotal}|$$
   - If $\Delta_{items} \le 0.05$: Boost line items confidence by $+0.05$.

3. **Threshold Gate**:
   - If $C_{doc} < 0.75$, document is flagged for review: `requires_review = True`.
   - If any critical field (`invoice_number`, `total_amount`, `invoice_date`) has $c_i < 0.75$ or is missing: `requires_review = True`.

---

## 6. REST API Endpoints

### 6.1 `POST /api/documents/{id}/extract/invoice`
Triggers full invoice information extraction pipeline.

**Prerequisites**:
- Document must be classified as `INVOICE` (returns 400 Bad Request otherwise).
- Document must have OCR processed text (returns 400 Bad Request otherwise).
- Document layout analysis is loaded or auto-executed.

**Response Structure (`InvoiceExtractionResponse`)**:
```json
{
  "document_id": "doc_9f81a7b2c3d4",
  "status": "EXTRACTION_COMPLETED",
  "invoice_details": {
    "id": 1,
    "document_id": 1,
    "invoice_number": "INV-2026-7891",
    "vendor_name": "Acme Global Technologies Inc",
    "vendor_address": "100 Silicon Way, San Jose, CA 95134",
    "customer_name": "Pinnacle Financial Enterprises",
    "invoice_date": "2026-09-28",
    "due_date": "2026-10-28",
    "subtotal": 7300.0,
    "tax_amount": 730.0,
    "total_amount": 8030.0,
    "currency": "USD",
    "payment_terms": "Net 30 Days",
    "is_overdue": false,
    "line_items": [
      {
        "id": 1,
        "line_number": 1,
        "description": "Cloud Architecture Service",
        "quantity": 10.0,
        "unit_price": 150.0,
        "line_total": 1500.0,
        "tax_rate": null
      }
    ]
  },
  "line_items": [...],
  "extracted_fields": [
    {
      "id": 1,
      "field_name": "invoice_number",
      "field_value": "INV-2026-7891",
      "raw_value": "Invoice Number: INV-2026-7891",
      "data_type": "string",
      "confidence": 0.98,
      "page_number": 1,
      "bounding_box": "[60.0, 90.0, 280.0, 110.0]"
    }
  ],
  "field_confidence": {
    "invoice_number": 0.98,
    "total_amount": 0.99,
    "subtotal": 0.98,
    "line_items": 0.96
  },
  "overall_confidence": 0.962,
  "requires_review": false,
  "review_reasons": [],
  "extraction_latency_ms": 14.8,
  "created_at": "2026-09-28T12:00:00Z"
}
```

### 6.2 `GET /api/documents/{id}/extraction`
Retrieves existing stored extraction results for a document.

---

## 7. Frontend Integration

`DocumentDetailPage.tsx` integrates the Invoice Extraction Card:
1. **Pipeline Lifecycle Step 5**: Displays extraction state, line items count, overall confidence, and latency.
2. **Action Header**: "Extract Invoice" action button (enabled for invoice documents).
3. **Quality & Review Banner**: Real-time confidence badge and human review warning alerts when discrepancy or low confidence is detected.
4. **Three Dedicated Views**:
   - **Overview & Metadata**: Structured card grid for invoice number, vendor, customer, dates, payment terms, and monetary totals.
   - **Line Items Table**: Paginated/scrollable line items table with description, quantity, rate, amount, and row confidence.
   - **Field Provenance**: Transparent explainability table displaying field name, normalized value, confidence score, and bounding boxes.
