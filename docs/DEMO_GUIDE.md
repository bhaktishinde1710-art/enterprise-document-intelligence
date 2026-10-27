# End-to-End Demonstration & Evaluation Walkthrough

## 1. Overview

This guide provides reproducible demonstration workflows for evaluating all major subsystems of the **Enterprise Document Intelligence Platform**.

Demonstrations can be performed using either:
1. **Interactive Frontend Web UI** (`http://localhost:3000`)
2. **REST API via Swagger UI** (`http://localhost:8000/api/v1/docs`) or `curl`

---

## 2. Authentication Setup for Demos

First, obtain an authenticated Admin token:

```bash
# 1. Login to obtain JWT Bearer Token
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=admin@enterprise.io&password=AdminPass123!"
```

Set the received token as an environment variable:
```bash
# Windows PowerShell
$TOKEN = "your_bearer_token_here"
$AUTH = @{ Authorization = "Bearer $TOKEN" }

# Linux/macOS
export TOKEN="your_bearer_token_here"
```

---

## 3. Demo 1: Full Invoice Processing Workflow

**Workflow**: Upload $\rightarrow$ OCR $\rightarrow$ Classification $\rightarrow$ Layout Analysis $\rightarrow$ Invoice Extraction $\rightarrow$ Math Validation $\rightarrow$ Structured Output.

```bash
# Step 1: Upload a sample synthetic invoice
curl -X POST http://localhost:8000/api/v1/documents/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@storage/sample_invoice.pdf"

# Response returns document_id (e.g. doc_a1b2c3d4e5f6)

# Step 2: Run OCR Text & Spatial Layout Extraction
curl -X POST http://localhost:8000/api/v1/documents/doc_a1b2c3d4e5f6/ocr \
  -H "Authorization: Bearer $TOKEN"

# Step 3: Run Document Classification
curl -X POST http://localhost:8000/api/v1/documents/doc_a1b2c3d4e5f6/classify \
  -H "Authorization: Bearer $TOKEN"

# Step 4: Run Invoice Extraction & Deterministic Math Validation
curl -X POST http://localhost:8000/api/v1/documents/doc_a1b2c3d4e5f6/extract \
  -H "Authorization: Bearer $TOKEN"

# Step 5: Retrieve Complete Structured Result
curl -X GET http://localhost:8000/api/v1/documents/doc_a1b2c3d4e5f6 \
  -H "Authorization: Bearer $TOKEN"
```

**Web UI Equivalent**:
1. Navigate to `/documents/upload` and drag-and-drop an invoice PDF.
2. Click **Process Document**.
3. View the extracted table: Invoice Number, Vendor, Due Date, Subtotal, Tax, Total, and Validation Status (**PASS**).

---

## 4. Demo 2: Contract Intelligence, Clauses & Deadline Tracking

**Workflow**: Upload Contract $\rightarrow$ Extract Clauses & Commercial Terms $\rightarrow$ Inspect Risk Indicators $\rightarrow$ Track Expiration/Renewal Deadlines.

```bash
# Step 1: Upload Contract PDF
curl -X POST http://localhost:8000/api/v1/documents/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@storage/sample_contract.pdf"

# Step 2: Trigger Contract Extraction
curl -X POST http://localhost:8000/api/v1/documents/{contract_id}/extract \
  -H "Authorization: Bearer $TOKEN"

# Step 3: Inspect Extracted Deadlines & Reminders
curl -X GET http://localhost:8000/api/v1/deadlines \
  -H "Authorization: Bearer $TOKEN"
```

**Web UI Equivalent**:
1. Open `/contracts` to see extracted Master Services Agreements, Parties, Governing Law, and Risk Level.
2. Open `/deadlines` to see upcoming contract expirations and 30-day notice period countdowns.

---

## 5. Demo 3: Form Completeness & Human-in-the-Loop Review

**Workflow**: Ingest Incomplete Form $\rightarrow$ Completeness Check Fails $\rightarrow$ Routed to Review Queue $\rightarrow$ Human Reviewer Correction.

