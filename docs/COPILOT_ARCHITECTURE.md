# Private Enterprise Finance Copilot: Architecture & System Design

## 1. Executive Summary

The **Private Enterprise Finance Copilot** is a high-assurance, privacy-first conversational intelligence layer integrated directly into the Enterprise Document Intelligence Platform. It provides financial analysts, procurement officers, risk managers, and auditors with conversational access to company documents, invoices, contracts, supplier performance metrics, forensic fraud signals, and the platform's six specialist investigation agents.

To ensure corporate compliance and banking-grade security, the Copilot adheres to two non-negotiable principles:
1. **Zero Public Internet Egress:** All LLM inference and embeddings run exclusively on private infrastructure (local Ollama daemon or the built-in deterministic offline intelligence engine). Confidential commercial documents, invoice totals, bank account numbers, and contract terms are never transmitted to third-party public APIs.
2. **Deterministic Evidence Grounding & Zero Automated Disbursements:** The Copilot answers only from verified retrieved documents, specialist agent execution traces, and database records. All supplier communications and payment decisions require explicit human authorization through the authorized approval workflow; no autonomous monetary transfers can be executed by the Copilot.

---

## 2. End-to-End System Architecture

```mermaid
flowchart TD
    subgraph Frontend["React 18 + TypeScript SaaS UI"]
        UI["Copilot UI (/copilot)"]
        Sidebar["Conversation History & Thread Selector"]
        Chat["Conversation Stream & Suggested Questions"]
        EvidenceDrawer["Corroborating Evidence & Citation Inspector"]
    end

    subgraph API["FastAPI Application Tier (/api/v1/copilot)"]
        Router["Copilot Router (JWT & RBAC Protected)"]
        TenantGuard["Multi-Tenant Isolation Filter"]
        Engine["Finance Copilot Orchestration Engine"]
    end

    subgraph Inference["Private Inference Tier (Zero-Egress)"]
        ProviderRouter{"Provider Selector"}
        Ollama["Local Ollama Daemon\n(llama3.2 / nomic-embed-text)"]
        Deterministic["In-Process Deterministic Intelligence Engine\n(Offline Fallback)"]
    end

    subgraph RAG["Document RAG & Knowledge Store"]
        Chunker["Layout & Page-Aware Semantic Chunker"]
        VectorDB["Hybrid Vector Cosine & SQL Text Index"]
        DocChunks[("document_chunks Table")]
    end

    subgraph SpecialistAgents["Six Enterprise Specialist Agents"]
        A1["Finance Matching Agent (3-Way Matching)"]
        A2["Supplier Intelligence Agent (Vendor Performance)"]
        A3["Contract Compliance Agent (Caps & Terms)"]
        A4["Fraud & Anomaly Agent (Duplicate & Benford)"]
        A5["Forecasting & BI Agent (Aging & Outflows)"]
        A6["Workflow Resolution Agent (Consensus)"]
    end

    subgraph Persistence["PostgreSQL 15 Enterprise DB"]
        ConvTable[("copilot_conversations")]
        MsgTable[("copilot_messages")]
        AuditTable[("audit_logs")]
    end

    UI -->|JWT Auth Header| Router
    Router --> TenantGuard
    TenantGuard --> Engine
    Engine --> ProviderRouter
    ProviderRouter -->|Primary Mode| Ollama
    ProviderRouter -->|Zero-Dependency Mode| Deterministic
    Engine --> Chunker
    Chunker --> DocChunks
    Engine --> VectorDB
    Engine --> SpecialistAgents
    Engine --> ConvTable
    Engine --> MsgTable
    Engine --> AuditTable
    Engine --> EvidenceDrawer
```

---

## 3. Core Architectural Subsystems

### A. Dual-Mode Private Inference Tier
The Copilot abstracts inference behind `BaseCopilotProvider`:
- **Local Ollama Daemon (`OllamaCopilotProvider`):** Direct HTTP communication over the internal Docker network (`http://ollama:11434` or host `http://localhost:11434`). Runs open-weights models (`llama3.2:3b`, `qwen2.5:7b`, `mistral:7b`) and embedding models (`nomic-embed-text`). Requests enforce strict timeouts (configurable via `COPILOT_REQUEST_TIMEOUT_SECONDS`) and connection boundary checks.
- **In-Process Deterministic Intelligence Engine (`DeterministicCopilotProvider`):** Active by default and serves as an instant offline fallback. It evaluates user queries against deterministic enterprise schemas, dispatches tool queries, extracts exact database facts, and produces citation-backed answers without requiring any external daemon or GPU.

