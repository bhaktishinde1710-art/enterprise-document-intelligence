import json
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_user, get_db, require_permissions
from app.core.rbac import Permission
from app.core.tenant import get_tenant_context, TenantContext
from app.models.user import User
from app.schemas.investigations import (
    InvestigationAssignRequest,
    InvestigationListResponse,
    InvestigationResolveRequest,
    InvestigationReviewRequest,
    InvestigationSessionDetail,
    InvestigationSessionSummary,
    InvestigationStartRequest,
    SpecialistFindingResponse,
)
from app.services.multi_agent.investigation_orchestrator import InvestigationOrchestrator

logger = logging.getLogger("enterprise_document_intelligence.api.investigations")

router = APIRouter()
orchestrator = InvestigationOrchestrator()


def _serialize_session_summary(s) -> InvestigationSessionSummary:
    return InvestigationSessionSummary(
        id=s.id,
        session_uuid=s.session_uuid,
        tenant_id=s.tenant_id,
        status=s.status.value if hasattr(s.status, "value") else str(s.status),
        composite_risk_score=float(s.composite_risk_score),
        risk_level=s.risk_level.value if hasattr(s.risk_level, "value") else str(s.risk_level),
        recommendation=s.recommendation.value if hasattr(s.recommendation, "value") else str(s.recommendation),
        executive_summary=s.executive_summary,
        reconciliation_risk_score=float(s.reconciliation_risk_score),
        procurement_risk_score=float(s.procurement_risk_score),
        fraud_risk_score=float(s.fraud_risk_score),
        operational_risk_score=float(s.operational_risk_score),
        resolution_status=s.resolution_status or "OPEN",
        resolution_decision=s.resolution_decision,
        assigned_to_user_id=s.assigned_to_user_id,
        duration_ms=s.duration_ms,
        created_at=s.created_at,
        updated_at=s.updated_at,
    )


def _serialize_session_detail(s) -> InvestigationSessionDetail:
    findings_list = []
    for f in getattr(s, "findings", []) or []:
        citations = {}
        if f.evidence_citations_json:
            try:
                citations = json.loads(f.evidence_citations_json)
            except Exception:
                citations = {}
        findings_list.append(
            SpecialistFindingResponse(
                finding_uuid=f.finding_uuid,
                persona=f.persona.value if hasattr(f.persona, "value") else str(f.persona),
                finding_type=f.finding_type,
                severity=f.severity.value if hasattr(f.severity, "value") else str(f.severity),
                title=f.title,
                description=f.description,
                confidence=float(f.confidence),
                financial_impact=float(f.financial_impact) if f.financial_impact is not None else None,
                evidence_citations=citations,
                created_at=f.created_at,
            )
        )

    statuses = {}
    if s.agent_execution_statuses_json:
        try:
            statuses = json.loads(s.agent_execution_statuses_json)
        except Exception:
            statuses = {}

    tasks = []
    if s.tasks_json:
        try:
            tasks = json.loads(s.tasks_json)
        except Exception:
            tasks = []

    trail = []
    if s.audit_trail_json:
        try:
            trail = json.loads(s.audit_trail_json)
        except Exception:
            trail = []

    risk_breakdown = {}
    if s.risk_breakdown_json:
        try:
            risk_breakdown = json.loads(s.risk_breakdown_json)
        except Exception:
            risk_breakdown = {}

    return InvestigationSessionDetail(
        id=s.id,
        session_uuid=s.session_uuid,
        tenant_id=s.tenant_id,
        status=s.status.value if hasattr(s.status, "value") else str(s.status),
        composite_risk_score=float(s.composite_risk_score),
        risk_level=s.risk_level.value if hasattr(s.risk_level, "value") else str(s.risk_level),
        recommendation=s.recommendation.value if hasattr(s.recommendation, "value") else str(s.recommendation),
        executive_summary=s.executive_summary,
        reconciliation_risk_score=float(s.reconciliation_risk_score),
        procurement_risk_score=float(s.procurement_risk_score),
        fraud_risk_score=float(s.fraud_risk_score),
        operational_risk_score=float(s.operational_risk_score),
        resolution_status=s.resolution_status or "OPEN",
        resolution_decision=s.resolution_decision,
        assigned_to_user_id=s.assigned_to_user_id,
        duration_ms=s.duration_ms,
        created_at=s.created_at,
        updated_at=s.updated_at,
        findings=findings_list,
        agent_execution_statuses=statuses,
        tasks=tasks,
        audit_trail=trail,
        risk_breakdown=risk_breakdown,
        resolution_notes=s.resolution_notes,
        resolved_at=s.resolved_at,
        resolved_by_user_id=s.resolved_by_user_id,
    )


