# Enterprise Deployment Guide: SaaS and Private Environments

## 1. Executive Deployment Architecture

The Enterprise Document Intelligence Platform is designed with a **unified codebase and configuration-driven deployment architecture**. The same container artifacts operate in either:
1. **Shared Multi-Tenant SaaS Mode (`DEPLOYMENT_MODE=saas`):** Elastic, cloud-hosted environment serving multiple corporate tenants with strict row-level security, tenant quotas, and centralized administration.
2. **Customer Private / Air-Gapped Mode (`DEPLOYMENT_MODE=private`):** Self-contained, single-tenant deployment residing entirely within an enterprise's VPC, on-premises virtualization infrastructure, or air-gapped facility.

```mermaid
flowchart TD
    subgraph SaaS["SaaS Multi-Tenant Architecture"]
        U1["Tenant A Users"] --> CDN["CloudFront / Route53"]
        U2["Tenant B Users"] --> CDN
        CDN --> ALB["Application Load Balancer"]
        ALB --> BackendSaaS["EDIP Backend Pool"]
        BackendSaaS --> AuroraPG[("Amazon Aurora PostgreSQL (RLS Enforced)")]
        BackendSaaS --> S3Bucket[("Amazon S3 (Encrypted at Rest)")]
    end

    subgraph Private["Customer Private / Air-Gapped Architecture"]
        CorpUsers["Enterprise Corporate LAN"] --> ReverseProxy["NGINX / F5 Ingress"]
        ReverseProxy --> BackendPriv["EDIP Backend Container"]
        BackendPriv --> LocalPG[("PostgreSQL Appliance")]
        BackendPriv --> LocalStorage[("Encrypted SAN / NAS")]
    end
```

---

## 2. Shared Multi-Tenant SaaS Deployment

### Cloud Topology & Recommendations
- **Compute:** AWS ECS Fargate or Kubernetes (EKS / GKE) with horizontal pod autoscaling based on CPU (70%) and queue depth.
- **Database:** Amazon Aurora PostgreSQL (Multi-AZ) or Google Cloud SQL with automated snapshots, Read Replicas, and IAM database authentication.
- **Storage:** Amazon S3 with SSE-KMS customer-managed keys, Object Lock, and per-tenant prefix segregation.
- **Ingress & TLS:** CloudFront or ALB with AWS Certificate Manager (ACM) enforcing TLS 1.3.

### Tenant Isolation Architecture
- Every database transaction executes:
  ```sql
  SET LOCAL app.current_tenant_id = 'tenant_xyz';
  ```
- PostgreSQL Row-Level Security (RLS) policies transparently prevent cross-tenant data leakage.
- Support engineers require explicitly granted, time-limited, and audited sessions via `SupportAccessSession` to inspect tenant data.

---

## 3. Customer Private & Air-Gapped Deployment

### Key Differences from SaaS
- **Tenancy Boundary:** Fixed to a single local tenant (`PRIVATE_TENANT_ID=default_tenant`).
- **Registration Policy:** Public signup endpoints are permanently disabled (`ALLOW_PUBLIC_REGISTRATION=false`).
- **External Dependencies:** Zero outbound egress required. Local deterministic engines perform classification and matching without external OpenAI/cloud API connectivity.
- **Model Provisioning:** Models and OCR language packs are pre-bundled within the container image or mounted via local directory volumes (`models/registry/`).

### Quick Start Deployment Script (Docker Compose)
```bash
# Set deployment environment variables
cat <<EOF > .env
ENVIRONMENT=production
DEPLOYMENT_MODE=private
PRIVATE_TENANT_ID=customer_corp
ALLOW_PUBLIC_REGISTRATION=false
SECRET_KEY=$(openssl rand -hex 32)
POSTGRES_PASSWORD=$(openssl rand -hex 24)
EOF

# Build and start services
docker compose -f docker-compose.yml up -d
```

---

## 4. Production Hardening Checklist

Before exposing the platform to end users:
- [x] Change default database password (`POSTGRES_PASSWORD`).
- [x] Rotate and safeguard `SECRET_KEY` (minimum 64 hex characters).
- [x] Disable `DEBUG` mode (`DEBUG=False`).
- [x] Configure production TLS reverse proxy (NGINX / Traefik / ALB).
- [x] Configure automated daily database backups and verify restoration drill.
- [x] Establish Prometheus alerting thresholds for error rates (`5xx > 1%`) and review queue depth (`> 50 cases`).
- [x] Register corporate webhooks with verified HMAC-SHA256 secret tokens.
