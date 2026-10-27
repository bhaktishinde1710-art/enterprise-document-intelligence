# Enterprise Document Intelligence Platform — Audit Logging & Compliance Traceability (Phase 17)

## 1. Executive Summary

Phase 17 enhances and unifies compliance audit logging across the Enterprise Document Intelligence Platform. It establishes a centralized, tamper-evident activity stream that records critical authentication, document lifecycle, extraction, validation, human correction, PII redaction, deadline management, search, and configuration events.

Audit events enforce strict metadata sanitization (zero passwords, tokens, API keys, or raw secrets), record before/after states for human-in-the-loop corrections, enforce application-level append-only immutability, and restrict access exclusively to authorized governance roles (`ADMIN` and `AUDITOR`).

---

## 2. Core Architecture & Immutability Model

```
       +-----------------------------------------------------------+
       |                  Enterprise Platform Events                |
       |  (Auth, Upload, OCR, Review, PII, Search, Deadlines, Admin)|
       +-----------------------------+-----------------------------+
                                     |
                                     v
       +-----------------------------------------------------------+
       |                       AuditService                         |
       |  - Metadata Sanitization (Scrub passwords, tokens, secrets)|
       |  - Actor Resolution (User ID + Actor Username)            |
       |  - Structured Outcomes (SUCCESS, FAILURE, DENIED, ERROR)  |
       |  - Correlation & Request Tracking                         |
       +-----------------------------+-----------------------------+
                                     |
                                     v
       +-----------------------------------------------------------+
       |               AuditLog Model (PostgreSQL / SQLite)        |
       |                                                           |
       |  ORM Immutability Event Listeners:                         |
       |    - before_update -> PermissionError (Append-Only)        |
       |    - before_delete -> PermissionError (Append-Only)        |
       |                                                           |
       |  HTTP API Controls:                                       |
       |    - PUT /api/v1/audit-logs/{id}    -> 405 Method Not Allowed|
       |    - DELETE /api/v1/audit-logs/{id} -> 405 Method Not Allowed|
       +-----------------------------+-----------------------------+
                                     |
                                     v
       +-----------------------------------------------------------+
       |                  Audit Query & Visualization              |
       |  - Granular Filters (Action, Actor, Outcome, Resource)    |
       |  - RBAC Enforcement (Permission.AUDIT_LOG_VIEW)           |
       |  - Frontend Activity Stream & Payload Inspector Modal     |
       +-----------------------------------------------------------+
```

---

## 3. Comprehensive Event Taxonomy

The platform standardizes event names under `AuditEvent` (`app.services.audit`):

| Category | Event Name | Resource Type | Description & Captured Metadata |
| :--- | :--- | :--- | :--- |
| **Authentication** | `USER_REGISTRATION` | `USER` | New operator or employee registration (email, role). |
| | `USER_LOGIN` | `USER` | Successful JWT token issuance (email, role, client IP). |
| | `USER_LOGIN_FAILED` | `USER` | Failed login attempt (identifier, outcome: `FAILURE`/`DENIED`, reason). |
| | `USER_LOGOUT` | `USER` | Session termination and token invalidation acknowledgment. |
| **Document Lifecycle**| `DOCUMENT_UPLOADED` | `document` | Document ingestion (filename, byte size, hash, MIME type). |
| | `DOCUMENT_VIEWED` | `document` | Document metadata and scan access by authorized users. |
| | `DOCUMENT_DOWNLOADED` | `document` | Raw file binary retrieval or export. |
| | `DOCUMENT_DELETED` | `document` | Document purge by authorized administrator. |
| **Processing & OCR** | `OCR_STARTED` | `document` | PaddleOCR pipeline initialization. |
| | `OCR_COMPLETED` | `document` | Successful text and bounding box extraction (page count, confidence, time). |
| | `OCR_FAILED` | `document` | Extraction failure with error reason. |
| | `CLASSIFICATION_RUN` | `document` | Document classification (predicted type, confidence score). |
| **Extraction** | `INVOICE_EXTRACTION` | `document` | Structured invoice field extraction (vendor, total, line items count). |
| | `CONTRACT_EXTRACTION` | `document` | Contract clause and commercial terms extraction. |
| | `FORM_EXTRACTION` | `document` | Form field key-value pair extraction. |
| **Validation** | `VALIDATION_RUN` | `document` | Deterministic cross-document consistency checks executed. |
| **PII & Privacy** | `PII_DETECTION_RUN` | `document` | PII scan executed (counts by category, uncertain count; **no raw PII**). |
| | `PII_REDACTION_GENERATED` | `document` | Redacted PDF/image preview generated. |
| | `PII_REDACTION_VERIFIED` | `document` | Human reviewer confirmed redaction accuracy. |
| **Human Review** | `REVIEW_ENQUEUED` | `review_queue` | Document queued for human review due to low confidence or errors. |
| | `REVIEW_ASSIGNED` | `review_queue` | Review item assigned to human reviewer. |
| | `REVIEW_COMMENT_ADDED` | `review_queue` | Reviewer notes or clarification comments logged. |
| | `REVIEW_CORRECTION_SUBMITTED` | `document_field` | **Field correction with before/after state** (`field_name`, `original_value`, `corrected_value`, `reason`). |
| | `REVIEW_APPROVED` | `review_queue` | Review resolution approved. |
| | `REVIEW_REJECTED` | `review_queue` | Review resolution rejected with mandatory detailed rationale. |
| **Deadlines & Alerts**| `DEADLINE_SWEEP_EXECUTED` | `system` | Background deadline verification sweep run. |
| | `NOTIFICATION_DISPATCHED` | `notification` | In-app alert or email dispatched. |
| | `DEADLINE_COMPLETED` | `document` | Document deadline acknowledged / completed. |
| **Search & Admin** | `SEARCH_QUERY_EXECUTED` | `search` | Sensitive queries (e.g., `has_pii=True`, `person_name`) logged with filters and match counts. |
| | `SYSTEM_CONFIGURATION_UPDATED` | `system_settings`| Administrative setting changes (e.g. reminder intervals, alert preferences). |