### B. Layout-Aware Document RAG Pipeline
Document indexing operates idempotently via `DocumentRAGService`:
1. **Source Ingestion:** Indexes documents that have completed OCR, contract clause extraction, and invoice parsing.
2. **Semantic & Page Chunking:** Breaks document content into overlapping chunks (500–1000 characters with 100-character overlap), capturing page numbers, clause IDs (e.g., `Section 4.2 - Liquidated Damages`), and document classification tags.
3. **Hybrid Search Retrieval:** Combines SQL token matching with normalized cosine similarity over cached float embeddings. Strict `tenant_id` WHERE clauses ensure cross-tenant data leaks are mathematically impossible.
4. **Citation Extraction:** Every retrieved chunk yields a `CopilotCitation` containing document filename, page number, clause heading, and verbatim excerpt.

### C. Specialist Agent Integration & Controlled Tool Registry
The Copilot accesses platform records exclusively through `CopilotToolRegistry`:
| Tool Name | Specialist Agent / Domain | Purpose | Governance Rule |
| :--- | :--- | :--- | :--- |
| `search_documents` | OCR & Document Registry | Searches indexed invoices, contracts, POs | Tenant filtered |
| `get_document_details` | Extraction Tier | Retrieves structured totals, lines, dates | Tenant filtered |
| `search_investigations` | Multi-Agent Orchestrator | Searches active multi-agent review cases | RBAC checked |
| `get_investigation_details` | Multi-Agent Orchestrator | Retrieves agent risk scores and consensus | RBAC checked |
| `explain_invoice_flag` | Finance Matching & Fraud | Explains why an invoice was held | Deterministic calculation |
| `get_agent_findings` | All 6 Specialist Agents | Retrieves findings by persona | Verbatim evidence |
| `explain_agent_methodology` | All 6 Specialist Agents | Explains matching logic and formulas | Educational transparency |
| `search_suppliers` | Supplier Intelligence Agent | Queries vendor risk, on-time rate | Requires >= 3 cycles |
| `get_payables_summary` | Forecasting & BI Agent | Returns debt aging buckets & totals | Live aggregation |
| `draft_supplier_message` | Workflow Resolution Agent | Drafts vendor clarification notice | **Quarantined as DRAFT (requires human approval)** |

---

## 4. Database Schema

The Copilot introduces two additive tables in Alembic migration `0009_phase11_finance_copilot_rag`:

### `copilot_conversations`
- `id` (Integer PK, autoincrement)
- `conversation_uuid` (String(64), unique indexed)
- `user_id` (Integer FK -> users.id, ondelete CASCADE)
- `tenant_id` (String(64), indexed)
- `title` (String(255))
- `system_prompt_override` (Text, optional)
- `is_archived` (Boolean, default False)
- `created_at`, `updated_at` (DateTime with timezone)

### `copilot_messages`
- `id` (Integer PK, autoincrement)
- `message_uuid` (String(64), unique indexed)
- `conversation_id` (Integer FK -> copilot_conversations.id, ondelete CASCADE)
- `role` (Enum: `user`, `assistant`, `system`, `tool`)
- `content` (Text)
- `thought_process` (Text, optional)
- `citations_json` (Text JSON array of CopilotCitation)
- `tool_calls_json` (Text JSON array)
- `tool_results_json` (Text JSON)
- `evidence_json` (Text JSON array of CopilotEvidenceItem)
- `agent_executions_json` (Text JSON array of CopilotAgentExecution)
- `tokens_used` (Integer, telemetry)
- `latency_ms` (Float, telemetry)
- `created_at` (DateTime with timezone)

### `document_chunks`
- `id` (Integer PK, autoincrement)
- `chunk_uuid` (String(64), unique indexed)
- `document_id` (Integer FK -> documents.id, ondelete CASCADE)
- `tenant_id` (String(64), indexed)
- `document_type` (String(50))
- `page_number` (Integer, default 1)
- `section_heading` (String(255), optional)
- `content` (Text, indexed)
- `token_count` (Integer)
- `embedding_json` (Text JSON float vector)
- `metadata_json` (Text JSON)
- `created_at` (DateTime with timezone)
