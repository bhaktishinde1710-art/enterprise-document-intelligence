# Enterprise Document Intelligence Platform

> **An Enterprise-Grade Document AI + MLOps + Full-Stack System for Invoices, Contracts, and Forms.**

---

## 📌 1. Project Purpose & Core Capabilities

The **Enterprise Document Intelligence Platform** is an end-to-end, multi-container system that automates the transformation of unstructured enterprise documents (PDFs, scans, images) into structured, validated data.

### Key Capabilities
- **OCR & Spatial Layout Analysis**: High-accuracy text extraction via Tesseract with bounding box coordinates, layout segmentation, and reading order reconstruction.
- **AI Document Classification**: TF-IDF Vectorization + Logistic Regression classifier categorizing documents into `INVOICE`, `CONTRACT`, and `FORM` with confidence thresholds.
- **Hierarchical Field Extraction**:
  - **Invoices**: Vendors, invoice numbers, line items, subtotals, taxes, and total amounts.
  - **Contracts**: Parties, effective/expiry dates, governing law, notice periods, and liability caps.
  - **Forms**: Key-value fields, checkboxes, applicant identity, and completeness ratios.
- **Deterministic Business Validation Engine**: Automated cross-field math checks (e.g. $\text{subtotal} + \text{tax} = \text{total}$) and completeness rules.
- **Human-in-the-Loop Review Queue**: Low-confidence or failed validations auto-route to review workspaces with audit-logged corrections.
- **Privacy & PII Protection**: Automated detection of emails, phone numbers, and SSNs with non-destructive redactions producing separate visual artifacts.
- **Deadline Tracking & Scheduled Notifications**: Automated detection of invoice payment dates and contract renewal/notice deadlines with sweep notifications.
- **Enterprise Search**: Full-text and structured faceted search with RBAC row-level scoping.
- **MLOps & Governance Lifecycle**:
  - DVC dataset versioning and provenance tracking.
  - MLflow experiment tracking and model registry.
  - Statistical data drift monitoring (PSI and Kolmogorov-Smirnov tests).
  - Controlled automated model retraining pipeline with human approval and safe rollback gates.
- **Production Containerization & Observability**: Multi-service Docker Compose with Prometheus metrics exposition and provisioned Grafana dashboards.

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

## 7. Testing Commands

### Backend Automated Test Suite
```bash
cd backend
python -m pytest tests/ -v
```
*Executes all 245 unit, integration, and E2E regression tests across 24 modules.*

### Run Phase 24 E2E Integration Suite Only
```bash
cd backend
python -m pytest tests/test_e2e_integration_phase24.py -v
```

### Frontend TypeScript & Production Build Verification
```bash
cd frontend
npm run build
```
*Compiles 1,606 modules with zero errors using TypeScript static checks (`tsc`) and Vite.*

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
