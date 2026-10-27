# Private & On-Premises Deployment Guide

This guide details how to deploy, configure, and maintain the **Enterprise Document Intelligence Platform** in a customer-controlled, private on-premises, or air-gapped environment using the exact same codebase that powers the SaaS multi-tenant deployment.

---

## 1. Architecture Overview: SaaS vs. Private Deployment

The platform is designed with a **configuration-driven deployment architecture**:

| Feature / Subsystem | Shared SaaS Deployment (`DEPLOYMENT_MODE=saas`) | Customer Private Deployment (`DEPLOYMENT_MODE=private`) |
| :--- | :--- | :--- |
| **Tenant Mode** | Dynamic Multi-Tenant (`tenants` catalog) | Single-Tenant Auto-Bound (`PRIVATE_TENANT_ID`) |
| **Public Registration** | Enabled or Controlled Multi-Tenant Signups | Disabled (`ALLOW_PUBLIC_REGISTRATION=false`) |
| **Support Access** | Mandatory Audited Support Access (`SupportAccessSession`) | Local Direct Admin Control (`REQUIRE_AUDITED_SUPPORT_ACCESS=false`) |
| **Network Profile** | Inbound Public / Outbound Webhooks | Air-Gapped / Isolated Intranet (No external egress required) |
| **AI / Model Provider** | Remote OpenAI-Compatible or Hybrid Endpoints | Built-in Deterministic Engine or Local Ollama/vLLM |
| **Data Boundaries** | Strict Logical Multi-Tenant Scoping & Quotas | Hardware / VM-Level Isolation |

---

## 2. Prerequisites & System Requirements

- **Operating System:** Linux (Ubuntu 22.04 LTS+, RHEL 8/9, Rocky Linux) or Windows Server with Docker Desktop / WSL2.
- **CPU:** 4+ Cores (8+ Cores recommended for high-volume OCR & Layout analysis).
- **RAM:** Minimum 16 GB (32 GB recommended if hosting local LLMs like Llama-3.2).
- **Storage:** 100 GB+ SSD for persistent document archives and ML models.
- **Container Runtime:** Docker Engine 24.0+ and Docker Compose v2.20+.

---

## 3. Environment Variables Configuration

Copy `.env.private.example` to `.env`:

```bash
cp .env.private.example .env
```

### Essential Parameters to Configure:

```dotenv
# Core Tenancy Mode
DEPLOYMENT_MODE=private
PRIVATE_TENANT_ID=default_tenant
ALLOW_PUBLIC_REGISTRATION=false
ALLOW_TENANT_CREATION=false

# Security & Secrets
SECRET_KEY=<generate-random-64-character-hex-secret>
POSTGRES_PASSWORD=<strong-database-password>

# Customer Administrator
ADMIN_EMAIL=admin@your-company.internal
ADMIN_PASSWORD=<strong-admin-password>
```

---

## 4. Secret Provisioning & Key Generation

Generate a cryptographically secure `SECRET_KEY` using OpenSSL or Python:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Store all sensitive values in enterprise secret vaults (e.g. HashiCorp Vault, AWS Secrets Manager, or Kubernetes Secrets).

---

## 5. Deployment with Docker Compose

Start the private deployment stack using `docker-compose.private.yml`:

```bash
docker compose -f docker-compose.private.yml up -d
```

### Checking Service Health:

```bash
docker compose -f docker-compose.private.yml ps
```

All services (`postgres`, `backend`, `frontend`, `prometheus`) will report `healthy`.

---

## 6. Database Migrations & Auto-Seeding

The backend container automatically verifies database connectivity, applies additive Alembic migrations, and idempotently provisions the initial organization and administrator:

```bash
# Manual migration verification if needed:
docker exec -w /app/backend doc_intelligence_backend_private alembic upgrade head
```

---

## 7. TLS Termination & SSL Certificates

For production environments, place your customer-signed TLS certificate and private key in `./nginx/ssl`:

- `./nginx/ssl/cert.pem`
- `./nginx/ssl/key.pem`

Example Nginx SSL block inside `frontend/nginx.conf`:

```nginx
server {
    listen 443 ssl http2;
    server_name doc-intelligence.internal;

    ssl_certificate /etc/nginx/ssl/cert.pem;
    ssl_certificate_key /etc/nginx/ssl/key.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;

    location / {
        root /usr/share/nginx/html;
        try_files $uri $uri/ /index.html;
    }

    location /api/ {
        proxy_pass http://backend:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-Proto https;
    }
}
```

---

## 8. Air-Gapped & Offline Model Provider Configuration

The platform functions completely without external internet connectivity.

### Option A: Deterministic Operational Engine (Zero GPU/LLM Dependency)
```dotenv
AGENT_PROVIDER=deterministic_fallback
```
- Performs complete 3-way matching, validation rules, epistemic grounding, and citation tracking deterministically.

### Option B: Local Self-Hosted LLM (Ollama or vLLM)
Deploy Ollama in your local network:
```dotenv
AGENT_PROVIDER=openai_compatible
AGENT_MODEL_ENDPOINT=http://ollama.internal:11434/v1
AGENT_MODEL_API_KEY=ollama
AGENT_MODEL_NAME=llama3.2
```

---

## 9. Backup and Disaster Recovery

### Database Backup (PostgreSQL):
```bash
docker exec -t doc_intelligence_postgres_private pg_dump -U postgres document_intelligence > backup_$(date +%Y%m%d_%H%M%S).sql
```

### Database Restore:
```bash
cat backup_20261023.sql | docker exec -i doc_intelligence_postgres_private psql -U postgres -d document_intelligence
```

### Storage Volume Backup:
```bash
tar -czvf doc_storage_backup_$(date +%Y%m%d).tar.gz /var/lib/docker/volumes/enterprise-document-intelligence_private_doc_storage/_data
```

---

## 10. Monitoring & Health Probes

- **Liveness Probe:** `GET http://localhost:8000/health` (Returns 200 OK with database connection latency).
- **Readiness Probe:** `GET http://localhost:8000/ready` (Returns 200 OK when OCR and model pipelines are primed).
- **Prometheus Scrape Endpoint:** `GET http://localhost:8000/metrics` (Exports request latencies, document processing durations, and system metrics).
