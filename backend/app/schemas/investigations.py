from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class InvestigationStartRequest(BaseModel):
    invoice_id: Optional[int] = Field(None, description="Optional invoice details ID to audit")
    document_id: Optional[int] = Field(None, description="Optional document ID containing the invoice/contract")
    case_id: Optional[int] = Field(None, description="Optional AP workflow case ID")
    strictness: str = Field("STANDARD", description="Audit strictness profile: LENIENT, STANDARD, STRICT")
    price_tolerance_pct: float = Field(2.0, description="Allowed unit price variance percentage (default 2.0%)")
    qty_tolerance_pct: float = Field(0.0, description="Allowed quantity variance percentage (default 0.0%)")
    amount_tolerance: float = Field(5.0, description="Allowed monetary threshold difference (default 5.0 currency units)")


class InvestigationAssignRequest(BaseModel):
    assigned_to_user_id: int = Field(..., description="Target user ID to assign this investigation to")


class InvestigationReviewRequest(BaseModel):
    review_notes: str = Field(..., min_length=3, description="Notes describing why human review is required")
    missing_docs: Optional[List[str]] = Field(default_factory=list, description="Missing documentation identifiers")


class InvestigationResolveRequest(BaseModel):
    decision: str = Field(..., description="Decision: APPROVE_MANUAL, REJECT, CREDIT_NOTE_REQUESTED, DISPUTED")
    notes: str = Field(..., min_length=3, description="Justification notes for audit compliance")


class SpecialistFindingResponse(BaseModel):
    finding_uuid: str
    persona: str
    finding_type: str
    severity: str
    title: str
    description: str
    confidence: float
    financial_impact: Optional[float] = None
    evidence_citations: Optional[Dict[str, Any]] = None
    created_at: datetime


class AgentStatusResponse(BaseModel):
    agent_name: str
    persona: str
    description: str
    status: str
    timeout_seconds: float
    version: str
    governance: str


class InvestigationSessionSummary(BaseModel):
    id: int
    session_uuid: str
    tenant_id: str
    status: str
    composite_risk_score: float
    risk_level: str
    recommendation: str
    executive_summary: Optional[str] = None
    reconciliation_risk_score: float
    procurement_risk_score: float
    fraud_risk_score: float
    operational_risk_score: float
    resolution_status: str
    resolution_decision: Optional[str] = None
    assigned_to_user_id: Optional[int] = None
    duration_ms: Optional[float] = None
    created_at: datetime
    updated_at: Optional[datetime] = None


class InvestigationSessionDetail(InvestigationSessionSummary):
    findings: List[SpecialistFindingResponse] = Field(default_factory=list)
    agent_execution_statuses: Optional[Dict[str, Any]] = None
    tasks: Optional[List[Dict[str, Any]]] = None
    audit_trail: Optional[List[Dict[str, Any]]] = None
    risk_breakdown: Optional[Dict[str, Any]] = None
    resolution_notes: Optional[str] = None
    resolved_at: Optional[datetime] = None
    resolved_by_user_id: Optional[int] = None


class InvestigationListResponse(BaseModel):
    items: List[InvestigationSessionSummary]
    total: int
    page: int
    page_size: int
