# Multi-Agent Enterprise Finance, Procurement & Risk Intelligence Platform

> **An Enterprise-Grade Autonomous Multi-Agent AI System + Document Intelligence + MLOps Platform for AP Automation, Contract Compliance, and Forensic Risk Mitigation.**

---

## 📌 1. Project Purpose & Core Capabilities

The **Multi-Agent Enterprise Finance, Procurement & Risk Intelligence Platform** automates the end-to-end audit, reconciliation, and discrepancy resolution lifecycle across unstructured documents (invoices, contracts, warehouse receipts) and enterprise financial master records.

### Key Capabilities
- **Autonomous Multi-Agent Investigation Architecture**:
  - **Finance Matching Agent**: Deterministic 3-way matching between invoice, PO, and goods receipt notes (GRN). Identifies price variances, quantity shortfalls, and line-item math mismatches.
  - **Supplier Intelligence Agent**: Analyzes vendor reliability, delivery timeliness, quality rejection rates, and data sufficiency thresholds ($\ge 3$ cycles).
  - **Contract Compliance Agent**: Flags expired commercial agreements, cumulative monetary cap overruns, early payment settlement discounts (e.g. 2/10 Net 30), and active SLA penalty clauses.
  - **Fraud & Anomaly Agent**: Detects duplicate invoice numbers, invoice splitting/structuring under internal approval limits ($10k / $50k), and altered remittance bank details.
  - **Forecasting & BI Agent**: Categorizes overdue debt into standard aging buckets (0-30d, 31-60d, 61-90d, 90+d) and projects run-rate obligations with data sufficiency guardrails.
  - **Workflow Resolution Agent**: Synthesizes cross-agent consensus, produces actionable follow-up tasks, and drafts vendor communications marked `DRAFT_PENDING_APPROVAL` (never auto-sent).
- **Private Enterprise Finance Copilot & Layout-Aware Document RAG**:
  - Conversational interface at `/copilot` for querying authorized documents, invoices, purchase orders, contracts, investigations, and supplier analytics.
  - **Private Inference Tier**: Dual-mode architecture supporting local Ollama models (`llama3.2`, `nomic-embed-text`) and a built-in deterministic offline intelligence engine with zero external dependencies.
  - **Zero Public Internet Egress**: Corporate documents, pricing, and bank details never exit the secure enterprise perimeter.
  - **Evidence Grounding & Verified Citations**: Every generated statement is backed by verifiable document citations (filename, page number, clause heading).
  - **Governance Safeguards**: Strict draft quarantine for supplier messages; zero automated monetary disbursements.
- **Human-in-the-Loop Review & Case Resolution**:
  - Full case assignment, missing document requests, and formal resolution decisions (`APPROVE_MANUAL`, `CREDIT_NOTE_REQUESTED`, `REJECT_INVOICE`, `DISPUTED`).
  - Strict human authorization controls: **zero automated disbursements**.
- **OCR & Spatial Layout Analysis**: High-accuracy text extraction via Tesseract with bounding box coordinates, layout segmentation, and reading order reconstruction.
- **AI Document Classification**: TF-IDF Vectorization + Logistic Regression classifier categorizing documents into `INVOICE`, `CONTRACT`, and `FORM` with confidence thresholds.
- **Hierarchical Field Extraction & Deterministic Validation**: Automated cross-field math checks, completeness rules, and PII redaction.
- **Enterprise Security & Observability**:
  - Granular RBAC with permission matrix (`AP_REVIEW`, `AP_APPROVE`).
  - Immutable audit trail persisted in PostgreSQL with strict ORM event listener protections.
  - Prometheus metrics exposition and provisioned Grafana dashboards.
  - DVC dataset versioning and MLflow experiment tracking.

---

## 2. Architecture & Technology Stack

```mermaid
graph TD
    User([Browser / Client]) -->|HTTP :3000| Nginx[Frontend Nginx Proxy]
    Nginx -->|Static SPA| ReactUI[React 18 + Vite SPA]
    Nginx -->|Reverse Proxy /api/, /health| FastAPI[FastAPI Backend :8000]
    
    FastAPI --> Postgres[(PostgreSQL 15)]
    FastAPI --> DocStore[(Storage Volume)]
    FastAPI --> MLflow[MLflow Server :5000]
    FastAPI -->|/metrics| Prometheus[Prometheus :9090]
    Prometheus --> Grafana[Grafana :3001]
```

### Technology Stack
- **Backend API**: Python 3.10+, FastAPI, SQLAlchemy, Pydantic v2, Uvicorn.
- **Frontend SPA**: React 18, TypeScript, Vite 5, Tailwind CSS, Lucide Icons, Recharts.
- **Database**: PostgreSQL 15 (Docker) / SQLite (isolated unit testing).
- **OCR Engine**: Tesseract OCR (with `pypdfium2` and `Pillow`).
- **Machine Learning & MLOps**: Scikit-Learn, MLflow v2.14, DVC, SciPy (PSI & KS tests).
- **Monitoring & Metrics**: Prometheus client library, Grafana 11.0.
- **Containerization**: Docker, Docker Compose, Alpine Linux images.

