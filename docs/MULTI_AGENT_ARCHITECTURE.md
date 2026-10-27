# Multi-Agent Enterprise Finance, Procurement & Risk Intelligence Architecture

## 1. System Overview & Core Philosophy

The Multi-Agent Enterprise Finance, Procurement & Risk Intelligence Platform enhances the core Document Intelligence Platform with an autonomous, specialized multi-agent orchestration tier. 

Rather than relying on a single, monolithic large language model with free-form arithmetic and unpredictable hallucination risks, the architecture employs **six deterministic specialist agents** governed by a centralized **Investigation Orchestrator**. Each specialist operates strictly within its domain with bounded execution contexts, deterministic arithmetic calculation engines, explicit data sufficiency thresholds, and strict human authorization checkpoints.

```mermaid
graph TD
    User([Finance Reviewer / Auditor]) --> UI[Enterprise SaaS UI - Port :3000]
    UI -->|REST API + JWT| API[FastAPI Orchestrator Gateway]
    
    subgraph MultiAgentOrchestrator [Investigation Orchestrator]
        IO[Orchestrator Engine] --> AG1[1. Finance Matching Agent]
        IO --> AG2[2. Supplier Intelligence Agent]
        IO --> AG3[3. Contract Compliance Agent]
        IO --> AG4[4. Fraud & Anomaly Agent]
        IO --> AG5[5. Forecasting & BI Agent]
        IO --> AG6[6. Workflow Resolution Agent]
    end

    API --> MultiAgentOrchestrator
    MultiAgentOrchestrator --> DB[(PostgreSQL 15 - Audit & Sessions)]
    MultiAgentOrchestrator --> AuditLog[Immutable Audit Trail]
```

---

## 2. Specialist Agent Responsibilities & Bounds

| Agent Name | Persona ID | Primary Responsibilities | Deterministic Calculation Boundaries | Data Sufficiency Rules |
| :--- | :--- | :--- | :--- | :--- |
| **Finance Matching Agent** | `FINANCE_MATCHING_AGENT` | 3-way matching between invoice, purchase order (PO), and goods receipt notes (GRN). Identifies price variances, quantity shortfalls, line-item arithmetic discrepancies, and missing warehouse records. | Strictly uses Python Decimal arithmetic for tolerance calculations: `(abs(inv_price - po_price) / po_price) * 100`. Zero LLM arithmetic. | Marked `SUFFICIENT` if both invoice and PO line items are present; flags `MISSING_GOODS_RECEIPT` if warehouse documentation is absent. |
| **Supplier Intelligence Agent** | `SUPPLIER_INTELLIGENCE_AGENT` | Evaluates vendor risk based on delivery timeliness, historical goods receipt rejection rates, and profile verification. | Calculates delivery delay in business days `(receipt_date - expected_delivery_date)` and rejection rate `(rejected_qty / received_qty) * 100`. | Minimum threshold: $\ge 3$ fulfilled historical PO cycles. If $< 3$, outputs `INSUFFICIENT_SUPPLIER_HISTORY` with baseline neutral risk (15.0). |
| **Contract Compliance Agent** | `CONTRACT_COMPLIANCE_AGENT` | Validates invoices against commercial master services agreements (MSAs). Verifies contract expiration, cumulative monetary spend caps, payment terms alignment, and SLA penalty clauses. | Cumulative spend vs cap calculation: `sum(prior_invoices) + current_invoice > contract_value`. Computes early payment discount savings (e.g. 2/10 Net 30). | Marked `SUFFICIENT` if an active or recently expired contract record exists in the tenant; flags `MISSING_CONTRACT_RECORD` otherwise. |
| **Fraud & Anomaly Agent** | `FRAUD_ANOMALY_AGENT` | Screens for duplicate invoice numbers, invoice structuring/splitting under internal approval thresholds ($10,000 / $50,000), and unverified remittance bank details. | Uses exact string matching, cryptographic SHA-256 hash checks, and aggregate sliding window transaction sums over 7-day intervals. | Requires vendor bank master records to confirm remittance alignment; flags unverified bank changes as high risk. |
| **Forecasting & BI Agent** | `FORECASTING_BI_AGENT` | Categorizes debt into aging buckets (Current 0-30d, 31-60d, 61-90d, 90+d overdue) and projects cash outflow requirements. | Uses empirical historical averages across completed billing cycles. Never fabricates probabilistic trends without historical basis. | Requires $\ge 3$ distinct monthly billing cycles. If $< 3$, explicitly outputs `INSUFFICIENT_DATA_FOR_PREDICTIVE_FORECAST`. |
| **Workflow Resolution Agent** | `WORKFLOW_RESOLUTION_AGENT` | Synthesizes findings across all 5 specialist agents into an actionable resolution strategy, draft communications, and assigned follow-up tasks. | Strictly advisory synthesis: produces structured task actions (`TASK_PRICE_VARIANCE_APPROVAL`, `TASK_LEGAL_CONTRACT_REVIEW`). Draft correspondence marked `DRAFT_PENDING_APPROVAL`. | Always requires prior agent execution results. Imposes `requires_human_authorization = True` on all vendor communications and financial adjustments. |

