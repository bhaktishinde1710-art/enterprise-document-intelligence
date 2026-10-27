import logging
from typing import List, Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_user, get_db, require_permissions
from app.core.rbac import Permission
from app.models.user import User
from app.schemas.investigations import AgentStatusResponse
from app.services.multi_agent.investigation_orchestrator import InvestigationOrchestrator

logger = logging.getLogger("enterprise_document_intelligence.api.agents")

router = APIRouter()
orchestrator = InvestigationOrchestrator()


@router.get(
    "/status",
    response_model=List[AgentStatusResponse],
    summary="Get Specialist Agents Status",
    description="Returns catalog and health status of all specialist agents in the multi-agent system.",
)
def get_agents_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_REVIEW)),
) -> List[AgentStatusResponse]:
    statuses = orchestrator.get_agents_status(db)
    return [AgentStatusResponse(**s) for s in statuses]