---

## 3. Repository Structure

```
enterprise-document-intelligence/
├── backend/                             # FastAPI Backend Service
│   ├── app/                             # Application core
│   │   ├── api/v1/endpoints/            # REST API route controllers
│   │   ├── core/                        # Configuration, security, RBAC, metrics
│   │   ├── database/                    # Engine, base classes, init_db.py
│   │   ├── models/                      # SQLAlchemy ORM database models
│   │   ├── schemas/                     # Pydantic request/response schemas
│   │   └── services/                    # Extraction, OCR, PII, search, retraining
│   ├── tests/                           # 24 pytest test suites (245 tests)
│   ├── Dockerfile                       # Hardened non-root Python 3.10-slim container
│   └── entrypoint.sh                    # Unix LF startup script (init_db + uvicorn)
├── frontend/                            # React 18 Single Page Application
│   ├── src/                             # Pages, layout, components, context, services
│   ├── Dockerfile                       # Multi-stage build (node:20-alpine -> nginx:alpine)
│   ├── nginx.conf                       # Production proxy configuration (50M upload size)
│   └── package.json                     # Frontend dependencies
├── data/                                # Versioned dataset directories (raw, interim, processed)
├── docs/                                # Technical architecture, guides, and reports
│   ├── ARCHITECTURE.md                  # Comprehensive system architecture
│   ├── API_DOCUMENTATION.md             # Complete REST API reference
│   ├── DATASET_DOCUMENTATION.md         # Corpus distribution and split strategy
│   ├── DEPLOYMENT.md                    # Docker deployment and operational guide
│   ├── TESTING.md                       # Test inventory and regression report (245 tests)
│   ├── SECURITY_REVIEW.md               # Cryptographic, RBAC, and file upload hardening
│   ├── KNOWN_LIMITATIONS.md             # Transparent boundaries and constraints
│   ├── DEMO_GUIDE.md                    # 6 end-to-end reproducible demonstrations
│   └── FINAL_PROJECT_REPORT.md          # Project handover and sign-off summary
├── monitoring/                          # Observability configuration
│   ├── prometheus/                      # prometheus.yml scrape job & alert rules
│   └── grafana/                         # Datasource provisioning & dashboards
├── docker-compose.yml                   # Production 6-service orchestration
├── .env.example                         # Environment variables template
└── requirements.txt                     # Backend Python dependencies
```

---

## 4. Prerequisites & Environment

- **Operating System**: Windows 10/11, Ubuntu 20.04+, or macOS.
- **Python**: Version 3.10 or 3.11.
- **Node.js**: Version 20.x or 18.x (with `npm`).
- **OCR Tooling**: Tesseract OCR installed on host (or pre-installed in Docker image).
- **Docker**: Docker Desktop (Windows/macOS) or Docker Engine 20.10+ (Linux) with Compose v2.20+.

---

## 5. Local Development Setup (Windows / Native)

### Step 1: Clone and Configure Environment
```powershell
# Navigate to repository
cd d:\EnterpriseDocumentPlatform\enterprise-document-intelligence

# Copy environment variables template
Copy-Item .env.example .env
```

### Step 2: Backend Virtual Environment & Dependencies
```powershell
# Navigate to backend
cd backend

# Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install requirements
pip install -r ..\requirements.txt
```

### Step 3: Initialize Database Schema & Seed Baseline Data
```powershell
# Initializes PostgreSQL / SQLite tables and idempotently seeds default admin & models
python -m app.database.init_db
```

### Step 4: Run Backend Server
```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
*Backend API available at: `http://localhost:8000`*  
*Interactive Swagger Docs: `http://localhost:8000/api/v1/docs`*

### Step 5: Frontend Setup & Dev Server
```powershell
# In a new terminal, navigate to frontend
cd frontend

# Install packages
npm install

# Start Vite dev server
npm run dev
```
*Frontend UI available at: `http://localhost:5173`*

---

## 6. Production Docker Deployment

Deploy all 6 services with a single command:

```bash
# Validate Compose configuration syntax
docker compose config

# Build and start all 6 containers in detached mode
docker compose up -d --build
```

### Deployed Services & Port Directory

| Service | Container Name | URL / Port | Purpose |
| :--- | :--- | :--- | :--- |
| **Frontend** | `doc_intelligence_frontend` | `http://localhost:3000` | React Web SPA & Nginx reverse proxy |
| **Backend API** | `doc_intelligence_backend` | `http://localhost:8000` | FastAPI core and Swagger UI |
| **PostgreSQL** | `doc_intelligence_postgres` | `localhost:5432` | Relational database storage |
| **MLflow UI** | `doc_intelligence_mlflow` | `http://localhost:5000` | Experiment tracking & model catalog |
| **Prometheus** | `doc_intelligence_prometheus` | `http://localhost:9090` | Time-series metrics and targets |
| **Grafana** | `doc_intelligence_grafana` | `http://localhost:3001` | Operational telemetry dashboards |

