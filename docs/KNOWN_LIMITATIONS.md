# Known Limitations & Enterprise Boundaries

This document provides transparent documentation of known architectural boundaries, technical limitations, and unimplemented integrations in the Multi-Agent Enterprise Finance, Procurement & Risk Intelligence Platform.

---

## 1. No Automated Financial Disbursements
- **Deliberate Design Limitation:** The platform deliberately **does not** initiate automated bank transfers, ACH disbursements, or credit adjustments.
- **Rationale:** In enterprise finance operations, automated disbursements based on AI recommendations present unacceptable financial and compliance risks.
- **Enforcement:** Resolution decisions (`APPROVE_MANUAL`, `CREDIT_NOTE_REQUESTED`, `REJECT_INVOICE`, `DISPUTED`) record audit flags and prepare downstream tasks for human AP personnel. All payment releases must occur within existing ERP authorization matrixes.

---

## 2. ERP System Integration Gaps
- **Current State:** The platform provides fully normalized relational schemas and REST APIs for Vendors, Purchase Orders, Goods Receipts, and Invoices.
- **Integration Boundary:** Direct bi-directional live connectors (e.g. SAP RFC/BAPI, Oracle NetSuite SuiteTalk, Workday Financials) are **not implemented out of the box**.
- **Workaround:** Enterprise ingestion currently operates via batch staging endpoints (`/api/v1/ap/reconcile`), JSON payload imports, or document OCR extraction. Direct ERP synchronizers require custom webhook/middleware deployment.

---

## 3. Data Sufficiency Thresholds for AI Telemetry
- **Supplier Scoring:** The Supplier Intelligence Agent enforces a minimum threshold of $\ge 3$ completed transaction cycles (PO + GRN) before generating reliable performance ratings. Suppliers with fewer transactions will receive `INSUFFICIENT_SUPPLIER_HISTORY` notices and a baseline risk score (15.0).
- **Cash Flow Projections:** The Forecasting & BI Agent requires $\ge 3$ historical monthly billing cycles to project debt trends. If historical depth is insufficient, forward predictive modeling is disabled to prevent hallucinated run-rates.

---

## 4. OCR & Vision Engine Fallback
- **PaddleOCR:** PaddleOCR integration is configured with an automated fallback. On platforms lacking CUDA GPUs or required PaddleOCR runtime binaries, the system automatically falls back to Tesseract OCR and pypdfium2 extraction.
- **Scanned Image Degradation:** Extremely degraded scans (< 150 DPI) or handwritten invoices may require human-in-the-loop validation via the Review Queue.

---

## 5. Client-Side Chunk Size Optimization
- **Production Asset Warning:** The minified single bundle `dist/assets/index-BvgquA-S.js` currently exceeds 500 kB (1,231 kB minified, 297 kB gzipped) due to large charting and visualization libraries (`recharts`, Lucide icons).
- **Recommended Future Enhancement:** Implement code-splitting via `React.lazy()` and dynamic imports for specialized analytics and monitoring views to optimize initial page load times on low-bandwidth networks.
