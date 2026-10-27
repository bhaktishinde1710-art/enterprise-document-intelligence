# DocOps Agent Architecture, Security Boundaries & Tool Reference

## 1. Executive Summary

The **DocOps Assistant Agent** is an autonomous investigation copilot embedded within the Enterprise Document Intelligence Platform. It investigates complex Accounts Payable discrepancies, audits reconciliation findings against supporting Purchase Orders and Goods Receipts, provides grounded human explanations with factual citations, and prepares review dossiers.

---

## 2. Epistemological Grounding & Evidence Separation

To eliminate AI hallucinations in financial auditing, the agent architecture enforces **three distinct epistemological tiers**:

```mermaid
flowchart TD
    Tier1["Tier 1: Verified Source Facts (Confidence: 100% or OCR Score)<br/>Direct coordinates, bounding boxes, raw document text."]
    Tier2["Tier 2: Deterministic Results (Confidence: 1.0)<br/>Arithmetic verification, PO tolerance rules, unit price delta."]
    Tier3["Tier 3: Recommendations Awaiting Review (Confidence: Variable)<br/>Escalation guidance, proposed credit adjustments."]

    Tier1 --> Evidence["EvidenceCollector Engine"]
    Tier2 --> Evidence
    Tier3 --> Evidence
    Evidence --> Markdown["Rendered Dossier with Grounded Citations"]
```

---

## 3. Security Boundaries & Forbidden Actions

The DocOps agent is strictly bounded. It operates in an advisory and investigative capacity and is barred by software-level invariant checks from executing high-risk financial or operational tasks:

### Forbidden Actions Registry (`FORBIDDEN_AGENT_ACTIONS`)
- ❌ `execute_payment`: Autonomous disbursement of funds is prohibited.
- ❌ `release_funds`: Bypassing human accounting controls is barred.
- ❌ `delete_database`: Data destruction operations are blocked.
- ❌ `execute_shell`: Shell execution is barred.
- ❌ `run_sql`: Raw unparameterized SQL execution is barred.
- ❌ `modify_user_role`: Privilege escalation is prohibited.
- ❌ `revoke_audit_logs`: Tampering with immutable audit logs is prohibited.

### Sensitive Data Masking & Exfiltration Prevention
- Agent outputs are piped through `check_and_mask_exfiltration()`.
- Automatically redacts IBANs, Credit Card Numbers, and SSNs.
- Sanitizes inbound prompts against adversarial prompt injection via `sanitize_untrusted_text()`.

---

## 4. Agent Tool Catalog

| Tool Name | Class Name | Permissions Required | Description |
| :--- | :--- | :--- | :--- |
| `get_document_text` | `GetDocumentTextTool` | `DOC_READ` | Fetches extracted OCR text, confidence scores, and line bounding boxes for a document. |
| `get_po_details` | `GetPODetailsTool` | `AP_READ` | Retrieves contracted Purchase Order line items, quantities, agreed unit pricing, and status. |
| `get_grn_details` | `GetGRNDetailsTool` | `AP_READ` | Retrieves Goods Receipt Notes, warehouse receipt timestamps, and received quantities. |
| `get_discrepancy_details` | `GetDiscrepancyDetailsTool` | `AP_READ` | Retrieves active reconciliation findings, variance amounts, and violated tolerance rules. |
| `calculate_variance` | `CalculateVarianceTool` | `AP_READ` | Deterministically computes percentage and absolute delta between invoice lines and PO lines. |
| `recommend_escalation` | `RecommendEscalationTool` | `AP_WRITE` | Drafts formal review recommendation and justification note for human controller approval. |
