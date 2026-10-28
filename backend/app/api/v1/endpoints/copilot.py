import json
import logging
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_user, get_db, require_permissions
from app.core.config import settings
from app.core.rbac import Permission
from app.core.tenant import get_tenant_context, TenantContext
from app.models.copilot import CopilotConversation, CopilotMessage
from app.models.user import User
from app.schemas.copilot import (
    CopilotConversationCreate,
    CopilotConversationDetail,
    CopilotConversationListResponse,
    CopilotConversationSummary,
    CopilotHealthResponse,
    CopilotMessageCreate,
    CopilotMessageResponse,
    CopilotTurnResponse,
    CopilotCitation,
    CopilotAgentExecution,
)
from app.services.copilot.engine import copilot_engine
from app.services.copilot.provider import LocalInferenceRequiredError, ModelUnavailableError
from app.services.copilot.rag import rag_service

logger = logging.getLogger("enterprise_document_intelligence.api.copilot")

router = APIRouter()


def _serialize_message(m: CopilotMessage) -> CopilotMessageResponse:
    citations = []
    if m.citations_json:
        try:
            raw_c = json.loads(m.citations_json)
            citations = [CopilotCitation(**c) for c in raw_c]
        except Exception:
            pass

    evidence = []
    if m.evidence_json:
        try:
            evidence = json.loads(m.evidence_json)
        except Exception:
            pass

    tool_calls = []
    if m.tool_calls_json:
        try:
            tool_calls = json.loads(m.tool_calls_json)
        except Exception:
            pass

    agent_executions = []
    if m.agent_executions_json:
        try:
            raw_ae = json.loads(m.agent_executions_json)
            agent_executions = [CopilotAgentExecution(**ae) for ae in raw_ae]
        except Exception:
            pass

    return CopilotMessageResponse(
        id=m.id,
        message_uuid=m.message_uuid,
        role=m.role.value if hasattr(m.role, "value") else str(m.role),
        content=m.content,
        thought_process=m.thought_process,
        citations=citations,
        evidence=evidence,
        tool_calls=tool_calls,
        agent_executions=agent_executions,
        tokens_used=m.tokens_used,
        latency_ms=m.latency_ms,
        created_at=m.created_at,
    )


