# Multi-Agent Enterprise Finance, Procurement & Forensic Risk Architecture

## 1. Executive Architecture Overview

The **Enterprise Document Intelligence Platform (EDIP)** has evolved from a single-agent Accounts Payable automation utility into an industry-grade **Multi-Agent Enterprise Finance, Procurement & Risk Intelligence Platform**.

Rather than relying on monolithic rule-checking or single-prompt LLM calls, the platform employs a specialized ensemble architecture. The ensemble is composed of four autonomous personas executing structured delegations, evidence-based cross-examinations, and composite risk syntheses.

```mermaid
flowchart TD
    Client["Enterprise Client (UI / API / ERP)"] --> Gateway["FastAPI REST /api/v1/multi-agent"]
    Gateway --> Controller["Chief Controller & Orchestrator"]
    
    subgraph Specialist_Ensemble["Specialist Agent Ensemble"]
        Recon["Reconciliation & AP Specialist"]
        Proc["Procurement & Legal Specialist"]
        Fraud["Fraud & Forensic Risk Specialist"]
    end
    
    Controller -- "1. DELEGATION (Audit Tasks)" --> Recon
    Controller -- "1. DELEGATION (Contract Tasks)" --> Proc
    Controller -- "1. DELEGATION (Forensic Tasks)" --> Fraud
    
    Recon -- "2. RESPONSE (Math & 3-Way Match)" --> Controller
    Proc -- "2. RESPONSE (SLA & Rate Card)" --> Controller
    Fraud -- "2. RESPONSE (Anti-Structuring)" --> Controller
    
    Controller -- "3. CHALLENGE (Cross-Agent Variance)" --> Fraud
    Controller -- "4. CONSENSUS (Weighted Synthesis)" --> DB[("PostgreSQL Multi-Agent Session & Findings")]
    Controller --> Metrics["Prometheus Telemetry Engine"]
    Controller --> Dossier["Executive Action Dossier"]
```

---

## 2. Agent Personas & Specialization Matrix

| Agent Persona | Role Title | Primary Capabilities & Domain Focus | Key Findings Emitted |
| :--- | :--- | :--- | :--- |
| **`CHIEF_CONTROLLER`** | Lead Financial Orchestrator | Task decomposition, specialist delegation, inter-agent debate management, weighted composite risk calculation, and executive verdict issuance. | `CONSENSUS_REACHED`, `INTER_AGENT_CHALLENGE`, `EXECUTIVE_DOSSIER_COMPILED` |
| **`RECONCILIATION_SPECIALIST`** | AP & 3-Way Matching Auditor | Line-item arithmetic verification ($Q \times P = \text{Total}$), PO unit-price and total variance tolerance validation, GRN quantity matching, unordered line item detection. | `LINE_ITEM_ARITHMETIC_MISMATCH`, `PO_TOTAL_TOLERANCE_EXCEEDED`, `LINE_UNIT_PRICE_VARIANCE`, `HEADER_SUM_DISCREPANCY` |
| **`PROCUREMENT_SPECIALIST`** | Procurement Legal & Contract Auditor | Master Services Agreement (MSA) validity, contract rate-card ceilings, payment term discount capture (e.g. 2/10 Net 30), and SLA penalty deduction clauses. | `EXPIRED_CONTRACT_TERMS`, `CONTRACT_CAP_EXCEEDED`, `EARLY_PAYMENT_DISCOUNT_AVAILABLE`, `CONTRACTUAL_SLA_PENALTY_CLAUSE_ACTIVE` |
| **`FRAUD_RISK_SPECIALIST`** | Forensic Financial Risk Specialist | Anti-structuring (invoice splitting detection just below single-approver thresholds), exact/fuzzy duplicate billings, vendor velocity spikes, and unverified remittance changes. | `SUSPECTED_INVOICE_SPLITTING`, `DUPLICATE_INVOICE_SUBMISSION`, `SUSPECTED_FUZZY_DUPLICATE_INVOICE`, `INACTIVE_OR_SUSPENDED_VENDOR` |

---

## 3. Inter-Agent Communication Protocol

The platform implements an explicit, persistent inter-agent message protocol stored in `agent_delegation_messages`:

1. **`DELEGATION`**: Direct task assignment issued by the Chief Controller to one or more specialist personas with precise scope constraints and strictness parameters.
2. **`RESPONSE`**: Specialist agent return containing empirical findings, severity ratings, numeric financial impact, confidence coefficients, and source citations.
3. **`CHALLENGE`**: Cross-agent arbitration triggered when correlated anomalies are detected (e.g., when Reconciliation detects a price inflation variance while Fraud Forensics identifies an invoice splitting cluster below policy limits).
4. **`CONSENSUS`**: Ensemble synchronization establishing unified risk posture and executive settlement recommendations.

---

## 4. Multi-Axis Composite Risk Formulation

The Chief Controller computes an empirical composite risk score ($0.0 \le R_{\text{composite}} \le 100.0$) using weighted vector synthesis:

$$R_{\text{composite}} = w_{\text{recon}} \cdot R_{\text{recon}} + w_{\text{proc}} \cdot R_{\text{proc}} + w_{\text{fraud}} \cdot R_{\text{fraud}}$$

*Standard Weights:* $w_{\text{recon}} = 0.35$, $w_{\text{proc}} = 0.30$, $w_{\text{fraud}} = 0.35$.

### Deterministic Override Rules
- **Critical Fraud Override**: If $R_{\text{fraud}} \ge 70.0$ or any specialist emits a `CRITICAL` finding (e.g., invoice splitting, duplicate submission, or suspended vendor), $R_{\text{composite}}$ is immediately capped/elevated to $\ge 85.0$, `RiskLevel` is locked to `CRITICAL`, and recommendation is forced to `REJECT_FRAUD`.
- **Contract Expiration Override**: If an invoice is submitted against expired Master Agreement terms, recommendation is elevated to `ESCALATE_LEGAL`.
- **Straight-Through Settlement**: If $R_{\text{composite}} \le 15.0$ and 0 `WARNING`/`ERROR` findings exist, verdict is set to `AUTO_APPROVE`.

---

## 5. Persistence Schema & Migration Architecture

Applied via Alembic migration `0007_phase9_multi_agent_intelligence.py`:

- **`multi_agent_sessions`**: Tracks session UUID, case/document linkage, 4-axis risk breakdown (`reconciliation_risk`, `procurement_risk`, `fraud_risk`, `operational_risk`), composite risk score, risk level, and executive verdict.
- **`specialist_agent_findings`**: Stores granular findings with persona ownership, finding type, severity (`INFO`, `WARNING`, `ERROR`, `CRITICAL`), confidence score, financial impact (\$ at risk), and JSON-encoded evidence citations.
- **`agent_delegation_messages`**: Maintains the durable audit transcript of delegations, responses, challenges, and consensus.

---

## 6. Observability & Telemetry

Exposed via standard Prometheus metrics format at `/metrics`:
- `multi_agent_investigations_total{status, risk_level, recommendation}`
- `multi_agent_risk_scores_histogram{risk_level}`
- `multi_agent_findings_total{persona, finding_type, severity}`
