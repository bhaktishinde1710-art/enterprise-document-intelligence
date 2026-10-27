# Production Containerization & Deployment Guide

## Overview

The **Enterprise Document Intelligence Platform** is fully containerized using multi-container Docker Compose. The architecture isolates compute, storage, model registry, monitoring, and database layers across dedicated containers connected via an internal bridge network (`enterprise-document-intelligence_doc_intelligence_net`).

---

## 1. Architecture & Services

The platform comprises 6 orchestrated services:

```mermaid
graph TD
    User([Client / Browser]) -->|HTTP :3000| Frontend[Frontend Nginx Proxy]
    Frontend -->|Static Assets| SPA[Vite React Dist]
    Frontend -->|Reverse Proxy /api/, /health| Backend[FastAPI Backend :8000]
    
    Backend -->|PostgreSQL Protocol :5432| Postgres[(PostgreSQL 15)]
    Backend -->|HTTP :5000| MLflow[MLflow Model Registry]
    Backend -->|Metrics Scrape :8000/metrics| Prometheus[Prometheus :9090]
    Prometheus -->|Datasource HTTP :9090| Grafana[Grafana Dashboards :3001]

    subgraph Persistent Storage Volumes
        Postgres --- Vol1[(postgres_data)]
        Backend --- Vol2[(doc_storage)]
        Backend --- Vol3[(model_artifacts)]
        MLflow --- Vol4[(mlflow_data)]
        Prometheus --- Vol5[(prometheus_data)]
        Grafana --- Vol6[(grafana_data)]
    end
```

### Service Directory

| Service | Container Name | Base Image | Internal DNS / Port | Host Ingress Port | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`postgres`** | `doc_intelligence_postgres` | `postgres:15-alpine` | `postgres:5432` | `5432` | Relational storage for users, metadata, audit logs, models, and deadlines |
| **`backend`** | `doc_intelligence_backend` | Custom (`backend/Dockerfile`) | `backend:8000` | `8000` | FastAPI application, OCR processing, ML inference, API endpoints |
| **`frontend`** | `doc_intelligence_frontend` | Custom (`frontend/Dockerfile`) | `frontend:80` | `3000` | Nginx web server hosting React SPA and reverse proxying `/api/` |
| **`mlflow`** | `doc_intelligence_mlflow` | `ghcr.io/mlflow/mlflow:v2.14.1` | `mlflow:5000` | `5000` | Experiment tracking, model versioning, and artifact repository |
| **`prometheus`** | `doc_intelligence_prometheus` | `prom/prometheus:v2.52.0` | `prometheus:9090` | `9090` | Time-series metrics collection and alert evaluation |
| **`grafana`** | `doc_intelligence_grafana` | `grafana/grafana:11.0.0` | `grafana:3000` | `3001` | Observability dashboards for system health, latency, drift, and throughput |

---

## 2. Persistent Storage & Volumes

All mutable data is decoupled from container lifecycles using named Docker volumes:

| Volume Name | Container Target Path | Content Description |
| :--- | :--- | :--- |
| `postgres_data` | `/var/lib/postgresql/data` | PostgreSQL cluster database files, tables, indexes |
| `doc_storage` | `/app/storage` | Uploaded raw documents (`/uploads`) and extracted outputs (`/processed`) |
| `model_artifacts` | `/app/models` | Local serialized model weights, vectorizers, and label encoders |
| `mlflow_data` | `/mlflow` | SQLite tracking database (`mlflow.db`) and artifact storage |
| `prometheus_data` | `/prometheus` | Time-series TSDB blocks for scraped metrics |
| `grafana_data` | `/var/lib/grafana` | User accounts, dashboard configurations, and UI states |

---

## 3. Network & Security Architecture

1. **DNS Resolution**: Containers communicate exclusively over the internal bridge network `doc_intelligence_net` using service names (`postgres:5432`, `backend:8000`, `mlflow:5000`, `prometheus:9090`). `localhost` is never used for inter-service calls.
2. **Non-Root Execution**:
   - The FastAPI backend runs under a dedicated unprivileged user (`appuser:appgroup`, UID 1001).
   - Nginx runs with minimal system capabilities.
3. **Upload Size Limits**:
   - `frontend/nginx.conf` enforces `client_max_body_size 50M;` to prevent HTTP 413 payload truncation on large scans or multipage contracts.
   - `backend` enforces `MAX_UPLOAD_SIZE_MB=25` (configurable).
4. **Security Headers**:
   - Strict Content-Type Options (`nosniff`)
   - Anti-clickjacking (`X-Frame-Options: SAMEORIGIN`)
   - Cross-Site Scripting filtering (`X-XSS-Protection: 1; mode=block`)

---

## 4. Startup & Idempotent Database Initialization

When the backend container launches:

1. **Entrypoint Script (`backend/entrypoint.sh`)**:
   - Executes before Uvicorn starts.
   - Invokes `python -m app.database.init_db`.