### Stopping Docker Services
```bash
# Stop containers (preserves volume data)
docker compose stop

# Teardown containers and networks
docker compose down
```

---

## 6. Demonstration Seed Dataset Command

To seed the 5 coherent fictional demonstration scenarios (Apex clean match, NexaTech variance, Valyrian expired contract, Meridian fraud alert, NovaTech data sufficiency), run:

```bash
docker exec doc_intelligence_backend python -m app.scripts.seed_demo_investigations
```
*Note: This command is idempotent, strictly fictional, and is never executed automatically on normal startup.*

---

## 7. Testing & Verification Commands

### Full Backend Automated Test Suite
```bash
docker exec doc_intelligence_backend pytest /app/backend/tests
```
*Executes all 365 unit, integration, and E2E regression tests across 34 modules (365 passed, 0 failed).*

### Multi-Agent Orchestrator Suite Only
```bash
docker exec doc_intelligence_backend pytest /app/backend/tests/test_investigation_orchestrator.py
```
*Executes all 11 multi-agent tests verifying error isolation, math checks, contract rules, fraud anomaly detection, and RBAC enforcement (11 passed).*

### Private Finance Copilot Test Suite
```bash
docker exec doc_intelligence_backend pytest /app/backend/tests/test_copilot.py -v
```
*Executes all 11 unit and integration tests covering RAG chunking, citation verification, prompt injection defense, specialist tool execution, and tenant isolation (11 passed).*

### End-to-End Workflow Verification Script
```bash
docker exec doc_intelligence_backend python /app/backend/tests/verify_multi_agent_e2e_workflow.py
```
*Verifies 8 sequential phases: real JWT login, listing, detail fetch, reviewer assignment, documentation request, human resolution, immutable audit trail verification, and agent status.*

### Frontend TypeScript & Production Build Verification
```bash
cd frontend
npx tsc --noEmit
npm run build
```
*Compiles 2,424 modules with zero errors using TypeScript static checks (`tsc`) and Vite.*

---

## 8. Documentation Index

- [`docs/COPILOT_ARCHITECTURE.md`](docs/COPILOT_ARCHITECTURE.md): System design, RAG pipeline, specialist tool integration, dual-mode private inference tier.
- [`docs/COPILOT_SETUP.md`](docs/COPILOT_SETUP.md): Setup instructions for Ollama local inference, Docker copilot profile, and deterministic offline engine.
- [`docs/COPILOT_SECURITY.md`](docs/COPILOT_SECURITY.md): Zero-egress privacy, tenant isolation, prompt injection defenses, and zero automated disbursements.
- [`docs/COPILOT_EVALUATION.md`](docs/COPILOT_EVALUATION.md): Test verification matrix, benchmark metrics, groundedness rates, and latency targets.
- [`docs/MULTI_AGENT_ARCHITECTURE.md`](docs/MULTI_AGENT_ARCHITECTURE.md): Specialist agent responsibilities, execution lifecycle, timeout boundaries, and deterministic math.
- [`docs/DEMO_GUIDE.md`](docs/DEMO_GUIDE.md): Complete navigation and scenario demonstration script for stakeholders.
- [`docs/TEST_RESULTS.md`](docs/TEST_RESULTS.md): Detailed verification metrics, test inventories, and health statuses.
- [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md): Transparent boundaries (no automated disbursements, ERP connectors, OCR fallbacks).


---

## 8. Default Credentials for Evaluation

| User Role | Username | Email | Password |
| :--- | :--- | :--- | :--- |
| **Administrator** | `admin` | `admin@enterprise.io` | `AdminPass123!` |
| **Grafana Admin** | `admin` | — | `admin` |

---

## 9. Dataset & Machine Learning Limitations

- **Dataset Scope**: The document classifier baseline was trained on 360 synthetic documents (120 invoices, 120 contracts, 120 forms) generated using standard templates and Faker. English text only.
- **OCR Limitations**: Optimal accuracy requires 150+ DPI scans with minimal skew. Degraded scans automatically route to the human review queue.
- **Governance**: Candidate models retrained by the pipeline are strictly **never automatically deployed to production**; explicit administrative approval is enforced.
- **Reference Document**: See [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md) for full details.

---

## 10. Troubleshooting

- **Port 5432 / 8000 / 3000 Already in Use**: Remap host published ports on the left side in `docker-compose.yml`.
- **Upload Returns HTTP 413 (Entity Too Large)**: Ensure both Nginx `client_max_body_size 50M;` and backend `MAX_UPLOAD_SIZE_MB=25` are aligned.
- **Docker Desktop on Windows**: Ensure the Docker Desktop Windows application is running in the system tray before running `docker compose up`.
