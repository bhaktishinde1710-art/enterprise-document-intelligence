import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import PROJECT_ROOT
from app.database.session import get_db
from app.models.user import User, UserRole
from app.schemas.models import (
    ModelListResponse,
    ModelVersionListResponse,
    ModelVersionResponse,
    ModelValidationResult,
    ModelPromotionRequest,
    ModelRollbackRequest,
    ModelTrainRequest,
    ModelLifecycleState,
)
from app.services.models.registry import model_registry_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "",
    response_model=ModelListResponse,
    summary="List all registered models in the registry",
)
def list_models(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Returns the catalog of registered ML models, active production versions,
    latest candidate versions, and evaluation metadata.
    """
    try:
        models = model_registry_service.list_models(db)
        return ModelListResponse(total=len(models), models=models)
    except Exception as exc:
        logger.error(f"Error listing models: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve model registry: {str(exc)}",
        )


@router.get(
    "/{model_name}/versions",
    response_model=ModelVersionListResponse,
    summary="List all versions for a given model",
)
def list_model_versions(
    model_name: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Returns all registered versions, lifecycle stages (ACTIVE, APPROVED, CANDIDATE, ARCHIVED),
    evaluation metrics, hyperparameters, and dataset lineage for a specific model.
    """
    try:
        versions = model_registry_service.list_model_versions(db, model_name)
        active_ver = next((v.version for v in versions if v.is_active), None)
        return ModelVersionListResponse(
            model_name=model_name,
            total_versions=len(versions),
            active_version=active_ver,
            versions=versions,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except Exception as exc:
        logger.error(f"Error listing versions for model '{model_name}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve model versions: {str(exc)}",
        )


@router.get(
    "/{model_name}/versions/{version_tag}",
    response_model=ModelVersionResponse,
    summary="Get detailed metadata for a specific model version",
)
def get_model_version(
    model_name: str,
    version_tag: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Returns full metadata, evaluation metrics, artifact locations, and parameters for a specific version.
    If no evaluation metrics exist, returns metrics as null rather than fabricated numbers.
    """
    try:
        return model_registry_service.get_model_version(db, model_name, version_tag)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except Exception as exc:
        logger.error(f"Error retrieving model '{model_name}' version '{version_tag}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve model version: {str(exc)}",
        )


@router.post(
    "/{model_name}/versions/{version_tag}/validate",
    response_model=ModelValidationResult,
    summary="Run validation checks on a model version's artifacts",
)
def validate_model_version(
    model_name: str,
    version_tag: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Performs on-demand artifact validation:
    1. Checks required files exist (model.joblib, vectorizer.joblib, metadata.json).
    2. Tests deserialization via joblib.
    3. Verifies prediction interface compatibility (.predict, .predict_proba).
    4. Validates output classes match platform expectations.
    5. Runs an inference smoke test.
    """
    try:
        ver = model_registry_service.get_model_version(db, model_name, version_tag)
        art_dir = PROJECT_ROOT / ver.artifact_uri
        return model_registry_service.validate_model_artifacts(art_dir)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except Exception as exc:
        logger.error(f"Error validating model '{model_name}' version '{version_tag}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Validation execution failed: {str(exc)}",
        )


@router.post(
    "/{model_name}/versions/{version_tag}/promote",
    response_model=ModelVersionResponse,
    summary="Promote a model version to APPROVED or ACTIVE (Admin only)",
)
def promote_model_version(
    model_name: str,
    version_tag: str,
    payload: ModelPromotionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    """
    Requires ADMIN approval.
    Executes mandatory pre-flight artifact validation. If validation fails, promotion is blocked.
    When promoted to ACTIVE:
    - Currently active model is demoted.
    - Model artifacts are synchronized to active serving directory.
    - Runtime inference engine is dynamically reloaded without downtime.
    - Emits an immutable audit log entry.
    """
    try:
        return model_registry_service.promote_version(
            db=db,
            model_name=model_name,
            version_tag=version_tag,
            target_state=payload.target_state,
            user_id=current_user.id,
            username=current_user.username,
            reason=payload.reason,
        )
    except ValueError as exc:
        logger.warning(f"Promotion rejected for '{model_name}' version '{version_tag}': {exc}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        logger.error(f"Error promoting model '{model_name}' version '{version_tag}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Promotion failed: {str(exc)}",
        )


@router.post(
    "/{model_name}/versions/{version_tag}/rollback",
    response_model=ModelVersionResponse,
    summary="Rollback production deployment to a specified previous version (Admin only)",
)
def rollback_model_version(
    model_name: str,
    version_tag: str,
    payload: ModelRollbackRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    """
    Requires ADMIN role.
    Reverts active serving to target version and logs rollback audit trail.
    """
    target_ver = payload.target_version or version_tag
    try:
        return model_registry_service.rollback_version(
            db=db,
            model_name=model_name,
            target_version_tag=target_ver,
            user_id=current_user.id,
            username=current_user.username,
            reason=payload.reason,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        logger.error(f"Rollback error for '{model_name}' to '{target_ver}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Rollback failed: {str(exc)}",
        )


@router.post(
    "/{model_name}/versions/{version_tag}/archive",
    response_model=ModelVersionResponse,
    summary="Archive a model version (Admin only)",
)
def archive_model_version(
    model_name: str,
    version_tag: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    """
    Requires ADMIN role.
    Marks a non-active version as ARCHIVED. Cannot archive the active production version.
    """
    try:
        return model_registry_service.archive_version(
            db=db,
            model_name=model_name,
            version_tag=version_tag,
            user_id=current_user.id,
            username=current_user.username,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        logger.error(f"Error archiving model version: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Archive operation failed: {str(exc)}",
        )


@router.post(
    "/train",
    response_model=ModelVersionResponse,
    summary="Train and register a new CANDIDATE model version (Admin only)",
)
def train_candidate_model(
    payload: ModelTrainRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    """
    Requires ADMIN role.
    Executes model training, logs experiment run in MLflow, and registers the output
    strictly as a CANDIDATE version. Does NOT automatically deploy to active production.
    """
    try:
        params_override = {
            "c_parameter": payload.c_parameter,
            "max_features": payload.max_features,
            "dataset_version": payload.dataset_version,
        }
        return model_registry_service.train_and_register_candidate(
            db=db,
            user_id=current_user.id,
            username=current_user.username,
            params_override={k: v for k, v in params_override.items() if v is not None},
        )
    except Exception as exc:
        logger.error(f"Candidate model training failed: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Model training failed: {str(exc)}",
        )
