# Human-in-the-Loop Review Queue & Reviewer Workspace (Phase 13)

## 1. Overview
The Human-in-the-Loop (HITL) Review subsystem provides a centralized, auditable triage and verification environment for high-risk, low-confidence, or non-compliant documents across **Invoices**, **Contracts**, and **Forms**.

When documents fail automated confidence checks, exhibit severe OCR degradation, violate cross-document business rules, or contain high-risk legal clauses, they are routed to the unified Review Queue. Authorized reviewers investigate evidence, perform type-safe field corrections, add notes, and approve or reject documents under strictly audited governance policies.

---

## 2. Queue Trigger & Auto-Routing Policies

Documents are evaluated against multiple risk factors. If any factor is met, the document is enqueued with an assigned priority:

| Trigger Reason | Condition | Priority | Auto-Action |
| :--- | :--- | :--- | :--- |
| **Degraded OCR** | `ocr_confidence < 0.65` | `HIGH` | Queued with OCR warning |
| **Low Classification** | Classification confidence `< 0.70` | `MEDIUM` | Queued for category review |
| **Missing Required Fields** | Invoice missing `invoice_number`, `vendor_name`, `total_amount`, or `invoice_date` | `HIGH` | Queued with missing field summary |
| **High-Risk Clauses** | Contract clauses with `requires_human_attention == True` or `risk_level == HIGH` | `HIGH` / `CRITICAL` | Queued with flagged clauses |
| **Incomplete Form** | Form `completion_status == 'INCOMPLETE'` or missing mandatory fields | `HIGH` | Queued with missing count |
| **Validation Errors** | Cross-document validation run status `ERROR` | `CRITICAL` / `HIGH` | Blocks unmitigated approval |
| **Validation Review Required** | Cross-document validation run status `REVIEW_REQUIRED` | `MEDIUM` / `HIGH` | Review recommended |

### Idempotency & Queue Deduplication
- Documents with an existing active queue item (`PENDING` or `IN_REVIEW`) are not duplicated.
- If a document is re-evaluated or re-extracted, existing items are updated with consolidated reason strings and adjusted priorities.

---

## 3. Data Architecture & Relational Models

### Database Schema (`review_queue`, `review_corrections`, `review_history`)
1. **`ReviewQueue`**
   - `id`: Primary key.
   - `document_id`: Foreign key to `Document`.
   - `document_type`: `invoice` | `contract` | `form` | `unknown`.
   - `priority`: `LOW` | `MEDIUM` | `HIGH` | `CRITICAL`.
   - `status`: `PENDING` | `IN_REVIEW` | `APPROVED` | `REJECTED`.
   - `trigger_type`: Categorical trigger identifier.
   - `reason`: Descriptive explanation for triage.
   - `confidence_score`: Snapshot of AI confidence at queue time.
   - `assigned_to_id`: Reviewer user ID (or `NULL` if pool-accessible).
   - `reviewed_by_id`: Approving or rejecting reviewer user ID.
   - `reviewed_at`: Timestamp of final determination.
   - `reviewer_comments`: Cumulative collaboration remarks.
   - `resolution_notes`: Mandatory override remarks if critical validation errors exist.
   - `rejection_reason`: Mandatory justification if rejected.

2. **`ReviewCorrection`**
   - `id`: Primary key.
   - `review_id`: Reference to `ReviewQueue`.
   - `field_name`: Corrected attribute name.
   - `original_value`: Pre-correction value.
   - `corrected_value`: Human-verified replacement value.
   - `reason`: Rationale provided by reviewer.
   - `is_training_candidate`: Flag preserving clean ground truth for subsequent MLOps fine-tuning.
   - `reviewed_by_id`: Actor applying correction.

3. **`ReviewHistory`**
   - Chronological immutable log of all review actions (`QUEUED`, `ASSIGNED`, `UNASSIGNED`, `STATUS_CHANGED`, `CORRECTION_SUBMITTED`, `COMMENT_ADDED`, `APPROVED`, `APPROVED_WITH_OVERRIDE`, `REJECTED`).
   - Captures previous status, new status, actor ID, and metadata.

