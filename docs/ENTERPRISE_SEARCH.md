# Enterprise Document Search

## 1. Overview & Architecture

The **Enterprise Document Search** engine provides database-backed full-text search, multi-attribute faceted filtering, contextual snippet extraction, and strict row-level Role-Based Access Control (RBAC) across all processed document types—including invoices, legal contracts, and structured government/business forms.

```
                      ┌────────────────────────────────────────┐
                      │   Frontend / API Search Client         │
                      │  POST /api/v1/search (or GET facets)   │
                      └───────────────────┬────────────────────┘
                                          │
                                          ▼
                      ┌────────────────────────────────────────┐
                      │       SearchService (FastAPI)          │
                      │  - Role Scoping (Employee vs Enterprise)│
                      │  - LIKE Wildcard Sanitization (\, %, _)│
                      │  - Contextual Snippet Extraction       │
                      └───────────────────┬────────────────────┘
                                          │
        ┌─────────────────────────────────┼────────────────────────────────┐
        ▼                                 ▼                                ▼
┌────────────────┐               ┌────────────────┐               ┌────────────────┐
│   Document     │               │ Classification │               │  ReviewQueue   │
│ - metadata     │               │ - predicted_type│              │ - status       │
│ - ocr_raw_text │               │ - confidence   │               │ - priority     │
│ - uploader_id  │               └────────────────┘               └────────────────┘
└───────┬────────┘
        │ Outer Joins & Subqueries
        ├────────────────────────────────┬────────────────────────────────┐
        ▼                                ▼                                ▼
┌────────────────┐               ┌────────────────┐               ┌────────────────┐
│ InvoiceDetails │               │ContractDetails │               │  FormDetails   │
│ - vendor_name  │               │ - contract_title│              │ - form_name    │
│ - total_amount │               │ - contract_value│              │ - person_name  │
│ - line_items   │               │ - clauses      │               │ - organization │
└────────────────┘               └────────────────┘               └────────────────┘
```

### Key Architectural Characteristics
- **Zero Indexing Latency**: Built directly upon relational models and OCR storage, documents are searchable immediately upon ingestion and extraction without eventual-consistency lags.
- **Multi-Modal Text Scans**: Single keyword queries simultaneously search document metadata, OCR raw text streams, extracted business entities, invoice line item tables, contract clauses, and structured form fields.
- **High-Speed SQL Composition**: Employs SQLAlchemy outer joins and targeted subqueries to achieve sub-50ms typical search latency without external search clusters.

---

## 2. Query Capabilities & Full-Text Search

### 2.1 Keyword Search Fields
When a user provides a search query `q` (or `query`), the engine searches across:
- **Document Metadata**: Original filename, storage filename, unique document ID (`document_id`).
- **Raw OCR Streams**: Full transcribed OCR text (`ocr_raw_text`) across all pages.
- **Invoices**: Vendor name, customer name, invoice number, vendor address, and individual line item descriptions (`InvoiceLineItem.description`).
- **Contracts**: Contract title, contract identifier, contracting parties JSON, contract summary, and clause text (`ContractClause.clause_text`).
- **Forms**: Form name, form type, person/applicant name, organization name, email, and address.

