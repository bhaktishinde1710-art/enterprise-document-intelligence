# Enterprise Document Intelligence Platform — Target State Architecture: Accounts Payable Automation

**Target Vision:** End-to-End Autonomous Accounts Payable (AP) Matching, Discrepancy Investigation & Payment Authorization  
**Baseline Foundation:** Enterprise Document Intelligence Platform (Phases 1–25)  
**Primary Business Workflow:** 2-Way and 3-Way Matching of Invoices, Purchase Orders (PO), and Goods Receipt Notes (GRN), Discrepancy Resolution, and Human-Approved ERP Export.

---

## 1. Architectural Vision & Business Goals

The target state extends the existing intelligence platform from document extraction and validation into an **autonomous Accounts Payable (AP) automation engine**.

In modern enterprise finance operations, vendor invoices cannot be paid based solely on OCR extraction. They must be systematically reconciled against authorization records (**Purchase Orders**) and fulfillment records (**Goods Receipts / Proof of Delivery**):
1. **Eliminate Overbilling & Fraud:** Ensure that invoiced prices never exceed contractually agreed purchase orders beyond strict, audited tolerance limits.
2. **Prevent Payment for Undelivered Goods:** Enforce 3-way matching so invoices are paid only for items verified as physically received and inspected.
3. **Automate Straight-Through Processing (STP):** High-confidence, perfectly matched invoices flow directly to ERP payment queues without human delay.
4. **Controlled Discrepancy Workflows:** Invoices with price variances, quantity discrepancies, or missing receipts are routed to specialized investigation queues with root-cause diagnostics and approval thresholds.

```
+----------------------------------------------------------------------------------------------------+
|                                  AP INGESTION & MATCHING PIPELINE                                  |
+----------------------------------------------------------------------------------------------------+

     [Vendor Invoice]            [Purchase Order (PO)]          [Goods Receipt Note (GRN)]
   (PDF / Scanned Image)           (ERP Feed / PDF)               (Warehouse / ERP Feed)
            |                             |                                  |
            v                             |                                  |
   [OCR & Layout Parsing]                 |                                  |
            |                             |                                  |
            v                             |                                  |
  [Invoice Extraction Engine]             |                                  |
   (NST/26-27/0784, 4 items)              |                                  |
            |                             v                                  v
            |                   [PO Normalizer / Store]           [GRN Normalizer / Store]
            |                             |                                  |
            +-----------------------------+----------------------------------+
                                          |
                                          v
                         +---------------------------------+
                         |      AP MATCHING ENGINE         |
                         |  - 2-Way Matching (Inv <-> PO)  |
                         |  - 3-Way Matching (+ GRN)       |
                         |  - Fuzzy Line Reconciliation    |
                         |  - Tolerance Matrix Evaluation  |
                         +---------------------------------+
                                          |
                     +--------------------+--------------------+
                     |                                         |
            [Match Result: MATCHED]                 [Match Result: DISCREPANCY]
            (Within strict tolerances)              (Price / Quantity / Missing GRN)
                     |                                         |
                     v                                         v
         [Straight-Through Export]               [Discrepancy Investigation Queue]
                     |                               - Root-cause diagnostics
                     |                               - Vendor inquiry generation
                     |                               - Discrepancy categorization
                     |                                         |
                     |                                         v
                     |                           [Human-in-the-Loop AP Approval]
                     |                               - Role-based approval limits
                     |                               - Override with audit reason
                     |                               - Debit / Credit Note request
                     |                                         |
                     +--------------------+--------------------+
                                          |
                                          v
                         +---------------------------------+
                         |       AP EXPORT ADAPTER         |
                         |  - General Ledger (GL) Coding   |
                         |  - Payment Schedule Dispatch    |
                         |  - Audit Log & Traceability     |
                         |  - SAP / NetSuite / CSV Export  |
                         +---------------------------------+
```

---

## 2. Core Functional Pillars

### 2.1 Pillar 1: Purchase Order & Goods Receipt Ingestion
- **PO Ingestion:** Ingest structured purchase orders via REST API (`/api/v1/purchase-orders`), CSV/JSON batch feed, or document upload using the existing layout & form extractor.
  - Key entities: PO Number, Vendor Code/Name, Issue Date, Currency, Payment Terms, Line Items (Item Code, Description, Quantity Ordered, Unit Price, Line Total, Tax).
- **Goods Receipt (GRN) Ingestion:** Ingest warehouse receiving slips and shipment confirmations (`/api/v1/goods-receipts`).
  - Key entities: GRN Number, Associated PO Number, Delivery Date, Carrier Tracking, Line Items (Item Code, Quantity Received, Quantity Accepted, Quantity Rejected).

### 2.2 Pillar 2: The Multi-Way AP Matching Engine
The engine executes matching at two distinct granularities: **Document Header Level** and **Line Item Level**.