---

## 4. Metadata Sanitization & Zero Secret Leakage

To prevent security vulnerabilities from credential exposure in compliance logs:
- `sanitize_audit_metadata` recursively scrubs all nested dictionaries and lists.
- Prohibited key substrings (`password`, `token`, `secret`, `authorization`, `api_key`, `access_token`, `refresh_token`, `private_key`, `credit_card`, `ssn`) are replaced with `"[REDACTED]"`.
- Plaintext JWT token patterns (`^[A-Za-z0-9-_]+\.[A-Za-z0-9-_]+\.[A-Za-z0-9-_]+$`) are sanitized to `"[REDACTED_JWT_TOKEN]"`.
- Raw PII values are omitted from PII detection logs, preserving category counts without storing personal identifiers in logs.

---

## 5. Immutability & Anti-Tampering Controls

1. **ORM Layer Listeners**:
   - SQLAlchemy `@event.listens_for(AuditLog, "before_update")` raises `PermissionError("AuditLog records are append-only and cannot be updated.")`.
   - SQLAlchemy `@event.listens_for(AuditLog, "before_delete")` raises `PermissionError("AuditLog records are append-only and cannot be deleted.")`.
2. **API Endpoint Layer**:
   - Explicit `DELETE /api/v1/audit-logs/{id}` and `PUT /api/v1/audit-logs/{id}` endpoints return `HTTP 405 Method Not Allowed`.
3. **Database Layer**:
   - In production PostgreSQL environments, audit tables are protected via append-only grants (`GRANT INSERT, SELECT ON audit_logs TO app_user; REVOKE UPDATE, DELETE ON audit_logs FROM app_user;`).

---

## 6. Role-Based Access Control (RBAC)

Access to the audit logging subsystem is governed by `Permission.AUDIT_LOG_VIEW`:

| Role | Access to `/api/v1/audit-logs` | Justification |
| :--- | :---: | :--- |
| **`ADMIN`** | ✅ Allowed | Complete system governance, security monitoring, and operational auditing. |
| **`AUDITOR`** | ✅ Allowed | Independent compliance oversight, data integrity verification, regulatory inspection. |
| **`REVIEWER`** | ❌ 403 Forbidden | Restricted from viewing system-wide security trails and other reviewers' actions. |
| **`EMPLOYEE`** | ❌ 403 Forbidden | Restricted from viewing enterprise audit metadata. |
| **Anonymous** | ❌ 401 Unauthorized | Authentication required. |

---

## 7. REST API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/audit-logs` | Paginated query with filters by actor, action, resource, outcome, date range, and search. |
| `GET` | `/api/v1/audit-logs/summary` | Telemetry breakdown: total events, outcomes count, top actions, recent failures. |
| `GET` | `/api/v1/audit-logs/{id}` | Detailed inspection of a specific audit log record. |
| `DELETE` | `/api/v1/audit-logs/{id}` | Explicit `405 Method Not Allowed` safeguard against log deletion. |
| `PUT` | `/api/v1/audit-logs/{id}` | Explicit `405 Method Not Allowed` safeguard against log tampering. |

*Note: Backward-compatible route aliases `/api/audit-logs/*` are also provided.*

---

## 8. Frontend Audit Trail Viewer

Implemented in [`frontend/src/pages/audit/AuditLogsPage.tsx`](file:///d:/EnterpriseDocumentPlatform/enterprise-document-intelligence/frontend/src/pages/audit/AuditLogsPage.tsx):
- **Summary KPI Cards**: Real-time counts for Total Events, Successful Actions, Failures & Denied, and Top Event Types.
- **Filter Toolbar**: Multi-attribute dropdowns for Action, Outcome (`SUCCESS`, `FAILURE`, `DENIED`), Resource Type, Date pickers, and keyword search.
- **Audit Table**: Formatted timestamps, color-coded outcome pills, actor badges, resource IDs, and correlation pills.
- **Payload Inspector Modal**: Prettified JSON view showing sanitized event parameters and before/after values for corrections.
- **Pagination Controls**: Previous/Next navigation with item counts.

---

## 9. Assumptions, Storage & Retention

- **Storage Model**: Relational storage in PostgreSQL (`audit_logs` table) with SQLite in-memory test compatibility.
- **Retention Strategy**: Audit logs are intended for 7-year regulatory retention (SOX, HIPAA, GDPR). Archival to WORM (Write Once Read Many) cold cloud storage (e.g., AWS S3 Object Lock or Google Cloud Storage Bucket Lock) should be scheduled via database replication or streaming pipelines.
- **Known Gaps / Future Work**: Hardware-enforced tamper-proofing (HSM cryptographic log chaining or blockchain notarization) can be layered on top of the current application and database controls in future compliance milestones.
