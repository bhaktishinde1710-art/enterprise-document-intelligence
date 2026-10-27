# Enterprise Security, Observability & Disaster Recovery Guide

## 1. Executive Security Architecture

The Enterprise Document Intelligence Platform (EDIP) implements defense-in-depth across the application, data storage, operational agent, and infrastructure layers.

```mermaid
flowchart TD
    Client["Client / External API"] -->|TLS 1.3 / HTTPS| Ingress["Reverse Proxy (NGINX / ALB)"]
    Ingress -->|"X-Correlation-ID + Rate Limiting"| Backend["FastAPI Backend Application"]
    Backend -->|"SET LOCAL app.current_tenant_id"| PG[("PostgreSQL (Encrypted at Rest)")]
    Backend -->|"Malware Scan & Magic Bytes"| Storage[("Document Storage (Encrypted at Rest)")]
    Backend -->|"Low-Cardinality Metrics"| Prom["Prometheus (Port 9090)"]
    Backend -->|"Evaluation Tracking"| MLflow["MLflow (Port 5000)"]
    Prom --> Grafana["Grafana Dashboards (Port 3001)"]
```

---

## 2. Security Hardening Controls

### 2.1 Transport Layer Security (TLS) Configuration Guidance
- In production, terminate TLS at the reverse proxy (NGINX, Traefik, or AWS ALB) using **TLS 1.3** and **TLS 1.2** with strong cipher suites:
  ```nginx
  ssl_protocols TLSv1.2 TLSv1.3;
  ssl_ciphers 'ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256:ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384';
  ssl_prefer_server_ciphers on;
  ssl_session_cache shared:SSL:10m;
  ssl_session_timeout 1d;
  add_header Strict-Transport-Security "max-age=63072000; includeSubDomains; preload" always;
  ```

### 2.2 Encryption at Rest
- **Database Storage**: Enable PostgreSQL Transparent Data Encryption (TDE) or underlying block device encryption (Linux LUKS or AWS EBS `gp3` with KMS customer-managed keys).
- **Document Payload Storage**: Files stored in `data/storage/` must reside on encrypted volumes. Envelope encryption can be enabled using AES-256 GCM with per-tenant key wrapping.

### 2.3 Safe Document Download & Content Security
- Every file download endpoint (`GET /api/v1/documents/{id}/file`) enforces defensive HTTP headers:
  - `Content-Disposition: attachment; filename="{sanitized_filename}"`
  - `X-Content-Type-Options: nosniff`
  - `Cache-Control: private, no-cache, no-store, must-revalidate`
  - `Content-Security-Policy: default-src 'none'`
  - `X-Frame-Options: DENY`
- Prohibits inline execution of SVGs or HTML files as documents.

### 2.4 Malware & Threat Inspection
- Inbound uploads are scanned prior to storage persistence using `scan_file_for_malware()`:
  - Checks file magic byte signatures (detects extension spoofing).
  - Scans for EICAR standard antivirus test signatures.
  - Detects executable payloads (PE `MZ`, ELF) and embedded active PDF scripts (`/Launch`, `/JavaScript`).
  - Supports ClamAV socket integration (`CLAMAV_HOST:CLAMAV_PORT`).

### 2.5 Sensitive Field Logging Redaction
- Centralized `RedactingFilter` in `app.core.logging`:
  - Automatically redacts passwords, client secrets, Bearer JWTs, `edip_live_*` API keys.
  - Redacts credit card numbers (Visa, Mastercard, Amex, Discover).
  - Redacts International Bank Account Numbers (IBAN).
  - Redacts Social Security Numbers (SSN) and Indian PAN.

### 2.6 Distributed Correlation ID Tracing
- `CorrelationIdMiddleware` extracts incoming `X-Correlation-ID` headers or generates `corr_<uuid16>`.
- Binds correlation ID into Python `contextvars.ContextVar`, propagating it across all log records, agent turns, and background jobs.

---

## 3. Operational Agent Security Safeguards

