# Enterprise Document Intelligence Platform — Installation & Setup Guide

## 1. Overview

The Enterprise Document Intelligence Platform (EDIP) is a production-grade, multi-tenant document processing and Accounts Payable (AP) automation platform. It features deep layout extraction, 3-way reconciliation (Invoice, Purchase Order, Goods Receipt Note), autonomous DocOps agent explanation, human-in-the-loop review cases, and full enterprise security observability.

---

## 2. System Prerequisites

### Hardware Requirements
| Component | Minimum Specification | Recommended Specification |
| :--- | :--- | :--- |
| **CPU** | 4 Cores (x86_64) | 8+ Cores (AVX2 supported) |
| **RAM** | 16 GB RAM | 32 GB RAM |
| **Disk Space** | 50 GB SSD | 200 GB NVMe SSD |
| **Network** | 100 Mbps NIC | 1 Gbps NIC |

### Software Prerequisites
- **Operating System:** Linux (Ubuntu 22.04 LTS+, RHEL 8/9, Rocky Linux) or Windows 10/11 / Windows Server with Docker Desktop (WSL2 backend).
- **Docker Engine:** Version 24.0.0 or higher.
- **Docker Compose:** Version 2.20.0 or higher.
- **Node.js (for local frontend development):** Node.js 18.x or 20.x LTS, npm 9+.
- **Python (for local backend development):** Python 3.10.x.
- **Tesseract OCR (optional local host testing):** Tesseract 5.0+ binary installed.

---

## 3. Clone Repository and Initial Setup

```bash
# Clone the repository
git clone https://github.com/enterprise/enterprise-document-intelligence.git
cd enterprise-document-intelligence

# Inspect directory structure
ls -la
```

---

## 4. Environment Configuration

1. Copy the template configuration file:
   ```bash
   cp .env.example .env
   ```
2. Generate a secure secret key for cryptographic token signing and HMAC webhook verification:
   ```bash
   openssl rand -hex 32
   ```
3. Set essential configuration values in `.env`:
   ```dotenv
   ENVIRONMENT=production
   SECRET_KEY=94f1c...68d1 # Paste 64-char random hex
   POSTGRES_USER=postgres
   POSTGRES_PASSWORD=UltraSecurePostgresPassword!2026
   POSTGRES_DB=document_intelligence
   DATABASE_URL=postgresql://postgres:UltraSecurePostgresPassword!2026@postgres:5432/document_intelligence
   DEPLOYMENT_MODE=saas # or 'private'
   ```

---

## 5. Launching the Multi-Container Stack

Execute the unified Docker Compose configuration:

```bash
# Pull dependencies and build images
docker compose build

# Start services in detached mode
docker compose up -d
```

### Container Status Verification
Verify that all 6 core services are running and report healthy status:

```bash
docker compose ps
```

| Service Container | Port Mapping | Healthcheck Protocol | Purpose |
| :--- | :--- | :--- | :--- |
| `doc_intelligence_backend` | `8000:8000` | HTTP `GET /api/v1/health` | FastAPI REST & Agent Engine |
| `doc_intelligence_postgres` | `5432:5432` | `pg_isready -U postgres` | Relational Storage & RLS |
| `doc_intelligence_frontend` | `3000:80` | HTTP `GET /` | React + TypeScript SPA |
| `doc_intelligence_mlflow` | `5000:5000` | TCP Socket `5000` | Experiment & Model Tracking |
| `doc_intelligence_prometheus` | `9090:9090` | HTTP `GET /-/healthy` | Metrics Scraper & Telemetry |
| `doc_intelligence_grafana` | `3001:3000` | HTTP `GET /api/health` | Operations & SLA Dashboards |

---

## 6. Database Initialization & Migrations

The backend container automatically verifies table schema existence on startup. To explicitly apply Alembic database migrations:

```bash
docker exec -it doc_intelligence_backend alembic upgrade head
```

To seed initial administration accounts and base AP matching rules:
```bash
docker exec -it doc_intelligence_backend python -m app.initial_data
```

Default administrator credentials (override immediately in production):
- **Email:** `admin@example.com`
- **Password:** `admin123`

---

## 7. Frontend Access & Verification

Open your browser and navigate to:
- **Application Portal:** `http://localhost:3000`
- **Interactive OpenAPI Documentation:** `http://localhost:8000/docs`
- **Prometheus Metrics:** `http://localhost:9090`
- **Grafana Dashboards:** `http://localhost:3001` (Default: `admin` / `admin`)
- **MLflow Tracking Server:** `http://localhost:5000`

---

## 8. Service Teardown & Maintenance

To stop platform containers without removing data:
```bash
docker compose stop
```

To stop and remove containers while preserving persistent volumes (`postgres_data`, `mlflow_data`):
```bash
docker compose down
```

> [!CAUTION]
> Never run `docker compose down -v` on production environments as this permanently destroys PostgreSQL storage and ML model artifact volumes.
