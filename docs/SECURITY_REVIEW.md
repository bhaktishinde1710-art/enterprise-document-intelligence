# Security Architecture & Vulnerability Review

## 1. Executive Summary

This security review outlines the defensive controls, threat models, cryptographic mechanisms, input sanitization routines, and authorization boundaries implemented across the **Enterprise Document Intelligence Platform**.

> [!IMPORTANT]
> This review reflects internal architectural review, code inspections, and automated regression testing. It does not constitute a formal third-party penetration test or compliance certification.

---

## 2. Threat Model & Defensive Controls

```mermaid
graph TD
    Client([External Client]) -->|Encrypted HTTPS/HTTP| Nginx[Frontend Nginx Proxy]
    
    subgraph Edge Security
        Nginx -->|Max Body Size 50M| NginxSec[Security Headers / Gzip]
        Nginx -->|Reverse Proxy /api/| FastAPI[FastAPI Backend :8000]
    end

    subgraph Authentication & RBAC
        FastAPI --> JWT[JWT Token Verification]
        JWT --> RBAC[Role & Permission Scoping]
        RBAC --> ScopedDB[(Row-Level Filtered Queries)]
    end

    subgraph Input & File Processing
        FastAPI --> FileVal[Magic Byte & Extension Validation]
        FileVal --> PathSan[Filename Sanitization: No Traversal]
        PathSan --> DiskStore[(Isolated Named Storage)]
    end

    subgraph Privacy & Redaction
        DiskStore --> PIIDetect[PII Detection Engine]
        PIIDetect --> MaskedLogs[Mask Previews: No Cleartext Logs]
        PIIDetect --> RedactEngine[Non-Destructive Redaction]
        RedactEngine --> RedactedArtifact[(Separate Redacted File)]
    end
```

---

## 3. Cryptography & Authentication

### Password Hashing
- **Algorithm**: `bcrypt` (work factor: 12 rounds, auto-generated salt).
- **Protection**: Raw passwords are never persisted to disk, written to logs, or serialized in API responses. Truncated at 72 bytes per bcrypt standard specification.

### JWT Access Tokens
- **Algorithm**: `HS256` signed using environment variable `SECRET_KEY`.
- **Claims**:
  - `sub`: User ID (integer)
  - `role`: Role string (`ADMIN`, `REVIEWER`, `EMPLOYEE`, `AUDITOR`)
  - `exp`: Expiration timestamp (default: 480 minutes)
  - `iat` / `nbf`: Token issued and not-before timestamps
  - `iss`: Application name identifier
- **Tamper Protection**: Tampered signatures, malformed payloads, and expired tokens raise HTTP 401 Unauthorized immediately.

---

## 4. Authorization & Row-Level Data Scoping

The system enforces strict Role-Based Access Control (RBAC):

| Role | Permitted Actions | Scoping / Restrictions |
| :--- | :--- | :--- |
| **`ADMIN`** | Full platform management, user administration, model retraining approval, audit logs | Enterprise-wide visibility |
| **`REVIEWER`**| Human-in-the-loop review queue, field corrections, document approval/rejection | Cannot modify user accounts or approve models |
| **`AUDITOR`** | Read-only compliance audit logs, drift monitoring, system telemetry | Cannot edit documents or upload files |
| **`EMPLOYEE`**| Document upload, document viewing, enterprise search, deadline viewing | **Strictly scoped to own uploads (`uploader_id == user.id`)** |

### Row-Level Document Isolation
- An `EMPLOYEE` user cannot access, preview, download, or search documents uploaded by another user.
- Any attempt by an unprivileged user to access `/api/v1/documents/{id}/file` or `/api/v1/documents/{id}` for another user's document returns HTTP 403 Forbidden.

---

## 5. File Upload & Storage Security

### Path Traversal Mitigation
The function `sanitize_filename` prevents directory traversal attacks:
```python
def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename)
    cleaned = re.sub(r'[\x00/\\?%*:|"<>]+', '_', base).strip()
    return cleaned or "unnamed_document"
```
- Traversal payloads such as `../../../../etc/passwd` or `..\..\windows\system32\cmd.exe` are sanitized to safe basenames (e.g. `passwd`).
- Storage files are saved under uniquely generated UUID prefixes (`doc_{uuid}_{safe_name}`) in dedicated storage volumes.

### Magic Byte Verification
To prevent file extension spoofing (e.g., executable binaries uploaded with `.pdf` extension), the platform checks initial header magic bytes:
- **PDF**: Begins with `%PDF` (`b"%PDF"`)
- **PNG**: Begins with `\x89PNG\r\n\x1a\n`
- **JPEG**: Begins with `\xff\xd8\xff`
Files with mismatched extensions and headers are rejected with HTTP 400 Bad Request.

### Size Limitations
- **Backend Limit**: `MAX_UPLOAD_SIZE_MB=25` enforced in Python memory/buffer validation.
- **Proxy Limit**: `client_max_body_size 50M;` enforced in Nginx to prevent resource exhaustion and buffer overflows.

---

## 6. PII Protection & Data Privacy

1. **Automated Detection**:
   - PII detection runs pattern, regex, and layout heuristics to identify emails, phone numbers, identification numbers, and financial details.
2. **Masked Telemetry**:
   - Audit logs and review interfaces utilize `generate_mask_preview`:
     - Email: `j***@enterprise.io`
     - Phone: `***-***-2831`
     - SSN/ID: `***-**-6789`
   - Unmasked cleartext PII is never logged to system logs.
3. **Non-Destructive Redaction**:
   - When redaction is performed, the original document file is **never modified or overwritten**.
   - A separate redacted artifact is generated and linked as a discrete version.
4. **Retraining Data Protection**:
   - Documents with unverified PII are strictly excluded from automated model retraining pipelines.
   - Sensitive fields (`password`, `ssn`, `bank_account`, `token`, `secret`) are stripped from training samples.

---

## 7. Container & Infrastructure Hardening

1. **Non-Root Execution**:
   - Backend containers execute under non-root system user `appuser:appgroup` (UID/GID 1001).
2. **Network Isolation**:
   - Inter-container traffic (PostgreSQL, MLflow, Prometheus) is isolated inside the private Docker bridge network `enterprise-document-intelligence_doc_intelligence_net`.
   - Only ingress ports required for external interaction (`3000` for frontend, `8000` for API) are exposed on the host.
3. **Nginx Security Headers**:
   - `X-Frame-Options: SAMEORIGIN` (mitigates clickjacking)
   - `X-Content-Type-Options: nosniff` (prevents MIME sniffing)
   - `X-XSS-Protection: 1; mode=block` (cross-site scripting mitigation)

---

## 8. Verified Security Test Cases

The following security controls are verified by automated tests in [`backend/tests/test_e2e_integration_phase24.py`](file:///d:/EnterpriseDocumentPlatform/enterprise-document-intelligence/backend/tests/test_e2e_integration_phase24.py):
- `test_workflow_8_security_edge_cases`: Path traversal, empty files, extension spoofing, unauthenticated access, unauthorized audit log access.
- `test_workflow_4_pii_detection_and_redaction_artifact`: Original document immutability during PII redaction.
- `test_workflow_5_search_notifications_and_rbac`: Row-level data isolation for employee accounts.
- `test_workflow_6_model_retraining_governance_and_rollback`: Non-admin approval rejection (HTTP 403).
- `test_workflow_7_prometheus_metrics_and_cardinality_safety`: Metric label safety against secret leakage.
