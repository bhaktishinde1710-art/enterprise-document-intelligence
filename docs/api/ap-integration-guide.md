# Accounts Payable (AP) REST API & Webhook Integration Guide

## 1. Overview

The Enterprise Document Intelligence Platform provides REST APIs and transactional event webhooks for enterprise ERP integration (e.g. SAP S/4HANA, Oracle NetSuite, Microsoft Dynamics 365, Workday).

---

## 2. Authentication & Security Headers

All REST API requests require standard Bearer token authentication or signed API keys:

```http
Authorization: Bearer <jwt_access_token>
X-Tenant-ID: default_tenant
X-Correlation-ID: 7a92c01e-45fd-4bc3-a97e-d1b827361a8f
Idempotency-Key: c9d8e7f6-1a2b-3c4d-5e6f-7a8b9c0d1e2f
Content-Type: application/json
```

- **`Idempotency-Key`:** Mandatory on state-changing POST/PUT actions. Guarantees safe retries without duplicate workflow triggers.
- **`X-Correlation-ID`:** Propagates throughout all downstream services, logs, and telemetry spans.

---

## 3. Core AP API Endpoints

### 3.1 Upload & Ingest Document
```http
POST /api/v1/documents/upload
Content-Type: multipart/form-data

file: <binary_file>
```
**Response (200 OK):**
```json
{
  "document_id": "doc_550e8400_e29b",
  "filename": "vendor_invoice_1092.pdf",
  "file_size_bytes": 142095,
  "status": "UPLOADED",
  "sha256": "4b227777d4dd1fc61c6f884f48641d02b4d121d3fd328cb08b5531fcacdabf8a"
}
```

### 3.2 Execute Multi-Way Reconciliation
```http
POST /api/v1/ap/reconcile
Content-Type: application/json

{
  "invoice_id": 101,
  "po_id": 45,
  "grn_id": 88,
  "match_mode": "THREE_WAY"
}
```
**Response (200 OK):**
```json
{
  "reconciliation_run_id": 12,
  "status": "REVIEW_REQUIRED",
  "matched_line_count": 2,
  "total_variance_amount": 200.00,
  "findings": [
    {
      "rule_id": "RULE_PRICE_TOLERANCE",
      "severity": "ERROR",
      "variance_percentage": 0.25,
      "description": "Line 2 unit price 100.00 exceeds PO price 80.00 by 25.0%"
    }
  ]
}
```

### 3.3 Record Human Review Decision
```http
POST /api/v1/workflow/cases/{case_id}/decision
Content-Type: application/json

{
  "action": "APPROVE",
  "comment": "Credit adjustment agreement confirmed with vendor account manager.",
  "expected_version": 3
}
```

---

## 4. Webhook Event Notifications

When an invoice or case reaches a milestone state (e.g. `APPROVED`, `REJECTED`, `DISCREPANCY_FLAGGED`), the platform dispatches a webhook event.

### 4.1 HMAC-SHA256 Signature Verification
Every outbound HTTP POST includes signature headers:
```http
X-EDIP-Signature: sha256=5d41402abc4b2a76b9719d911017c592...
X-EDIP-Event: invoice.approved
X-EDIP-Delivery-ID: outbox_88320
X-EDIP-Timestamp: 1729000000
```

### Verification Example (Python):
```python
import hmac
import hashlib
import json

def verify_edip_signature(payload_bytes: bytes, secret_key: str, signature_header: str) -> bool:
    expected = hmac.new(secret_key.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    received = signature_header.replace("sha256=", "")
    return hmac.compare_digest(expected, received)
```

### 4.2 Webhook Payload Schema: `invoice.approved`
```json
{
  "event_id": "evt_991823ab",
  "event_type": "invoice.approved",
  "timestamp": "2026-10-27T10:30:00Z",
  "tenant_id": "default_tenant",
  "data": {
    "case_id": 42,
    "invoice_id": 101,
    "invoice_number": "INV-2026-9042",
    "vendor_code": "VEND-ACME-01",
    "po_reference": "PO-89210",
    "currency": "USD",
    "subtotal": 2000.00,
    "tax_amount": 200.00,
    "total_amount": 2200.00,
    "approved_by_user_id": 3,
    "approved_by_email": "controller@enterprise.com",
    "approval_timestamp": "2026-10-27T10:29:45Z"
  }
}
```
