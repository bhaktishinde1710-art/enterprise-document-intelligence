# Multi-Agent Enterprise Finance Platform — Demonstration Guide

This guide provides a step-by-step walkthrough for demonstrating the upgraded Multi-Agent Enterprise Finance, Procurement & Risk Intelligence Platform to stakeholders and customers.

---

## 1. Quick Start & Prerequisites

### Start Containerized Stack
Ensure all 6 Docker services are active:
```bash
docker compose ps
```
The services running are: `doc_intelligence_backend`, `postgres`, `doc_intelligence_frontend`, `prometheus`, `grafana`, `mlflow`.

### Seed the Synthetic Demonstration Dataset
Execute the idempotent seed command inside the backend container:
```bash
docker exec doc_intelligence_backend python -m app.scripts.seed_demo_investigations
```
> **Note**: This script generates 5 distinct, coherent fictional supplier scenarios. It contains zero personal or sensitive financial data and is never run automatically on normal startup.

---

## 2. Platform Authentication
1. Open your browser to: **`http://localhost:3000`**
2. Enter the administrator credentials:
   - **Username / Email:** `admin@enterprise.io`
   - **Password:** `AdminPass123!`
3. Click **Sign In**.

---

## 3. Demonstration Scenarios Walkthrough

### Scenario 1: Clean 3-Way Match & Early Settlement Discount (Normal Workflow)
- **Supplier:** `Apex Industrial Logistics Corp` (`VEND-APEX-01`)
- **Key Record References:** Invoice `INV-2026-APEX-101`, PO `PO-2026-APEX-101`, GRN `GRN-2026-APEX-101`
- **What to Demonstrate:**
  1. Go to **Investigations** (`/investigations`). Filter by `Status: RESOLVED`.
  2. Click on the Apex Industrial case (`INV-2026-APEX-101`).
  3. Notice the low composite risk score (`LOW` severity, score: 3.5/100).
  4. In the **Finance Matching** tab, show that 100 industrial bearings @ $125.00 matched exactly across the invoice, PO, and warehouse receipt.
  5. In the **Contract Compliance** tab, highlight the detected `2% prompt settlement discount` (2/10 Net 30 terms) allowing the enterprise to save $250.00 if paid within 10 days.
  6. Point out the resolution decision: `APPROVE_AUTO` (fully resolved).

---

### Scenario 2: Unit Price Variance & Quantity Shortfall Exception (AP Investigation)
- **Supplier:** `NexaTech Semiconductor Solutions` (`VEND-NEXA-02`)
- **Key Record References:** Invoice `INV-2026-NEXA-202`, PO `PO-2026-NEXA-202`, GRN `GRN-2026-NEXA-202`
- **What to Demonstrate:**
  1. From `/investigations`, filter by `Status: IN_REVIEW` or `Risk: HIGH`.
  2. Open the NexaTech case (`INV-2026-NEXA-202`).
  3. In the **Finance Matching** tab:
     - Show the **Price Variance Discrepancy Card**: The supplier billed $225.00/unit instead of the agreed PO price of $200.00/unit (+$1,250 overbill).
     - Show the **Quantity Shortfall Discrepancy Card**: The invoice billed 50 units, but warehouse receiving accepted only 40 units due to defect rejects (-$2,250 shortfall).
     - Point out the total financial exposure: **$3,250.00**.
  4. In the **Supplier Intelligence** tab:
     - Show the 10-day late delivery warning and 20% quality rejection rate.
  5. In the **Workflow & Drafts** tab:
     - Show the generated task: `TASK_PRICE_VARIANCE_APPROVAL`.
     - Show the quarantine message draft: `DO NOT AUTO-SEND` banner.
  6. Demonstrate the **Human Action Bar**:
     - Click **Assign Reviewer** $\to$ Select user ID 1 $\to$ Submit.
     - Click **Request Review** $\to$ Enter notes requesting a signed credit note.

---

### Scenario 3: Expired Contract & Cumulative Spend Cap Breach (Legal Risk)
- **Supplier:** `Valyrian Heavy Fabrication LLC` (`VEND-VALYRIAN-03`)
- **Key Record References:** Invoice `INV-2026-VALYRIAN-303`, Agreement `MSA-VALYRIAN-2024`
- **What to Demonstrate:**
  1. From `/investigations`, open the Valyrian Heavy Fabrication case.
  2. In the **Contract Compliance** tab:
     - Show the **Expired Contract Warning**: Master agreement expired 45 days prior to invoice submission.
     - Show the **Contract Spend Cap Overrun**: Cumulative invoices ($65,000) exceeded the maximum agreed contract value ($50,000 threshold).
     - Show the **Active SLA Liquidated Damages Clause**: Liquidated damages penalty of 1% per day of delay.
  3. Notice the recommendation: `ESCALATE_LEGAL` with resolution state `OPEN`.

---

### Scenario 4: Duplicate Invoice & Altered Bank Remittance (Fraud Exception)
- **Supplier:** `Meridian Global Logistics` (`VEND-MERIDIAN-04`)
- **Key Record References:** Invoice `INV-2026-MERIDIAN-404`
- **What to Demonstrate:**
  1. From `/investigations`, open the Meridian Global Logistics case.
  2. Observe the composite risk score: **CRITICAL** (88.5/100).
  3. In the **Fraud & Anomaly** tab:
     - Show the `DUPLICATE_INVOICE_NUMBER` critical alert: Identical invoice number previously settled and paid.
     - Show the `INVOICE_SPLITTING_SUSPECTED` flag: Multiple transactions structured under $10,000 approval thresholds.
     - Show the `ALTERED_PAYMENT_INSTRUCTIONS` warning: Remittance routing number does not match vendor master records.
  4. Point out the recommendation: `REJECT_FRAUD`.

---

### Scenario 5: Transparent Data Sufficiency & Guardrails (New Supplier)
- **Supplier:** `NovaTech Micro-Sensors` (`VEND-NOVATECH-05`)
- **What to Demonstrate:**
  1. Open the NovaTech Micro-Sensors case.
  2. In the **Supplier Intelligence** tab, show the badge: `DATA SUFFICIENCY: INSUFFICIENT`.
  3. In the **Forecasting & BI** tab, show the system notice: `INSUFFICIENT_DATA_FOR_PREDICTIVE_FORECAST`.
  4. Explain to the audience: The platform enforces strict AI governance. Rather than hallucinating speculative metrics on new vendors with fewer than 3 historical billing cycles, the agents transparently flag data insufficiency.

---

## 4. Formal Human Resolution Modal
To demonstrate resolving an investigation:
1. In any open case, click **Resolve Case** in the top-right action bar.
2. Select a decision: `CREDIT_NOTE_REQUESTED`, `APPROVE_MANUAL`, `REJECT_INVOICE`, or `DISPUTE`.
3. Provide mandatory compliance justification notes.
4. Click **Confirm Decision**.
5. Observe the live state change to `RESOLVED` and check the updated **Audit Trail** timeline at the bottom of the dossier.
