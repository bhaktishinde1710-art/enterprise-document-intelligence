from fastapi import APIRouter
from app.api.v1.endpoints import (
    health,
    auth,
    documents,
    reviews,
    pii,
    search,
    notifications,
    deadlines,
    audit,
    models,
    monitoring,
    retraining,
    ap,
    agent,
    workflow,
    integrations,
    tenants,
    sso,
    multi_agent,
    investigations,
    agents,
    copilot,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["Health"])
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication & RBAC"])
api_router.include_router(sso.router, prefix="/auth/sso", tags=["Enterprise SSO & Identity Federation"])
api_router.include_router(documents.router, prefix="/documents", tags=["Documents"])
api_router.include_router(reviews.router, prefix="/reviews", tags=["Human-in-the-Loop Review Queue"])
api_router.include_router(pii.router, tags=["PII Detection & Redaction"])
api_router.include_router(search.router, prefix="/search", tags=["Enterprise Document Search"])
api_router.include_router(notifications.router, prefix="/notifications", tags=["Notifications & Alerts"])
api_router.include_router(deadlines.router, prefix="/deadlines", tags=["Deadline Tracking"])
api_router.include_router(audit.router, prefix="/audit-logs", tags=["Audit Logging & Compliance"])
api_router.include_router(models.router, prefix="/models", tags=["Model Registry & MLOps Governance"])
api_router.include_router(monitoring.router, prefix="/monitoring", tags=["Data Drift & Model Monitoring"])
api_router.include_router(monitoring.router, prefix="/drift", tags=["Data Drift & Model Monitoring"])
api_router.include_router(retraining.router, prefix="/retraining", tags=["Automated Model Retraining"])
api_router.include_router(ap.router, prefix="/ap", tags=["Accounts Payable & Three-Way Matching"])
api_router.include_router(agent.router, prefix="/agent", tags=["Operational Agent & Tool Registry"])
api_router.include_router(workflow.router, prefix="/workflow", tags=["AP Approval Workflows & State Machine"])
api_router.include_router(integrations.router, prefix="/integrations", tags=["Integrations, Public API & Webhooks"])
api_router.include_router(tenants.router, prefix="/tenants", tags=["SaaS Tenancy & Organizations"])
api_router.include_router(multi_agent.router, prefix="/multi-agent", tags=["Multi-Agent Enterprise Intelligence"])
api_router.include_router(investigations.router, prefix="/investigations", tags=["Multi-Agent Investigations & AP Resolutions"])
api_router.include_router(agents.router, prefix="/agents", tags=["Specialist Agents"])
api_router.include_router(copilot.router, prefix="/copilot", tags=["Private Enterprise Finance Copilot"])