### 2.2 SQL Wildcard Injection Defense
Search terms containing wildcard characters (`%`, `_`, `\`) are escaped via `escape_like_string`:
```python
def escape_like_string(val: str) -> str:
    return val.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
```
This guarantees that literal queries like `50% discount` or `contract_v2.pdf` match exact substrings rather than triggering accidental database-wide wildcards.

### 2.3 Contextual Snippets & Match Provenance
Every matching result item includes:
- `matched_fields`: List of specific fields that triggered the match (e.g. `["original_filename", "vendor_name"]`, `["line_items"]`, `["clause:confidentiality"]`).
- `snippet`: A contextual excerpt (~140 characters) surrounding the matched term with highlighted boundaries:
  > *“...confidentiality Agreement between Enterprise Corp and Apex Cyber Solutions. Total Contract Ceiling: $250,000.00 USD...”*

---

## 3. Advanced Faceted Filtering

Search queries support composable filters across numeric, date, and categorical attributes:

| Filter Parameter | Type | Description | Domain Scope |
| :--- | :--- | :--- | :--- |
| `q` / `query` | string | Full-text keywords across OCR and extracted entities | Universal |
| `document_type` | enum | Filter by category: `invoice`, `contract`, `form`, `unknown`, `all` | Universal |
| `status` | string | Processing state: `PROCESSED`, `REVIEW_REQUIRED`, `APPROVED`, etc. | Universal |
| `review_status` | string | Human review state: `PENDING`, `IN_REVIEW`, `APPROVED`, `REJECTED` | Review Queue |
| `vendor_name` | string | Vendor name substring matching | Invoices |
| `counterparty` | string | Contract counterparty or party name substring | Contracts |
| `person_name` | string | Individual applicant or authorized person name | Forms & Contracts |
| `currency` | string | Currency code (e.g., `USD`, `INR`, `EUR`, `GBP`) | Invoices & Contracts |
| `min_amount` | float | Minimum monetary amount (`total_amount` or `contract_value`) | Invoices & Contracts |
| `max_amount` | float | Maximum monetary amount | Invoices & Contracts |
| `date_from` / `date_to` | date | Business date range (`invoice_date`, `effective_date`, `form_date`) | Universal |
| `due_date_from` / `due_date_to` | date | Invoice payment due date range | Invoices |
| `expiration_from` / `expiration_to` | date | Contract expiration date range | Contracts |
| `min_confidence` / `max_confidence` | float | Model confidence bounds (0.0 to 1.0) | Universal |
| `has_pii` | boolean | Filter documents containing detected PII | PII Pipeline |

---

## 4. Row-Level RBAC & Zero-Leakage Defense

Access control is strictly enforced at the database query boundary before any text matching or snippet evaluation takes place:

### Access Rules
1. **EMPLOYEE Role**:
   - Strictly restricted to documents where `Document.uploader_id == current_user.id`.
   - Cannot see, search, or infer the existence of documents uploaded by other employees.
   - Searching for entities belonging to other users returns `0` results.
   - Facet counts aggregate strictly over their own accessible documents.
2. **ADMIN, REVIEWER, AUDITOR Roles**:
   - Granted enterprise-wide search visibility across all documents.
   - Audit logs track all search activities and administrative queries.

---

## 5. API Endpoints

### 5.1 POST `/api/v1/search` & POST `/api/search`
Primary structured search endpoint.

**Request Example:**
```json
{
  "q": "Quantum Compute",
  "document_type": "invoice",
  "min_amount": 5000.0,
  "currency": "USD",
  "page": 1,
  "page_size": 20,
  "sort_by": "amount",
  "sort_order": "desc"
}
```

**Response Example:**
```json
{
  "total": 1,
  "page": 1,
  "page_size": 20,
  "total_pages": 1,
  "query": "Quantum Compute",
  "applied_filters": {
    "query": "Quantum Compute",
    "document_type": "invoice",
    "currency": "USD"
  },
  "search_latency_ms": 12.4,
  "items": [
    {
      "id": 14,
      "document_id": "doc_inv_alice_001",
      "original_filename": "TechSupply_Hardware_Invoice_2026.pdf",
      "filename": "invoice_techsupply_001.pdf",
      "file_type": "application/pdf",
      "file_size_bytes": 24500,
      "status": "PROCESSED",
      "document_type": "invoice",
      "confidence": 0.99,
      "created_at": "2026-10-02T16:30:00Z",
      "uploader_id": 3,
      "has_pii": false,
      "matched_fields": ["line_items"],
      "snippet": "Line Item: ...Quantum Compute Edge Node v4 (Qty: 2.0)...",
      "link_url": "/documents/doc_inv_alice_001",
      "vendor_name": "TechSupply Inc",
      "customer_name": "Enterprise Corp",
      "amount": 8450.00,
      "currency": "USD",
      "business_date": "2026-09-20",
      "due_date": "2026-10-20",
      "review_status": null,
      "domain_data": {
        "vendor_name": "TechSupply Inc",
        "invoice_number": "TS-9921",
        "total_amount": 8450.00,
        "currency": "USD"
      }
    }
  ]
}
```

### 5.2 GET `/api/v1/search` & GET `/api/search`
Query-parameter variant for browser address bar sharing and direct links.
```
GET /api/v1/search?q=Nordic&document_type=form&page=1&page_size=10
```

### 5.3 GET `/api/v1/search/facets` & GET `/api/search/facets`
Retrieves aggregated document counts by type, status, available currencies, and monetary bounds, strictly scoped to the requesting user's authorization.

**Response Example:**
```json
{
  "total_documents": 4,
  "document_types": {
    "invoice": 2,
    "contract": 1,
    "form": 1
  },
  "statuses": {
    "PROCESSED": 3,
    "REVIEW_REQUIRED": 1
  },
  "currencies": ["INR", "USD"],
  "min_amount": 8450.0,
  "max_amount": 350000.0
}
```

---

## 6. Frontend Workspace

The search interface is located at `/search` and integrates:
1. **Interactive Query Bar**: Live keyboard search with instant clear and debounce support.
2. **Dynamic Facet Badges**: Real-time summary chips displaying document counts per type and currency.
3. **Collapsible Filter Panel**: Granular controls for processing statuses, review states, vendors, counterparties, currencies, amount ranges, dates, and PII filters.
4. **Sort Dropdown & Order Toggle**: Allows sorting by Upload Date (`created_at`), Monetary Amount (`amount`), Filename (`original_filename`), Confidence Score (`confidence`), or Business Date (`date`) in ascending or descending order.
5. **Rich Document Cards**: Category icons, match tags (`matched: vendor_name`, `matched: ocr_raw_text`), contextual snippets, direct business stats (Amounts, Entities, Dates), and one-click navigation to `/documents/:document_id`.
6. **Accessible Pagination**: Full pagination controls with item counts and total pages.

---

## 7. Verification & Testing

- **Backend Unit & Service Suite**: `tests/test_search.py` (9 tests covering LIKE escaping, schema validation, multi-field matching, numeric/date ranges, role scoping, facets, and API endpoints).
- **End-to-End Verification**: `tests/verify_phase15_e2e.py` (20 assertions across 7 test suites verifying multi-domain queries, nested line items, clause snippets, employee isolation, zero data leaks, facets scoping, and performance latency).
- **Regression Suite**: Full platform test suite passing **159/159** tests with zero failures.
- **Frontend Build**: Verified via `npm run build` with clean TypeScript and JSX compilation.
