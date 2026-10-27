# Enterprise Troubleshooting & Incident Resolution Guide

## 1. Quick Diagnostic Triage

When diagnosing issues across the platform, follow this priority sequence:

```mermaid
flowchart TD
    Issue["Incident Detected"] --> CheckHealth["Check Container Health (docker compose ps)"]
    CheckHealth --> BackendLogs["Inspect Backend Logs (docker logs doc_intelligence_backend)"]
    BackendLogs --> DBStatus["Verify PostgreSQL Connections & RLS"]
    DBStatus --> StoragePerms["Verify Storage Mount Permissions"]
    StoragePerms --> PromMetrics["Examine Prometheus Metrics & Grafana"]
```

---

## 2. Common Operational Symptoms & Resolutions

### 2.1 Backend Fails to Start: `ConnectionRefusedError: [Errno 111]`
- **Root Cause:** PostgreSQL container is not yet ready or accepting connections on port 5432.
- **Resolution:**
  1. Inspect postgres container logs:
     ```bash
     docker logs doc_intelligence_postgres
     ```
  2. Verify postgres health check returns exit code 0:
     ```bash
     docker exec doc_intelligence_postgres pg_isready -U postgres
     ```
  3. Ensure `DATABASE_URL` in `.env` uses container service name `postgres` instead of `localhost` when operating within Docker bridge network.

### 2.2 Upload Rejection: `413 Request Entity Too Large` or `400 Invalid Magic Bytes`
- **Root Cause:** Inbound file exceeds `MAX_UPLOAD_SIZE_MB` (default 25MB) or the file extension does not match its real binary header.
- **Resolution:**
  1. If document is genuine, increase `MAX_UPLOAD_SIZE_MB=50` in `.env`.
  2. If file extension was renamed (e.g. `.exe` disguised as `.pdf`), the malware scanner intentionally blocks it. Inspect `app.core.security.malware_scanner` logs for `ThreatDetected` warnings.

### 2.3 Reconciliation Discrepancies Not Flagging Expected Findings
- **Root Cause:** Configured tolerance limits (`price_tolerance_percentage` or `quantity_tolerance_percentage`) are wider than the test discrepancy.
- **Resolution:**
  1. Inspect active policy in database:
     ```sql
     SELECT * FROM ap_approval_policies WHERE tenant_id = 'default_tenant' AND is_active = true;
     ```
  2. Query specific reconciliation run findings:
     ```sql
     SELECT rule_id, severity, variance_amount, description FROM ap_reconciliation_findings WHERE reconciliation_run_id = 42;
     ```

### 2.4 Optimistic Concurrency Conflict: `409 Conflict (ConcurrentModificationError)`
- **Root Cause:** Two human reviewers or an automated agent and reviewer attempted to update the review case simultaneously.
- **Resolution:**
  1. This is an intentional governance guard that prevents race conditions and data overwrites.
  2. The frontend client must refresh the latest case state and resubmit with the updated `expected_version`.

### 2.5 Webhooks Failing to Dispatch: Outbox Backlog Growing
- **Root Cause:** External ERP endpoint is timing out, returning 5xx errors, or the outbox worker is stopped.
- **Resolution:**
  1. Inspect outbox status:
     ```sql
     SELECT status, COUNT(*) FROM workflow_outbox GROUP BY status;
     ```
  2. Check failure reason on dead-letter queue items:
     ```sql
     SELECT id, event_type, last_error, retry_count FROM workflow_outbox WHERE status = 'DEAD_LETTER';
     ```
  3. Verify destination URL and HMAC secret key configured in webhook subscribers table.

---

## 3. Log Inspection Commands

```bash
# Stream live backend application logs
docker logs -f --tail 200 doc_intelligence_backend

# Filter logs for warnings and errors only
docker logs doc_intelligence_backend 2>&1 | grep -E "WARNING|ERROR|CRITICAL"

# Stream PostgreSQL query and connection logs
docker logs -f --tail 100 doc_intelligence_postgres
```
