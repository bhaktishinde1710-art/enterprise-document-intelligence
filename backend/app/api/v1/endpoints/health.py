import os
from pathlib import Path
from fastapi import APIRouter, Response, status
from app.core.config import settings
from app.core.metrics import set_db_health
from app.database.session import check_database_connection
from app.schemas.common import HealthResponse, ReadinessResponse

router = APIRouter()


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="System and Database Liveness Check",
    description="Probes the backend service and executes a real connectivity query against PostgreSQL.",
)
def get_health() -> HealthResponse:
    db_check = check_database_connection()
    is_connected = db_check["status"] == "connected"
    overall_status = "healthy" if is_connected else "degraded"
    
    # Update Prometheus DB health gauge
    set_db_health(db_check.get("engine", "postgresql"), is_connected)

    return HealthResponse(
        status=overall_status,
        database=db_check["status"],
        engine=db_check["engine"],
        latency_ms=db_check["latency_ms"],
        environment=settings.ENVIRONMENT,
        version="1.0.0",
        error=db_check["error"],
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Readiness Probe",
    description="Validates that database connectivity, storage volumes, and ML runtime are ready to serve requests.",
)
def get_ready(response: Response) -> ReadinessResponse:
    # 1. Database Connectivity Check
    db_check = check_database_connection()
    db_ok = db_check["status"] == "connected"
    set_db_health(db_check.get("engine", "postgresql"), db_ok)

    # 2. Storage Subsystem Check
    storage_ok = True
    try:
        upload_path = Path(settings.UPLOAD_DIR)
        upload_path.mkdir(parents=True, exist_ok=True)
        # Test write capability
        test_file = upload_path / ".health_check.tmp"
        test_file.write_text("probe", encoding="utf-8")
        test_file.unlink(missing_ok=True)
    except Exception:
        storage_ok = False

    # 3. Model Subsystem Check
    model_ok = True
    try:
        from app.services.classification.inference import classifier_engine
        info = classifier_engine.get_model_info()
        model_ok = info.get("is_loaded", True)
    except Exception:
        model_ok = Path(settings.CLASSIFIER_MODEL_PATH).exists()

    all_ready = db_ok and storage_ok and model_ok

    if not all_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ready" if all_ready else "not_ready",
        environment=settings.ENVIRONMENT,
        version="1.0.0",
        checks={
            "database": "connected" if db_ok else "disconnected",
            "storage": "writable" if storage_ok else "unwritable",
            "models": "loaded" if model_ok else "unavailable",
        },
        details={
            "database_engine": db_check.get("engine", "postgresql"),
            "database_latency_ms": db_check.get("latency_ms"),
        },
    )