---

## 3. Orchestration Engine & Execution Lifecycle

### Lifecycle Stages
1. **Context Initialization**:
   - Validates caller authentication, RBAC permission (`AP_REVIEW`), and tenant boundary.
   - Gathers document references, vendor profile, linked purchase order, warehouse receipts, and commercial agreements from PostgreSQL.
2. **Specialist Agent Execution (Isolated Sandbox)**:
   - Each agent executes with a strict 30-second timeout limit.
   - If an individual agent throws an unhandled exception or times out, the orchestrator catches the failure, records status `FAILED` in `agent_execution_statuses_json`, and continues orchestrating the remaining agents.
3. **Consensus & Multi-Axis Risk Synthesis**:
   - The orchestrator aggregates findings and computes four orthogonal risk scores:
     $$\text{Composite Risk} = 0.35 \times \text{Reconciliation} + 0.25 \times \text{Procurement} + 0.25 \times \text{Fraud} + 0.15 \times \text{Operational}$$
   - Severity is mapped into four standard enterprise bands: `LOW` ($< 25$), `MEDIUM` ($25 - 49$), `HIGH` ($50 - 74$), `CRITICAL` ($\ge 75$).
4. **Action Synthesis & Task Generation**:
   - The Workflow Resolution Agent generates follow-up tasks and prepared draft communications.
5. **Session & Audit Persistence**:
   - Creates a `MultiAgentSession` and individual `SpecialistAgentFinding` records.
   - Emits an immutable audit log event (`INVESTIGATION_COMPLETED`) in PostgreSQL.

---

## 4. Human-in-the-Loop Governance & Safety Guardrails

1. **No Automated Disbursements**: Under no circumstances does any agent or background task trigger automated fund disbursement or bank transfers. All resolutions require explicit human approval via the `/api/v1/investigations/{id}/resolve` endpoint.
2. **Draft Message Quarantine**: All vendor emails, dispute notices, and credit note requests generated by the agents are saved with status `DRAFT_PENDING_APPROVAL` and `requires_human_authorization: true`. The platform cannot send external emails without human review.
3. **RBAC Separation of Concerns**:
   - `EMPLOYEE`: Read-only document access; cannot view, assign, or resolve investigation cases.
   - `AUDITOR`: Can view all investigations and findings (`AP_REVIEW`); cannot resolve cases.
   - `REVIEWER` & `ADMIN`: Authorized to request missing documentation, assign reviewers, and formally resolve investigations (`AP_APPROVE`).
4. **Audit Trail Immutability**: All investigation events (`INVESTIGATION_INITIALIZATION`, `AGENT_START_*`, `AGENT_FINISH_*`, `INVESTIGATION_ASSIGNED`, `REVIEW_REQUESTED`, `INVESTIGATION_RESOLVED`) are appended to an immutable JSON ledger. Database ORM event listeners block any SQL `UPDATE` or `DELETE` statements on audit entities.