def _serialize_conversation(c: CopilotConversation) -> CopilotConversationSummary:
    return CopilotConversationSummary(
        id=c.id,
        conversation_uuid=c.conversation_uuid,
        tenant_id=c.tenant_id,
        title=c.title,
        is_archived=c.is_archived,
        message_count=len(c.messages) if c.messages else 0,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


# ============================================================
# Health & Status
# ============================================================

@router.get(
    "/health",
    response_model=CopilotHealthResponse,
    summary="Get Copilot Health & Inference Provider Status",
    description="Returns availability of the local LLM and RAG indexing tier without exposing secrets.",
)
async def get_copilot_health(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> CopilotHealthResponse:
    health = await copilot_engine.provider.check_health()
    return CopilotHealthResponse(
        status="healthy" if health.is_available else "limited_mode",
        provider=health.provider,
        is_available=health.is_available,
        status_message=health.status_message,
        chat_model=health.chat_model,
        embedding_model=health.embedding_model,
        is_local_inference=health.is_local_inference,
        latency_ms=health.latency_ms,
    )


# ============================================================
# Conversation Management
# ============================================================

@router.post(
    "/conversations",
    response_model=CopilotConversationSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Create Copilot Conversation",
)
def create_conversation(
    payload: CopilotConversationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    tenant_ctx: Optional[TenantContext] = Depends(get_tenant_context),
) -> CopilotConversationSummary:
    tenant_id = tenant_ctx.tenant_id if tenant_ctx else "default_tenant"
    conv = copilot_engine.create_conversation(
        db=db,
        user=current_user,
        tenant_id=tenant_id,
        title=payload.title,
        system_prompt=payload.system_prompt_override,
    )
    return _serialize_conversation(conv)


@router.get(
    "/conversations",
    response_model=CopilotConversationListResponse,
    summary="List Authorized Copilot Conversations",
)
def list_conversations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    include_archived: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    tenant_ctx: Optional[TenantContext] = Depends(get_tenant_context),
) -> CopilotConversationListResponse:
    tenant_id = tenant_ctx.tenant_id if tenant_ctx else "default_tenant"
    items, total = copilot_engine.list_conversations(
        db=db,
        user=current_user,
        tenant_id=tenant_id,
        page=page,
        page_size=page_size,
        include_archived=include_archived,
    )
    return CopilotConversationListResponse(
        total=total,
        page=page,
        page_size=page_size,
        conversations=[_serialize_conversation(c) for c in items],
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=CopilotConversationDetail,
    summary="Get Conversation Detail and Chronological Messages",
)
def get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    tenant_ctx: Optional[TenantContext] = Depends(get_tenant_context),
) -> CopilotConversationDetail:
    tenant_id = tenant_ctx.tenant_id if tenant_ctx else "default_tenant"
    try:
        conv = copilot_engine.get_conversation(
            db=db, user=current_user, conversation_uuid=conversation_id, tenant_id=tenant_id
        )
    except PermissionError as pe:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))

    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation '{conversation_id}' not found in authorized tenant.",
        )

    base = _serialize_conversation(conv)
    msgs = [_serialize_message(m) for m in conv.messages]
    return CopilotConversationDetail(**base.model_dump(), messages=msgs)


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Conversation and Associated History",
)
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    tenant_ctx: Optional[TenantContext] = Depends(get_tenant_context),
):
    tenant_id = tenant_ctx.tenant_id if tenant_ctx else "default_tenant"
    try:
        deleted = copilot_engine.delete_conversation(
            db=db, user=current_user, conversation_uuid=conversation_id, tenant_id=tenant_id
        )
    except PermissionError as pe:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation '{conversation_id}' not found in authorized tenant.",
        )
    return None


# ============================================================
# Messaging & RAG Turn Execution
# ============================================================

@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=CopilotTurnResponse,
    summary="Send Prompt to Private Finance Copilot",
    description="Submits user question, executes RAG retrieval, invokes specialist tools, and returns evidence-grounded response.",
)
async def post_copilot_message(
    conversation_id: str,
    payload: CopilotMessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    tenant_ctx: Optional[TenantContext] = Depends(get_tenant_context),
) -> CopilotTurnResponse:
    tenant_id = tenant_ctx.tenant_id if tenant_ctx else "default_tenant"
    try:
        turn_result = await copilot_engine.execute_turn(
            db=db,
            user=current_user,
            conversation_uuid=conversation_id,
            user_prompt=payload.content,
            tenant_id=tenant_id,
        )
        return CopilotTurnResponse(**turn_result)
    except PermissionError as pe:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(ve))
    except LocalInferenceRequiredError as lire:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Local Private Inference Error: {str(lire)}. Please start your local Ollama daemon or enable fallback mode.",
        )
    except Exception as exc:
        logger.error(f"Copilot turn execution failed: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Copilot turn encountered an error: {str(exc)}",
        )


# ============================================================
# RAG Document Indexing
# ============================================================

@router.post(
    "/index/{document_id}",
    summary="Index Document into RAG Knowledge Store",
    description="Parses, chunks, and indexes an authorized document for Copilot semantic retrieval.",
)
def index_document_for_rag(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
    tenant_ctx: Optional[TenantContext] = Depends(get_tenant_context),
) -> Dict[str, Any]:
    tenant_id = tenant_ctx.tenant_id if tenant_ctx else "default_tenant"
    count = rag_service.index_document(db=db, document_id=document_id, tenant_id=tenant_id)
    if count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} could not be indexed in tenant '{tenant_id}'.",
        )
    return {
        "document_id": document_id,
        "tenant_id": tenant_id,
        "chunks_indexed": count,
        "status": "INDEXED",
    }