#### A. 2-Way Matching (Invoice $\leftrightarrow$ Purchase Order)
- Applied for service contracts, consulting, software subscriptions, and non-inventory expenses where physical goods receipts do not apply.
- Verifications:
  1. Vendor entity alignment (tax ID / name normalization).
  2. Currency match.
  3. Invoice line-item price $\le$ PO line-item price (within tolerance).
  4. Billed quantity $\le$ Remaining open PO quantity.
  5. Payment terms consistency.

#### B. 3-Way Matching (Invoice $\leftrightarrow$ Purchase Order $\leftrightarrow$ Goods Receipt)
- Mandatory for physical inventory, raw materials, equipment, and tangible deliverables.
- Verifications:
  1. Everything verified in 2-Way Matching.
  2. Invoiced quantity $\le$ Accepted quantity on Goods Receipt Note ($Q_{inv} \le Q_{grn\_accepted}$).
  3. Unit Price invoiced matches PO Unit Price ($P_{inv} = P_{po} \pm Tolerance$).
  4. Extended Line Total matches actual delivery ($Total_{line} = Q_{grn\_accepted} \times P_{po}$).

#### C. Line Item Reconciliation & Fuzzy Matching
- When vendor descriptions differ slightly from internal PO catalog descriptions (e.g., `"Wi-Fi 6 access point"` vs `"AP-WIFI6-ENT-V2"`), the engine uses a multi-tier matching strategy:
  1. Exact SKU / Part Number match.
  2. Normalized token cosine similarity ($\ge 0.85$).
  3. Mathematical pairing validation ($Quantity \times Rate = Line\ Total$).

### 2.3 Pillar 3: Tolerance Matrices & Threshold Management
Configurable rules prevent unnecessary manual intervention on immaterial penny-rounding or approved freight variance:
- **Price Variance Tolerance:** Configurable percentage (e.g., $\le 1.0\%$) and absolute cap (e.g., $\le \$10.00$).
- **Quantity Variance Tolerance:** Strict (default $0.0\%$) for standard inventory; configurable for bulk materials (e.g., $\pm 2.0\%$ for grain, liquid, gravel).
- **Tax Variance Tolerance:** Configurable penny-rounding (e.g., $\le \$0.05$).
- **Total Amount Tolerance:** Configurable maximum variance across entire document.

### 2.4 Pillar 4: Discrepancy Investigation & Classification
When matching fails, the engine generates an `APDiscrepancy` record with granular categorization:
- `PRICE_VARIANCE`: Invoiced unit price exceeds PO price.
- `QUANTITY_VARIANCE`: Invoiced quantity exceeds PO authorized quantity.
- `OVER_BILLING_GRN`: Invoiced quantity exceeds physically received goods.
- `MISSING_GRN`: PO exists but warehouse has not recorded goods receipt.
- `UNMATCHED_INVOICE_LINE`: Invoice contains extra items not listed on PO.
- `DUPLICATE_INVOICE`: Invoice number already exists for vendor within active fiscal period.
- `TERMS_MISMATCH`: Payment terms on invoice (e.g., `Due on Receipt`) conflict with agreed PO terms (`Net 30`).

### 2.5 Pillar 5: Human-Approved AP Processing & Role-Based Approval
- **Tiered Approval Limits:**
  - Standard Reviewer: Approve matching discrepancies up to $\$1,000$.
  - Senior Reviewer / AP Manager: Approve discrepancies up to $\$10,000$.
  - System Administrator / Controller: Approve all variances and overrides.
- **Resolution Actions:**
  1. **Approve Variance:** Accept vendor price/quantity with mandatory justification reason recorded in audit log.
  2. **Short Pay (Adjusted Payment):** Automatically adjust payment voucher to match PO/GRN values and notify vendor.
  3. **Request Credit Note:** Trigger automated vendor notification detailing discrepancy and requesting corrective credit note.
  4. **Reject Invoice:** Return invoice to vendor as unauthorized.

### 2.6 Pillar 6: Accounting / ERP Export Pipeline
Once approved or matched, generate standardized accounting payloads:
- Structured JSON and CSV export ready for ingest by SAP, NetSuite, QuickBooks, or Workday.
- Contains: Vendor ID, Invoice Number, PO Number, GL Expense Account, Amount, Tax Code, Payment Due Date, Approval Authority, and Document Storage Reference.

---

## 3. Additive Database Schema Architecture

All target state schema extensions are strictly **additive** and build directly upon the existing SQLAlchemy base classes (`app.database.base_class.Base`). No existing tables or columns will be altered or dropped.

