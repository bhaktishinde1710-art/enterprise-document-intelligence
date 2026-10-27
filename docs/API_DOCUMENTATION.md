# Enterprise Document Intelligence Platform — REST API Reference

## 1. Overview & Interactive Documentation

The platform provides a comprehensive RESTful API built with FastAPI. All endpoints adhere to standard HTTP verbs, status codes, and JSON serialization.

- **OpenAPI Swagger UI**: `http://localhost:8000/api/v1/docs` (or via frontend proxy: `http://localhost:3000/api/v1/docs`)
- **Redoc Interactive UI**: `http://localhost:8000/api/v1/redoc`
- **Base API Prefix**: `/api/v1`

---

## 2. Authentication & Headers

Protected endpoints require a JSON Web Token (JWT) passed in the `Authorization` header:

```http
Authorization: Bearer <jwt_access_token>
```

Tokens are obtained by authenticating against `POST /api/v1/auth/login`.

### Common Error Responses
| HTTP Code | Reason | Example Response Body |
| :---: | :--- | :--- |
| **400** | Bad Request (validation failure, invalid file) | `{"detail": "Uploaded file is empty (0 bytes)."}` |
| **401** | Unauthorized (missing/expired token) | `{"detail": "Could not validate credentials or token missing."}` |
| **403** | Forbidden (insufficient RBAC permissions) | `{"detail": "Operation not permitted for current user role."}` |
| **404** | Not Found (resource ID does not exist) | `{"detail": "Document 'doc_123' not found."}` |
| **409** | Conflict (concurrency lock active) | `{"detail": "Another retraining job is already in progress."}` |
| **422** | Unprocessable Content (Pydantic schema error) | `{"detail": [{"loc": ["body", "email"], "msg": "value is not a valid email address"}]}` |

---

## 3. Core Endpoints Reference

### A. Health & Operational Probes
| Method | Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Top-level liveness probe; verifies process status and system timestamp |
| `GET` | `/ready` | Public | Top-level readiness probe; verifies database connectivity |
| `GET` | `/metrics` | Public / Scraper | Prometheus metrics exposition format |

---

### B. Authentication & RBAC (`/api/v1/auth`)
| Method | Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register` | Public | Register a new user (`email`, `username`, `password`, `full_name`, `role`) |
| `POST` | `/api/v1/auth/login` | Public | Authenticate credentials via OAuth2 form or JSON; returns JWT access token |
| `GET` | `/api/v1/auth/me` | Authenticated | Retrieve current user profile and permission scopes |
| `POST` | `/api/v1/auth/logout` | Authenticated | Invalidate client session state |

---

### C. Document Processing & Ingestion (`/api/v1/documents`)
| Method | Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/documents/upload` | `ADMIN`, `EMPLOYEE` | Multipart upload (PDF, PNG, JPG $\le$ 25MB); validates magic bytes |
| `GET` | `/api/v1/documents` | Authenticated | List documents with pagination, status filters, and search terms |
| `GET` | `/api/v1/documents/{id}` | Authenticated | Retrieve document metadata, processing status, and linked extractions |
| `GET` | `/api/v1/documents/{id}/file`| Authenticated | Stream / download original document binary |
| `DELETE`| `/api/v1/documents/{id}` | `ADMIN`, Uploader | Delete document and cascade child records from disk and DB |
| `POST` | `/api/v1/documents/{id}/ocr` | `ADMIN`, `EMPLOYEE` | Run OCR pipeline and generate layout tokens |
| `POST` | `/api/v1/documents/{id}/classify` | `ADMIN`, `EMPLOYEE` | Run ML document classification (Invoice, Contract, Form) |
| `POST` | `/api/v1/documents/{id}/extract` | `ADMIN`, `EMPLOYEE` | Run extraction engine matching predicted document category |
| `POST` | `/api/v1/documents/{id}/validate`| `ADMIN`, `EMPLOYEE` | Execute deterministic business rules and math verification |

---

### D. Human-in-the-Loop Review Queue (`/api/v1/reviews`)
| Method | Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/reviews` | `ADMIN`, `REVIEWER` | List pending review items filtered by priority and category |
| `GET` | `/api/v1/reviews/{id}` | `ADMIN`, `REVIEWER` | Retrieve review workspace details, fields, and confidence scores |
| `POST` | `/api/v1/reviews/{id}/approve` | `ADMIN`, `REVIEWER` | Approve document with reviewer corrections and audit notes |
| `POST` | `/api/v1/reviews/{id}/reject` | `ADMIN`, `REVIEWER` | Reject document with mandatory rejection rationale |

---

### E. Privacy & PII Protection (`/api/v1/documents/{id}/pii`)
| Method | Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/documents/{id}/pii/detect` | `ADMIN`, `REVIEWER` | Detect PII entities (email, phone, SSN, financial) with bounding boxes |
| `GET` | `/api/v1/documents/{id}/pii` | `ADMIN`, `REVIEWER` | List PII findings and mask previews |
| `POST` | `/api/v1/documents/{id}/pii/redact` | `ADMIN`, `REVIEWER` | Generate non-destructive redacted visual artifact |

---

### F. Enterprise Search & Deadlines (`/api/v1/search`, `/api/v1/deadlines`, `/api/v1/notifications`)
| Method | Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/search` | Authenticated | Full-text & faceted search (query, document type, date range, status) |
| `GET` | `/api/v1/deadlines` | Authenticated | Retrieve upcoming, overdue, and completed invoice/contract deadlines |
| `GET` | `/api/v1/notifications` | Authenticated | List in-app notifications and unread counts for current user |
| `PATCH`| `/api/v1/notifications/{id}/read`| Authenticated | Mark specific notification as read |

---

### G. Audit Logs & Compliance Traceability (`/api/v1/audit-logs`)
| Method | Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/audit-logs` | `ADMIN`, `AUDITOR` | Query immutable audit events with actor, action, and date filters |
| `GET` | `/api/v1/audit-logs/summary` | `ADMIN`, `AUDITOR` | Aggregated compliance statistics and failure rates |
| `GET` | `/api/v1/audit-logs/{id}` | `ADMIN`, `AUDITOR` | Retrieve individual audit event detail |

---

### H. Model Registry, Drift & Retraining (`/api/v1/models`, `/api/v1/drift`, `/api/v1/retraining`)
| Method | Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/models` | `ADMIN` | List registered ML models and active versions |
| `GET` | `/api/v1/drift/dashboard` | `ADMIN`, `AUDITOR` | Retrieve PSI, KS test statistics, and drift alerts |
| `POST` | `/api/v1/retraining/trigger` | `ADMIN` | Trigger reproducible retraining pipeline on versioned dataset |
| `GET` | `/api/v1/retraining/jobs` | `ADMIN` | List retraining job lifecycle states and evaluation metrics |
| `POST` | `/api/v1/retraining/jobs/{id}/approve` | `ADMIN` | Promote evaluated candidate model to `ACTIVE` production status |
| `POST` | `/api/v1/retraining/rollback` | `ADMIN` | Rollback active model to designated previous version |