1. **Prompt Injection & Instruction Hijacking**:
   - `sanitize_untrusted_text()` intercepts direct instruction overrides (`ignore all previous instructions`, `developer mode`).
   - Wraps all untrusted OCR/extracted text in defensive delimiters (`<<<UNTRUSTED_DOCUMENT_DATA_START>>>`).
2. **Sensitive Data Exfiltration**:
   - `check_and_mask_exfiltration()` scans agent responses before sending to users or external APIs.
   - Automatically masks any accidentally leaked card numbers, IBANs, SSNs, PANs, or API keys.
3. **Untrusted Citations & SSRF Links**:
   - `validate_and_sanitize_links()` neutralizes dangerous URL schemes (`javascript:`, `file:`, `data:`, `ftp:`) and internal SSRF IP ranges (`localhost`, `127.0.0.1`, `169.254.169.254`, `10.0.0.0/8`, `192.168.0.0/16`).
4. **Execution Loop & Tool Timeout Limits**:
   - `AgentExecutionGuard` enforces maximum turn step limit (8 steps) and maximum tool invocations (12 calls).
   - Tool execution timeout circuit breaker (15s) with structured fallback objects.
5. **High-Impact Action Segregation (Segregation of Duties)**:
   - Automated payment execution, invoice approval, and database modification are hard-coded in `FORBIDDEN_AGENT_ACTIONS`.
   - The agent can only propose approval decisions (`ApprovalProposal`), which require human review and sign-off.

---

## 4. Disaster Recovery & Backup Runbook

### 4.1 Automated Backup Execution
Run the automated backup script from the project root:
```bash
python scripts/backup_restore.py --action backup
```
This generates:
- An archive file: `backups/edip_backup_<timestamp>.tar.gz`
- A manifest with SHA-256 checksum: `backups/edip_backup_<timestamp>_manifest.json`

### 4.2 Backup Verification
Verify the backup archive integrity in an isolated verification sandbox:
```bash
python scripts/backup_restore.py --action verify --archive backups/edip_backup_<timestamp>.tar.gz --manifest backups/edip_backup_<timestamp>_manifest.json
```

### 4.3 Database Restoration (PostgreSQL)
To restore PostgreSQL from a logical dump:
```bash
docker exec -i doc_intelligence_postgres psql -U postgres -d doc_intelligence < backups/db_snapshot.sql
```

### 4.4 Target Recovery Objectives
- **Recovery Point Objective (RPO)**: 1 Hour (using hourly WAL archiving and daily full snapshots).
- **Recovery Time Objective (RTO)**: 30 Minutes (automated container recreation and database restoration).

---

## 5. Enterprise Data Retention, Purging & Key Rotation Policies

### 5.1 Document & Audit Trail Retention Schedules
| Data Domain | Minimum Retention | Maximum Retention | Regulatory Driver |
| :--- | :--- | :--- | :--- |
| **Invoices & Matching Records** | 7 Years | 10 Years | Tax compliance (IRS, HMRC, GST regulations) |
| **Purchase Orders & Goods Receipts** | 7 Years | 7 Years | Contractual & audit compliance |
| **Workflow Approval Events & Audits** | 7 Years | 10 Years | SOX (Sarbanes-Oxley) compliance |
| **Temporary OCR & Layout Caches** | 30 Days | 90 Days | Storage hygiene & optimization |
| **Idempotency Keys** | 24 Hours | 7 Days | Operational deduplication window |

### 5.2 Cryptographic Key Rotation Runbook
1. **Application Secret Key (`SECRET_KEY`):**
   - Rotated every 90 days.
   - The platform supports key transition windows by honoring previous secret verification during token grace periods.
2. **Webhook HMAC Secrets:**
   - Per-tenant rotation via `POST /api/v1/webhooks/rotate-secret`.
   - Outbound webhooks transmit dual signatures during an active 24-hour rotation window.
3. **Storage Encryption Keys:**
   - KMS automatic annual rotation enabled on AWS/Azure customer-managed keys (CMK).