---

## 4. Auditable Resolution & Safe Synchronization Rules

1. **Type-Safe Domain Entity Synchronization**:
   - Applying a field correction validates the input value against the target field type:
     - Monetary / Numeric fields (`total_amount`, `subtotal`, `tax_amount`, `unit_price`, `total_value`) must parse to valid decimals. Negative values are blocked where inappropriate.
     - Date fields (`invoice_date`, `due_date`, `effective_date`, `expiration_date`) must conform to valid ISO / calendar dates.
     - Email fields (`email`) require RFC-compliant format.
   - Validated corrections are immediately synchronized into domain tables (`InvoiceDetails`, `ContractDetails`, `FormDetails`, `ExtractedField`), keeping API queries consistent.

2. **Resolution Override Governance**:
   - If an active `ValidationRun` contains one or more `ERROR` rules, direct approval is **strictly blocked** with HTTP 400.
   - To approve, the reviewer must provide explicit `resolution_notes` (minimum 10 characters) explaining why the error condition was accepted (e.g., *“Vendor confirmed minor $0.05 rounding discrepancy”*).
   - The action is recorded as `APPROVED_WITH_OVERRIDE` in `ReviewHistory` and emitted to the immutable `AuditLog` table.

3. **Mandatory Rejection Reasons**:
   - Rejection requires an explicit `rejection_reason` (minimum 5 characters).
   - The document status is updated to `REJECTED` and audited.

---

## 5. API Endpoints

All review endpoints are authenticated and protected by RBAC permissions:
- `REVIEW_QUEUE_VIEW` (`ADMIN`, `REVIEWER`)
- `REVIEW_QUEUE_DECISION` (`ADMIN`, `REVIEWER`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/reviews` | Paginated queue items with filters (`status`, `priority`, `document_type`, `assigned_to_id`, `search`). |
| `GET` | `/api/v1/reviews/stats` | Real-time queue metrics (counts by status, priority breakdown, average confidence, corrections pool count). |
| `GET` | `/api/v1/reviews/{id}` | Comprehensive reviewer workspace payload (Document, OCR, extraction, validation, corrections, history). |
| `POST` | `/api/v1/reviews/{id}/assign` | Assign or self-assign item; transitions status to `IN_REVIEW`. |
| `POST` | `/api/v1/reviews/{id}/comment` | Append internal reviewer notes. |
| `POST` | `/api/v1/reviews/{id}/correct` | Apply type-safe field correction and update domain records. |
| `POST` | `/api/v1/reviews/{id}/approve` | Approve review item. Enforces resolution notes if validation errors exist. |
| `POST` | `/api/v1/reviews/{id}/reject` | Reject review item with mandatory rejection reason. |
| `GET` | `/api/v1/reviews/{id}/history` | Chronological activity and transition history. |
| `POST` | `/api/v1/reviews/queue/{doc_id}` | Programmatically enqueue or re-evaluate document. |

---

## 6. Frontend Components

1. **`ReviewQueuePage.tsx`** (`/reviews`):
   - Real-time KPI stat cards: Pending, In Review, Critical, Approved, Rejected, Training Corrections.
   - Search bar and dropdown filters (Status, Priority, Doc Type).
   - Data table with direct links to `/reviews/:id` and inline "Assign to Me" button.
2. **`ReviewWorkspacePage.tsx`** (`/reviews/:id`):
   - Multi-tab inspection view:
     - **Extracted Fields & Corrections**: Table of domain attributes, confidence ratings, and "Correct" action trigger.
     - **Validation Rules**: Color-coded breakdown of rule statuses and discrepancy messages.
     - **OCR Evidence Text**: Raw text viewer with page count and OCR confidence.
     - **Audit Trail**: Chronological event timeline.
   - Interactive modals:
     - Field correction modal with type verification and training candidate toggle.
     - Approval modal with conditional resolution override requirement.
     - Rejection modal with mandatory justification.
