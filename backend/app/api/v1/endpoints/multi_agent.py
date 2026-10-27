import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_user, get_db
from app.core.tenant import get_tenant_context, TenantContext
from app.models.user import User
from app.schemas.multi_agent import (
    MultiAgentChatRequest,
    MultiAgentChatResponse,
    MultiAgentExecutiveDossier,
    MultiAgentInvestigationRequest,
    MultiAgentSessionResponse,
    SpecialistCatalogItem,
)
from app.services.multi_agent.orchestrator import MultiAgentOrchestrator

logger = logging.getLogger("enterprise_document_intelligence.api.multi_agent")

router = APIRouter()
orchestrator = MultiAgentOrchestrator()


@router.post(
    "/investigate",
    response_model=MultiAgentSessionResponse,
    summary="Launch Multi-Agent Investigation",
    description="Dispatches synchronized task delegations to Reconciliation, Procurement, and Fraud Specialist agents, synthesizing findings into a unified executive dossier.",
)
def launch_investigation(
    req: MultiAgentInvestigationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    tenant_ctx: Optional[TenantContext] = Depends(get_tenant_context),
) -> MultiAgentSessionResponse:
    tenant_id = tenant_ctx.tenant_id if tenant_ctx else "default_tenant"
    try:
        return orchestrator.investigate(
            db=db,
            req=req,
            tenant_id=tenant_id,
            user_id=current_user.id,
        )
    except Exception as exc:
        logger.error(f"Multi-agent investigation failed: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Investigation failed: {str(exc)}",
        )


@router.get(
    "/sessions/{session_uuid}",
    response_model=MultiAgentSessionResponse,
    summary="Get Multi-Agent Session Details",
    description="Retrieves a complete investigation session including 4-axis risk breakdown, specialist findings, and inter-agent debate transcripts.",
)
def get_session(
    session_uuid: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> MultiAgentSessionResponse:
    try:
        return orchestrator.get_session(db=db, session_uuid=session_uuid)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(ve))
    except Exception as exc:
        logger.error(f"Failed to fetch session {session_uuid}: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving session: {str(exc)}",
        )


@router.get(
    "/cases/{case_id}/dossier",
    response_model=MultiAgentExecutiveDossier,
    summary="Get Executive Investigation Dossier for Case",
    description="Retrieves or automatically generates an executive investigation dossier for an AP workflow case.",
)
def get_case_dossier(
    case_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> MultiAgentExecutiveDossier:
    try:
        return orchestrator.get_case_dossier(db=db, case_id=case_id)
    except Exception as exc:
        logger.error(f"Failed to fetch dossier for case {case_id}: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving dossier: {str(exc)}",
        )


@router.post(
    "/chat",
    response_model=MultiAgentChatResponse,
    summary="Collaborative Multi-Agent Discussion",
    description="Enables interactive conversation with the multi-agent ensemble or specific specialists (Chief Controller, Reconciliation, Procurement, Fraud Risk).",
)
def collaborative_chat(
    req: MultiAgentChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    tenant_ctx: Optional[TenantContext] = Depends(get_tenant_context),
) -> MultiAgentChatResponse:
    tenant_id = tenant_ctx.tenant_id if tenant_ctx else "default_tenant"
    try:
        return orchestrator.collaborative_chat(
            db=db,
            message=req.message,
            session_uuid=req.session_uuid,
            case_id=req.case_id,
            target_persona=req.target_persona or "CHIEF_CONTROLLER",
            tenant_id=tenant_id,
        )
    except Exception as exc:
        logger.error(f"Collaborative chat error: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Chat error: {str(exc)}",
        )


@router.get(
    "/specialists",
    response_model=List[SpecialistCatalogItem],
    summary="List Specialist Agents Catalog",
    description="Returns metadata, domains, and capabilities for all specialist personas active in the platform.",
)
def list_specialists() -> List[SpecialistCatalogItem]:
    return orchestrator.get_specialists_catalog()