2. **Connection Retry Loop (`wait_for_db()`)**:
   - Attempts connection to PostgreSQL with up to 30 retries (1-second intervals).
   - Resilient against slow database initialization.
3. **Automatic Schema Migration**:
   - Runs `Base.metadata.create_all(bind=engine)`.
4. **Idempotent Data Seeding (`seed_initial_data()`)**:
   - Checks if the administrator account exists (`select(User).where(User.email == admin_email)`).
   - If missing, creates the account using environment variables `ADMIN_EMAIL` and `ADMIN_PASSWORD`.
   - Idempotently registers baseline classifier models with `ModelRegistryService`.
   - Repeated container restarts never create duplicate records or cause unique constraint violations.
5. **Lifespan Startup**:
   - Uvicorn launches `app.main:app`.
   - The deadline monitoring scheduler starts in the background.

---

## 5. Configuration & Environment Variables

Copy `.env.example` to `.env` before starting containers:

```bash
cp .env.example .env
```

Key environment settings:

```dotenv
# Environment Mode
ENVIRONMENT=production
DEBUG=False
LOG_LEVEL=INFO

# Application Core & JWT
SECRET_KEY=generate-a-strong-32-byte-hex-secret-in-production
ACCESS_TOKEN_EXPIRE_MINUTES=480

# Database
POSTGRES_SERVER=postgres
POSTGRES_PORT=5432
POSTGRES_USER=postgres
POSTGRES_PASSWORD=your_secure_password
POSTGRES_DB=document_intelligence
DATABASE_URL=postgresql://postgres:your_secure_password@postgres:5432/document_intelligence

# Storage & ML Models
UPLOAD_DIR=/app/storage/uploads
PROCESSED_DIR=/app/storage/processed
CLASSIFIER_MODEL_PATH=/app/models/registry/classifier
MLFLOW_TRACKING_URI=http://mlflow:5000

# Grafana Credentials
GRAFANA_ADMIN_USER=admin
GRAFANA_ADMIN_PASSWORD=your_secure_grafana_password
```

---

## 6. Deployment Instructions

### Prerequisites
- Docker Engine 20.10+ (or Docker Desktop on Windows/macOS)
- Docker Compose v2.20+ (included in modern Docker CLI)

### Step 1: Validate Configuration
```bash
docker compose config
```
This validates YAML syntax, volume definitions, environment substitution, and dependencies without starting containers.

### Step 2: Build and Launch Services
```bash
# Build images and start all 6 containers in detached mode
docker compose up -d --build
```

### Step 3: Verify Container Health
```bash
docker compose ps
```
All services should report `Up (healthy)`.

### Step 4: Inspect Startup Logs
```bash
docker compose logs -f backend
```
Look for:
```
[Entrypoint] Running database migrations and idempotent baseline seeds...
Database connection established successfully.
Database schema created or verified successfully.
Default administrator 'admin@enterprise.io' seeded successfully.
[Entrypoint] Database ready. Starting application server...
Application startup complete.
```

---

## 7. Verification & Health Check Endpoints

| Target | URL | Expected Response |
| :--- | :--- | :--- |
| **Frontend UI** | `http://localhost:3000/` | HTTP 200 (React Web App) |
| **Backend Health** | `http://localhost:8000/health` | `{"status": "healthy", ...}` |
| **Backend Readiness** | `http://localhost:8000/ready` | `{"ready": true, "database": "connected"}` |
| **Prometheus Metrics**| `http://localhost:8000/metrics` | Prometheus exposition text format |
| **MLflow UI** | `http://localhost:5000/` | MLflow Experiment Tracking dashboard |
| **Prometheus UI** | `http://localhost:9090/` | Prometheus status & targets |
| **Grafana UI** | `http://localhost:3001/` | Grafana dashboard login |

---

## 8. Backup & Maintenance

### Database Backup
```bash
docker compose exec postgres pg_dump -U postgres document_intelligence > backup_$(date +%Y%m%d_%H%M%S).sql
```

### Database Restore
```bash
cat backup_file.sql | docker compose exec -T postgres psql -U postgres -d document_intelligence
```

### Stopping Services
```bash
# Stop containers without losing data
docker compose stop

# Stop containers and teardown networks (volumes preserved)
docker compose down
```

---

## 9. Troubleshooting

### Port Conflicts (e.g. 5432, 8000, 3000 already in use)
Change the host published port on the left side of the port mapping in `docker-compose.yml`:
```yaml
ports:
  - "15432:5432"  # PostgreSQL host port remapped to 15432
```

### Upload Returns HTTP 413 (Payload Too Large)
Ensure both `client_max_body_size 50M;` is active in `frontend/nginx.conf` and `MAX_UPLOAD_SIZE_MB` matches in `.env`.

### Docker Daemon Not Running on Windows Host
If `docker info` fails with `failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine`:
1. Start the Docker Desktop application from the Windows Start menu.
2. Wait for the whale icon in the Windows taskbar system tray to show "Docker Desktop is running".
3. Rerun `docker info` or `docker compose up -d`.