```bash
# Step 1: Inspect Pending Review Queue
curl -X GET http://localhost:8000/api/v1/reviews \
  -H "Authorization: Bearer $TOKEN"

# Step 2: Reviewer Submits Field Correction and Approves
curl -X POST http://localhost:8000/api/v1/reviews/{review_id}/approve \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "notes": "Verified applicant identity against passport offline",
    "corrections": [{"field": "id_number", "value": "A1234567"}]
  }'
```

**Web UI Equivalent**:
1. Navigate to `/reviews` to see documents flagged with status `REVIEW_REQUIRED`.
2. Click **Review** to open the side-by-side document inspection workspace.
3. Edit the highlighted low-confidence field, click **Approve**, and verify the document status advances to `APPROVED`.

---

## 6. Demo 4: Privacy & Non-Destructive PII Redaction

**Workflow**: Ingest Document with PII $\rightarrow$ Detect Sensitive Entities $\rightarrow$ Preview Obfuscated Masks $\rightarrow$ Generate Separate Redacted Artifact.

```bash
# Step 1: Run PII Detection
curl -X POST http://localhost:8000/api/v1/documents/{doc_id}/pii/detect \
  -H "Authorization: Bearer $TOKEN"

# Step 2: Inspect Mask Previews (Notice cleartext is not leaked)
curl -X GET http://localhost:8000/api/v1/documents/{doc_id}/pii \
  -H "Authorization: Bearer $TOKEN"

# Step 3: Generate Visual Redaction Artifact
curl -X POST http://localhost:8000/api/v1/documents/{doc_id}/pii/redact \
  -H "Authorization: Bearer $TOKEN"

# Step 4: Verify Original Document Byte-Stream Remains Unaltered
curl -X GET http://localhost:8000/api/v1/documents/{doc_id}/file \
  -H "Authorization: Bearer $TOKEN"
```

---

## 7. Demo 5: Enterprise Search & Notifications

**Workflow**: Full-Text Search across Persisted Docs $\rightarrow$ Receive Real-Time Notification.

```bash
# Step 1: Run Structured & Full-Text Search
curl -X GET "http://localhost:8000/api/v1/search?query=Services&document_type=contract" \
  -H "Authorization: Bearer $TOKEN"

# Step 2: Retrieve In-App Notifications
curl -X GET http://localhost:8000/api/v1/notifications \
  -H "Authorization: Bearer $TOKEN"

# Step 3: Mark Notification as Read
curl -X PATCH http://localhost:8000/api/v1/notifications/{notification_id}/read \
  -H "Authorization: Bearer $TOKEN"
```

**Web UI Equivalent**:
1. Open `/search` and enter keywords (e.g. "Services", "Acme", "Invoice") to see faceted results with highlighting.
2. Click the bell icon in the top navbar to view deadline notifications and click **Mark as Read**.

---

## 8. Demo 6: MLOps Model Registry, Retraining & Approval Gate

**Workflow**: View Model Registry $\rightarrow$ Trigger Retraining on DVC Dataset $\rightarrow$ Benchmark Candidate against Baseline $\rightarrow$ Admin Promotion Gate.

```bash
# Step 1: Query Model Registry
curl -X GET http://localhost:8000/api/v1/models \
  -H "Authorization: Bearer $TOKEN"

# Step 2: Trigger Retraining Pipeline
curl -X POST http://localhost:8000/api/v1/retraining/trigger \
  -H "Authorization: Bearer $TOKEN"

# Step 3: Inspect Candidate Job Evaluation & Confusion Matrix
curl -X GET http://localhost:8000/api/v1/retraining/jobs \
  -H "Authorization: Bearer $TOKEN"

# Step 4: Admin Governance Gate: Approve and Promote Candidate
curl -X POST http://localhost:8000/api/v1/retraining/jobs/{job_id}/approve \
  -H "Authorization: Bearer $TOKEN"
```

**Web UI Equivalent**:
1. Navigate to `/models` to inspect active models, versions, and MLflow run parameters.
2. Navigate to `/retraining` to trigger a retraining run, view candidate vs baseline metric deltas, and click **Approve Model** to deploy.