@router.post(
    "",
    response_model=InvestigationSessionDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Start Multi-Agent Investigation",
    description="Launches an end-to-end investigation running all 6 specialist agents with error isolation.",
)
def create_investigation(
    req: InvestigationStartRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_REVIEW)),
    tenant_ctx: Optional[TenantContext] = Depends(get_tenant_context),
) -> InvestigationSessionDetail:
    tenant_id = tenant_ctx.tenant_id if tenant_ctx else "default_tenant"
    try:
        session = orchestrator.start_investigation(
            db=db,
            tenant_id=tenant_id,
            user_id=current_user.id,
            user_role=current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role),
            invoice_id=req.invoice_id,
            document_id=req.document_id,
            case_id=req.case_id,
            strictness=req.strictness,
            price_tolerance_pct=req.price_tolerance_pct,
            qty_tolerance_pct=req.qty_tolerance_pct,
            amount_tolerance=req.amount_tolerance,
        )
        return _serialize_session_detail(session)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(ve))
    except Exception as exc:
        logger.error(f"Investigation execution failed: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Investigation failed: {str(exc)}",
        )


@router.get(
    "",
    response_model=InvestigationListResponse,
    summary="List Investigations",
    description="Retrieves paginated multi-agent investigations filtered by status and tenant.",
)
def list_investigations(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status_filter: Optional[str] = Query(None, alias="status", description="Session status filter"),
    risk_level: Optional[str] = Query(None, description="Risk level filter: LOW, MEDIUM, HIGH, CRITICAL"),
    resolution_status: Optional[str] = Query(None, description="Resolution filter: OPEN, IN_REVIEW, RESOLVED"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_REVIEW)),
    tenant_ctx: Optional[TenantContext] = Depends(get_tenant_context),
) -> InvestigationListResponse:
    tenant_id = tenant_ctx.tenant_id if tenant_ctx else "default_tenant"
    items, total = orchestrator.list_investigations(
        db=db,
        tenant_id=tenant_id,
        page=page,
        page_size=page_size,
        status=status_filter,
        risk_level=risk_level,
        resolution_status=resolution_status,
    )
    return InvestigationListResponse(
        items=[_serialize_session_summary(s) for s in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{id}",
    response_model=InvestigationSessionDetail,
    summary="Get Investigation Detail",
    description="Fetches full multi-agent findings, agent execution statuses, tasks, and audit trail.",
)
def get_investigation(
    id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_REVIEW)),
    tenant_ctx: Optional[TenantContext] = Depends(get_tenant_context),
) -> InvestigationSessionDetail:
    tenant_id = tenant_ctx.tenant_id if tenant_ctx else "default_tenant"
    session = orchestrator.get_investigation(db=db, session_uuid_or_id=id, tenant_id=tenant_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation '{id}' not found in current tenant.",
        )
    return _serialize_session_detail(session)


@router.post(
    "/{id}/assign",
    response_model=InvestigationSessionDetail,
    summary="Assign Investigation",
    description="Assigns the investigation to a designated user for review and follow-up.",
)
def assign_investigation(
    id: str,
    req: InvestigationAssignRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_REVIEW)),
    tenant_ctx: Optional[TenantContext] = Depends(get_tenant_context),
) -> InvestigationSessionDetail:
    tenant_id = tenant_ctx.tenant_id if tenant_ctx else "default_tenant"
    try:
        session = orchestrator.assign_investigation(
            db=db,
            session_uuid_or_id=id,
            assigned_to_user_id=req.assigned_to_user_id,
            tenant_id=tenant_id,
            current_user_id=current_user.id,
        )
        return _serialize_session_detail(session)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(ve))


@router.post(
    "/{id}/request-review",
    response_model=InvestigationSessionDetail,
    summary="Request Investigation Review",
    description="Marks the investigation as IN_REVIEW and registers requested documentation or explanations.",
)
def request_review(
    id: str,
    req: InvestigationReviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_REVIEW)),
    tenant_ctx: Optional[TenantContext] = Depends(get_tenant_context),
) -> InvestigationSessionDetail:
    tenant_id = tenant_ctx.tenant_id if tenant_ctx else "default_tenant"
    try:
        session = orchestrator.request_review(
            db=db,
            session_uuid_or_id=id,
            review_notes=req.review_notes,
            tenant_id=tenant_id,
            missing_docs=req.missing_docs,
            current_user_id=current_user.id,
        )
        return _serialize_session_detail(session)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(ve))


@router.post(
    "/{id}/resolve",
    response_model=InvestigationSessionDetail,
    summary="Resolve Investigation",
    description="Records formal human resolution decision (APPROVE_MANUAL, REJECT, CREDIT_NOTE_REQUESTED, DISPUTED).",
)
def resolve_investigation(
    id: str,
    req: InvestigationResolveRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_APPROVE)),
    tenant_ctx: Optional[TenantContext] = Depends(get_tenant_context),
) -> InvestigationSessionDetail:
    tenant_id = tenant_ctx.tenant_id if tenant_ctx else "default_tenant"
    try:
        session = orchestrator.resolve_investigation(
            db=db,
            session_uuid_or_id=id,
            decision=req.decision,
            notes=req.notes,
            tenant_id=tenant_id,
            current_user_id=current_user.id,
        )
        return _serialize_session_detail(session)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
