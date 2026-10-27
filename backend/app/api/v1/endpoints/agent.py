import json
import logging
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_user, get_db
from app.core.tenant import get_tenant_context, TenantContext
from app.models.agent import (
    AgentConversation,
    AgentMessage,
    AgentTask,
    AgentTaskStatus,
)
from app.models.user import User, UserRole
from app.schemas.agent import (
    AgentConversationCreate,
    AgentConversationDetailResponse,
    AgentConversationListResponse,
    AgentConversationResponse,
    AgentConversationUpdate,
    AgentMessageCreate,
    AgentMessageResponse,
    AgentTaskResponse,
    DocumentCitation,
    ToolCallRecord,
    ToolDefinitionResponse,
    ToolResultRecord,
)
from app.services.agent.service import AgentService
from app.services.agent.tools import tool_registry

logger = logging.getLogger("enterprise_document_intelligence.api.agent")

router = APIRouter()


def _serialize_message(msg: AgentMessage) -> AgentMessageResponse:
    citations = []
    if msg.citations_json:
        try:
            raw_c = json.loads(msg.citations_json)
            citations = [DocumentCitation(**c) for c in raw_c]
        except Exception:
            pass

    tool_calls = []
    if msg.tool_calls_json:
        try:
            raw_tc = json.loads(msg.tool_calls_json)
            tool_calls = [ToolCallRecord(**tc) for tc in raw_tc]
        except Exception:
            pass

    tool_results = []
    if msg.tool_results_json:
        try:
            raw_tr = json.loads(msg.tool_results_json)
            tool_results = [ToolResultRecord(**tr) for tr in raw_tr]
        except Exception:
            pass

    return AgentMessageResponse(
        id=msg.id,
        message_uuid=msg.message_uuid,
        conversation_id=msg.conversation_id,
        role=msg.role.value,
        content=msg.content,
        thought_process=msg.thought_process,
        citations=citations,
        tool_calls=tool_calls,
        tool_results=tool_results,
        tokens_used=msg.tokens_used,
        latency_ms=msg.latency_ms,
        created_at=msg.created_at,
    )


def _serialize_conversation(conv: AgentConversation) -> AgentConversationResponse:
    meta = None
    if conv.metadata_json:
        try:
            meta = json.loads(conv.metadata_json)
        except Exception:
            pass

    return AgentConversationResponse(
        id=conv.id,
        conversation_uuid=conv.conversation_uuid,
        user_id=conv.user_id,
        tenant_id=conv.tenant_id,
        title=conv.title,
        is_archived=conv.is_archived,
        message_count=len(conv.messages) if conv.messages else 0,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        metadata=meta,
    )


def _serialize_task(task: AgentTask) -> AgentTaskResponse:
    res = None
    if task.result_json:
        try:
            res = json.loads(task.result_json)
        except Exception:
            pass

    return AgentTaskResponse(
        id=task.id,
        task_uuid=task.task_uuid,
        conversation_id=task.conversation_id,
        user_id=task.user_id,
        tenant_id=task.tenant_id,
        task_type=task.task_type,
        status=task.status.value,
        iterations_count=task.iterations_count,
        duration_ms=task.duration_ms,
        result=res,
        error_message=task.error_message,
        created_at=task.created_at,
        completed_at=task.completed_at,
    )


# ============================================================
# Conversation Endpoints
# ============================================================

@router.post("/conversations", response_model=AgentConversationResponse, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: AgentConversationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    tenant_context: TenantContext = Depends(get_tenant_context),
):
    """Initializes a new isolated operational agent investigation conversation."""
    conv = AgentService.create_conversation(
        db=db, user=current_user, payload=payload, tenant_id=tenant_context.tenant_id
    )
    return _serialize_conversation(conv)


@router.get("/conversations", response_model=AgentConversationListResponse)
def list_conversations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    include_archived: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    tenant_context: TenantContext = Depends(get_tenant_context),
):
    """Lists authorized agent conversations for the current user."""
    convs, total = AgentService.list_conversations(
        db=db,
        user=current_user,
        page=page,
        page_size=page_size,
        include_archived=include_archived,
        tenant_id=tenant_context.tenant_id,
    )
    return AgentConversationListResponse(
        total=total,
        page=page,
        page_size=page_size,
        conversations=[_serialize_conversation(c) for c in convs],
    )


@router.get("/conversations/{conversation_id}", response_model=AgentConversationDetailResponse)
def get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    tenant_context: TenantContext = Depends(get_tenant_context),
):
    """Retrieves full conversation details along with all chronological messages and tool logs."""
    try:
        conv = AgentService.get_conversation(
            db=db,
            user=current_user,
            conversation_id_or_uuid=conversation_id,
            tenant_id=tenant_context.tenant_id,
            is_support_session=tenant_context.is_support_session,
        )
    except ValueError as val_err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(val_err))
    except PermissionError as perm_err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(perm_err))

    base_resp = _serialize_conversation(conv)
    serialized_messages = [_serialize_message(m) for m in conv.messages]

    return AgentConversationDetailResponse(
        **base_resp.model_dump(),
        messages=serialized_messages,
    )


