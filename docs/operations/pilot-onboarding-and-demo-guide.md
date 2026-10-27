# Customer Pilot Onboarding & Demonstration Procedure Guide

## 1. Executive Pilot Purpose & Scope

This guide establishes the standardized procedure for conducting controlled customer pilot evaluations of the **Enterprise Document Intelligence Platform (EDIP)**.

A customer pilot evaluates automated invoice ingestion, 3-way reconciliation (Invoice vs. Purchase Order vs. Goods Receipt), DocOps agent assistance, human review escalation, and ERP integration under safe, controlled conditions.

### Pilot Safety Boundaries
- **Simulated Financial Posting:** Pilots must operate with `MockERPConnector` enabled. Real fund disbursements or external live ledger postings are strictly prohibited during pilot testing.
- **Isolated Tenant Data:** Pilot users are partitioned into a dedicated tenant organization (`tenant_pilot_alpha`) isolated by PostgreSQL Row-Level Security (RLS).
- **Fictional Datasets:** Demonstrations and initial onboarding testing must use fictional supplier data and synthetic invoices before customer-provided sample documents are ingested.

---

## 2. Pilot Architecture & Deployment Selection

Prior to tenant onboarding, determine whether the customer pilot requires:
- **Option A (Shared Cloud Sandbox):** Deployed within an isolated SaaS tenant partition (`DEPLOYMENT_MODE=saas`, `tenant_id=pilot_customer_acme`).
- **Option B (Private VPC Pilot):** Self-contained single-tenant appliance running on customer infrastructure (`DEPLOYMENT_MODE=private`, `PRIVATE_TENANT_ID=pilot_customer_acme`).

---

## 3. Step-by-Step Pilot Onboarding Procedure

```mermaid
flowchart TD
    Step1["1. Provision Pilot Tenant & Quotas"] --> Step2["2. Provision Pilot User Accounts (RBAC)"]
    Step2 --> Step3["3. Configure Matching Tolerances & Approval Policies"]
    Step3 --> Step4["4. Seed Initial Vendor Master & Purchase Orders"]
    Step4 --> Step5["5. Register Customer Webhook Endpoints (Mock/Staging)"]
    Step5 --> Step6["6. Execute Verification Run & Handover Dashboard"]
```

### Step 1: Provision Pilot Tenant & Quotas
As a Global Admin, create the pilot organization:
```bash
curl -X POST http://localhost:8000/api/v1/tenants/ \
  -H "Authorization: Bearer $GLOBAL_ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "tenant_id": "pilot_customer_acme",
    "name": "Acme Corp Customer Pilot",
    "monthly_document_quota": 500,
    "allowed_features": ["ocr", "ap_matching", "docops_agent", "webhooks", "audit_logging"]
  }'
```

### Step 2: Provision User Accounts with Segregation of Duties
Provision distinct user accounts across required AP roles:
- **AP Clerk (Submitter):** `clerk@acme-pilot.com` (Uploads documents, initiates ingestion)
- **AP Reviewer:** `reviewer@acme-pilot.com` (Reviews discrepancies, adds justifications)
- **AP Controller (Approver):** `controller@acme-pilot.com` (Authorizes final payment release)
- **Auditor:** `auditor@acme-pilot.com` (Read-only compliance and metrics inspection)

### Step 3: Establish Matching Tolerances & Approval Policies
Configure policy rules for the pilot tenant:
```bash
curl -X POST http://localhost:8000/api/v1/ap/policies \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "X-Tenant-ID: pilot_customer_acme" \
  -H "Content-Type: application/json" \
  -d '{
    "price_tolerance_percentage": 0.02,
    "quantity_tolerance_percentage": 0.00,
    "auto_approval_threshold": 1000.00,
    "manager_approval_threshold": 10000.00,
    "require_dual_approval_above": 25000.00
  }'
```

### Step 4: Seed Contracted Purchase Orders & Goods Receipts
Import initial PO records and warehouse GRNs into the platform:
```bash
# Seed PO
curl -X POST http://localhost:8000/api/v1/ap/purchase-orders \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "X-Tenant-ID: pilot_customer_acme" \
  -H "Content-Type: application/json" \
  -d '{
    "po_number": "PO-PILOT-8801",
    "vendor_code": "VEND-INDUSTRIAL-01",
    "order_date": "2026-10-15",
    "currency": "USD",
    "lines": [
      {"item_code": "PART-A", "description": "Pressure Sensors", "quantity": 10.0, "unit_price": 100.00},
      {"item_code": "PART-B", "description": "Hydraulic Valves", "quantity": 5.0, "unit_price": 200.00}
    ]
  }'
```

---

## 4. End-to-End Pilot Demonstration Script

Follow this structured demonstration script during customer pilot review meetings:

### Phase A: Upload & Autonomous Extraction
1. Log into the web interface (`http://localhost:3000`) as `clerk@acme-pilot.com`.
2. Navigate to **Documents $\rightarrow$ Upload**.
3. Drag and drop sample invoice `sample_invoice.pdf`.
4. Observe the automatic malware scan passing and processing lifecycle indicator.
5. Review the side-by-side verification screen:
   - Original document on the left.
   - Bounding boxes, OCR text, extracted subtotal, tax, total, and arithmetic checks on the right.

### Phase B: 3-Way Reconciliation & Discrepancy Flagging
1. Trigger 3-way matching against `PO-PILOT-8801`.
2. If invoice lines match PO and GRN lines within configured 2% tolerance, observe automated green `MATCHED` badge.
3. Demonstrate a deliberate price discrepancy (e.g. invoiced at $120 vs contracted $100):
   - System automatically transitions status to `REVIEW_REQUIRED`.
   - `RULE_PRICE_TOLERANCE` error finding appears with exact variance calculation ($+20\%$).

### Phase C: DocOps Assistant Investigation
1. Open the **DocOps Assistant** panel.
2. Ask: *"What caused this invoice to fail matching?"*
3. The agent analyzes the evidence and outputs:
   - Factual PO contracted pricing and Goods Receipt quantity citations.
   - Highlighted unit price variance.
   - Sensitive PII / bank account information automatically masked.
   - Recommended escalation pathway.

### Phase D: Human Review & Segregation of Duties Sign-Off
1. Clerk attempts to self-approve: system displays error dialog: *"Segregation of duties policy prohibits self-approval by submitter"*.
2. Log out and log in as `controller@acme-pilot.com`.
3. Open the pending review case, review reviewer's justification note, and click **Approve Invoice**.
4. The case updates to `APPROVED` with audit event logged in `ap_workflow_events`.
5. Outbound webhook `invoice.approved` is placed into the transactional outbox with HMAC-SHA256 signature and mock ERP adapter confirmation.

---

## 5. Pilot Metrics & SLA Monitoring

Throughout the pilot, stakeholders monitor real-time metrics via Grafana (`http://localhost:3001`):
- **3-Way Match Rate:** Proportion of invoices matching without manual touch.
- **Average Approval Turnaround Time:** Elapsed time from discrepancy detection to controller resolution.
- **Agent Tool Usage & Token Cost:** Total tokens consumed and dollar cost per processed invoice.
- **System Error Rate:** Target $\le 0.01\%$.
