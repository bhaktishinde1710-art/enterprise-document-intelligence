import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from app.core.config import settings
from app.core.exceptions import AppException
from app.api.v1.api import api_router
from app.api.v1.endpoints.health import get_health, get_ready
from app.core.metrics import metrics_endpoint, PrometheusMiddleware, app_info
from app.core.correlation import CorrelationIdMiddleware
from app.core.logging import setup_security_logging

# Configure root logger with security redacting filter
logging.basicConfig(
    level=settings.LOG_LEVEL,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
setup_security_logging(log_level=settings.LOG_LEVEL)
logger = logging.getLogger("enterprise_document_intelligence")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager for startup and shutdown routines."""
    logger.info(f"Starting {settings.PROJECT_NAME} in '{settings.ENVIRONMENT}' mode...")
    from app.services.deadline.scheduler import deadline_scheduler
    deadline_scheduler.start()
    app_info.labels(version="1.0.0", environment=settings.ENVIRONMENT).set(1.0)
    yield
    logger.info(f"Shutting down {settings.PROJECT_NAME}...")
    deadline_scheduler.stop()


def create_application() -> FastAPI:
    """FastAPI Application Factory."""
    app = FastAPI(
        title=settings.PROJECT_NAME,
        version="1.0.0",
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        docs_url=f"{settings.API_V1_PREFIX}/docs",
        redoc_url=f"{settings.API_V1_PREFIX}/redoc",
        lifespan=lifespan,
    )

    # Distributed Correlation ID Tracing Middleware
    app.add_middleware(CorrelationIdMiddleware)

    # Prometheus HTTP Request & Latency Metrics Middleware
    app.add_middleware(PrometheusMiddleware)

    # Cross-Origin Resource Sharing (CORS)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.BACKEND_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Top-level Health check endpoint: GET /health
    app.add_api_route(
        "/health",
        get_health,
        methods=["GET"],
        tags=["Health"],
        summary="Top-level Health Check",
    )

    # Top-level Readiness probe endpoint: GET /ready
    app.add_api_route(
        "/ready",
        get_ready,
        methods=["GET"],
        tags=["Health"],
        summary="Top-level Readiness Probe",
    )

    # Top-level Prometheus Scrape Endpoint: GET /metrics
    app.add_api_route(
        "/metrics",
        metrics_endpoint,
        methods=["GET"],
        tags=["Observability & Metrics"],
        summary="Prometheus Metrics Scrape Endpoint",
        include_in_schema=False,
    )

    # Versioned API routes: /api/v1
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)

    # API alias for versioned metrics endpoint
    app.add_api_route(
        f"{settings.API_V1_PREFIX}/metrics",
        metrics_endpoint,
        methods=["GET"],
        tags=["Observability & Metrics"],
        summary="Versioned Prometheus Metrics Scrape Endpoint",
        include_in_schema=False,
    )

    # API Alias: /api/auth/*, /api/documents/*, /api/reviews/*, /api/documents/*/pii/*, /api/search/*, /api/notifications/*, /api/deadlines/*, /api/models/*, /api/monitoring/*, /api/drift/*
    from app.api.v1.endpoints import auth, documents, reviews, pii, search, notifications, deadlines, audit, models, monitoring, retraining, ap, agent, workflow, integrations, tenants, sso
    app.include_router(auth.router, prefix="/api/auth", tags=["Authentication & RBAC"])
    app.include_router(sso.router, prefix="/api/auth/sso", tags=["Enterprise SSO & Identity Federation"])
    app.include_router(documents.router, prefix="/api/documents", tags=["Documents"])
    app.include_router(reviews.router, prefix="/api/reviews", tags=["Human-in-the-Loop Review Queue"])
    app.include_router(pii.router, prefix="/api", tags=["PII Detection & Redaction"])
    app.include_router(search.router, prefix="/api/search", tags=["Enterprise Document Search"])
    app.include_router(notifications.router, prefix="/api/notifications", tags=["Notifications & Alerts"])
    app.include_router(deadlines.router, prefix="/api/deadlines", tags=["Deadline Tracking"])
    app.include_router(audit.router, prefix="/api/audit-logs", tags=["Audit Logging & Compliance"])
    app.include_router(models.router, prefix="/api/models", tags=["Model Registry & MLOps Governance"])
    app.include_router(monitoring.router, prefix="/api/monitoring", tags=["Data Drift & Model Monitoring"])
    app.include_router(monitoring.router, prefix="/api/drift", tags=["Data Drift & Model Monitoring"])
    app.include_router(retraining.router, prefix="/api/retraining", tags=["Automated Model Retraining"])
    app.include_router(ap.router, prefix="/api/ap", tags=["Accounts Payable & Three-Way Matching"])
    app.include_router(agent.router, prefix="/api/agent", tags=["Operational Agent & Tool Registry"])
    app.include_router(workflow.router, prefix="/api/workflow", tags=["AP Approval Workflows & State Machine"])
    app.include_router(integrations.router, prefix="/api/integrations", tags=["Integrations, Public API & Webhooks"])
    app.include_router(tenants.router, prefix="/api/tenants", tags=["SaaS Tenancy & Organizations"])

    # Exception Handlers
    @app.exception_handler(AppException)
    async def app_exception_handler(request: Request, exc: AppException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.error_code,
                    "message": exc.detail,
                    "extra": exc.extra,
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        from fastapi.encoders import jsonable_encoder
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Invalid request parameters or payload.",
                    "details": jsonable_encoder(exc.errors()),
                }
            },
        )

    @app.exception_handler(Exception)
    async def general_exception_handler(request: Request, exc: Exception):
        logger.error(f"Unhandled exception during {request.method} {request.url}: {exc}", exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": "An internal server error occurred. Please contact the administrator.",
                }
            },
        )

    return app


app = create_application()