```
+--------------------+        +-------------------------+        +--------------------------+
|     documents      |        |     purchase_orders     |        |      goods_receipts      |
|--------------------|        |-------------------------|        |--------------------------|
| id (PK)            |        | id (PK)                 |        | id (PK)                  |
| document_id        |        | po_number (Unique)      |        | grn_number (Unique)      |
| status             |        | vendor_name             |        | po_id (FK -> PO)         |
+--------------------+        | total_amount            |        | delivery_date            |
          |                   +-------------------------+        +--------------------------+
          |                                |                                   |
          v                                v                                   v
+--------------------+        +-------------------------+        +--------------------------+
|  invoice_details   |        |   po_line_items         |        |   grn_line_items         |
|--------------------|        |-------------------------|        |--------------------------|
| id (PK)            |        | id (PK)                 |        | id (PK)                  |
| document_id (FK)   |        | po_id (FK -> PO)        |        | grn_id (FK -> GRN)       |
| invoice_number     |        | item_code / description |        | po_line_item_id (FK)     |
| total_amount       |        | quantity_ordered        |        | quantity_received        |
+--------------------+        | unit_price              |        | quantity_accepted        |
          |                   +-------------------------+        +--------------------------+
          |                                |                                   |
          +--------------------------------+-----------------------------------+
                                           |
                                           v
                             +---------------------------+
                             |     ap_matching_runs      |
                             |---------------------------|
                             | id (PK)                   |
                             | invoice_id (FK)           |
                             | po_id (FK)                |
                             | match_type (2_WAY, 3_WAY) |
                             | status (MATCHED, FAILED)  |
                             +---------------------------+
                                           |
                    +----------------------+----------------------+
                    |                                             |
                    v                                             v
     +-----------------------------+               +-----------------------------+
     |      ap_discrepancies       |               |        ap_approvals         |
     |-----------------------------|               |-----------------------------|
     | id (PK)                     |               | id (PK)                     |
     | match_run_id (FK)           |               | match_run_id (FK)           |
     | discrepancy_type            |               | approved_by_user_id (FK)    |
     | price_variance              |               | approval_status             |
     | quantity_variance           |               | resolution_action           |
     | resolution_status           |               | justification_reason        |
     +-----------------------------+               +-----------------------------+
```

---

## 4. API Specification (Target State Routes)

| Method | Endpoint | Description | Role Required |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/purchase-orders` | Create or import purchase order with line items | `ADMIN`, `EMPLOYEE` |
| `GET` | `/api/v1/purchase-orders` | List purchase orders with search and status filters | `ADMIN`, `REVIEWER`, `EMPLOYEE` |
| `GET` | `/api/v1/purchase-orders/{id}` | Retrieve purchase order details and line items | `ADMIN`, `REVIEWER`, `EMPLOYEE` |
| `POST` | `/api/v1/goods-receipts` | Create or import goods receipt notes with line items | `ADMIN`, `EMPLOYEE` |
| `GET` | `/api/v1/goods-receipts` | List goods receipts by PO or vendor | `ADMIN`, `REVIEWER`, `EMPLOYEE` |
| `POST` | `/api/v1/ap/match` | Execute 2-way or 3-way matching run for an invoice | `ADMIN`, `REVIEWER`, `EMPLOYEE` |
| `GET` | `/api/v1/ap/matches/{invoice_id}` | Retrieve matching reconciliation breakdown | `ADMIN`, `REVIEWER`, `EMPLOYEE` |
| `GET` | `/api/v1/ap/discrepancies` | Query active discrepancy queue with severity filtering | `ADMIN`, `REVIEWER` |
| `POST` | `/api/v1/ap/discrepancies/{id}/resolve` | Submit reviewer resolution (adjust, dispute, approve) | `ADMIN`, `REVIEWER` |
| `POST` | `/api/v1/ap/approvals/{match_run_id}` | Record formal managerial sign-off | `ADMIN`, `REVIEWER` |
| `GET` | `/api/v1/ap/export/{invoice_id}` | Generate ERP payment voucher payload | `ADMIN`, `REVIEWER`, `AUDITOR` |

---

## 5. Backward Compatibility & Zero-Regression Commitments

1. **Authentication & Security:** Unchanged. All existing JWT, RBAC, password security, and tenant scoping rules remain identical.
2. **Document Pipeline:** Invoices, contracts, and forms uploaded to the system continue through OCR, layout analysis, classification, and field extraction without interference.
3. **Database Integrity:** Existing tables (`documents`, `invoice_details`, `classifications`, `validation_runs`, `review_queue`) remain strictly untouched.
4. **Persistent Volumes:** Docker volumes (`postgres_data`, `doc_storage`, `model_artifacts`) remain untouched and protected against pruning.
5. **UI Experience:** Existing navigation and document views are preserved, while dedicated AP automation views (`/ap/matching`, `/ap/purchase-orders`, `/ap/discrepancies`) are added to the navigation shell for authorized roles.