@router.patch("/conversations/{conversation_id}", response_model=AgentConversationResponse)
def update_conversation(
    conversation_id: str,
    payload: AgentConversationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Updates title, archive state, or metadata of an existing conversation."""
    try:
        conv = AgentService.update_conversation(
            db=db, user=current_user, conversation_id_or_uuid=conversation_id, payload=payload
        )
        return _serialize_conversation(conv)
    except ValueError as val_err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(val_err))
    except PermissionError as perm_err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(perm_err))


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Permanently deletes an agent conversation and all associated message history."""
    try:
        AgentService.delete_conversation(db=db, user=current_user, conversation_id_or_uuid=conversation_id)
        return None
    except ValueError as val_err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(val_err))
    except PermissionError as perm_err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(perm_err))


# ============================================================
# Messaging & Turn Execution
# ============================================================

async def _run_async_agent_task(
    task_id: int,
    user_id: int,
    conversation_id_or_uuid: str,
    payload: AgentMessageCreate,
):
    """Background worker for asynchronous operational turns."""
    from app.database.session import SessionLocal
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        task = db.query(AgentTask).filter(AgentTask.id == task_id).first()
        if not user or not task:
            return

        task.status = AgentTaskStatus.RUNNING
        db.commit()

        start_time = time.time()
        msg = await AgentService.process_user_turn(
            db=db,
            user=user,
            conversation_id_or_uuid=conversation_id_or_uuid,
            payload=payload,
        )

        task.status = AgentTaskStatus.COMPLETED
        task.duration_ms = (time.time() - start_time) * 1000.0
        task.result_json = json.dumps({"message_id": msg.id, "message_uuid": msg.message_uuid})
        task.completed_at = msg.created_at
        db.commit()
    except Exception as exc:
        logger.error(f"Async agent task #{task_id} failed: {exc}", exc_info=True)
        task = db.query(AgentTask).filter(AgentTask.id == task_id).first()
        if task:
            task.status = AgentTaskStatus.FAILED
            task.error_message = str(exc)
            db.commit()
    finally:
        db.close()


@router.post("/conversations/{conversation_id}/messages", response_model=AgentMessageResponse)
async def send_message(
    conversation_id: str,
    payload: AgentMessageCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """
    Submits a user inquiry or operational instruction to the agent.
    Executes a bounded multi-step tool cycle, gathers evidence citations, and returns the grounded answer.
    """
    try:
        if payload.async_mode:
            # Create async task and queue background processing
            task = AgentService.create_task(
                db=db,
                user=current_user,
                conversation_id=None,
                task_type="ASYNC_OPERATIONAL_INVESTIGATION",
                payload=payload.model_dump(),
            )
            background_tasks.add_task(
                _run_async_agent_task,
                task_id=task.id,
                user_id=current_user.id,
                conversation_id_or_uuid=conversation_id,
                payload=payload,
            )
            # Return an acknowledgement assistant message
            return AgentMessageResponse(
                id=0,
                message_uuid=task.task_uuid,
                conversation_id=0,
                role="ASSISTANT",
                content=f"Task queued in background with ID `{task.task_uuid}`. You can monitor progress at `GET /api/v1/agent/tasks/{task.task_uuid}`.",
                created_at=task.created_at,
            )

        # Synchronous execution
        assistant_msg = await AgentService.process_user_turn(
            db=db,
            user=current_user,
            conversation_id_or_uuid=conversation_id,
            payload=payload,
        )
        return _serialize_message(assistant_msg)

    except ValueError as val_err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(val_err))
    except PermissionError as perm_err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(perm_err))
    except Exception as exc:
        logger.error(f"Error processing agent turn: {exc}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Turn execution failed: {str(exc)}")


# ============================================================
# Task & Tool Introspection Endpoints
# ============================================================

@router.get("/tasks/{task_id}", response_model=AgentTaskResponse)
def get_task_status(
    task_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Monitors the execution status and output of a background agent task."""
    try:
        task = AgentService.get_task(db=db, user=current_user, task_id_or_uuid=task_id)
        return _serialize_task(task)
    except ValueError as val_err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(val_err))
    except PermissionError as perm_err:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(perm_err))


@router.get("/tools", response_model=List[ToolDefinitionResponse])
def list_available_tools(
    current_user: User = Depends(get_current_active_user),
):
    """Lists all registered tools, typed parameter schemas, and RBAC requirements."""
    tools = tool_registry.list_tools()
    results = []
    for t in tools:
        results.append(ToolDefinitionResponse(
            name=t.name,
            description=t.description,
            parameters_schema=t.args_schema.model_json_schema(),
            requires_permission=t.requires_permission,
            is_sensitive=t.is_sensitive,
        ))
    return results
