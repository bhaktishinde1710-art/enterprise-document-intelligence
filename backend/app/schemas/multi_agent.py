import enum
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, ConfigDict


class AgentPersonaEnum(str, enum.Enum):
    CHIEF_CONTROLLER = "CHIEF_CONTROLLER"
    RECONCILIATION_SPECIALIST = "RECONCILIATION_SPECIALIST"
    PROCUREMENT_SPECIALIST = "PROCUREMENT_SPECIALIST"
    FRAUD_RISK_SPECIALIST = "FRAUD_RISK_SPECIALIST"


class MultiAgentSessionStatusEnum(str, enum.Enum):
    INITIATED = "INITIATED"
    ANALYZING = "ANALYZING"
    SYNTHESIZING = "SYNTHESIZING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class RiskLevelEnum(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class RecommendationTypeEnum(str, enum.Enum):
    AUTO_APPROVE = "AUTO_APPROVE"
    HUMAN_REVIEW = "HUMAN_REVIEW"
    ESCALATE_LEGAL = "ESCALATE_LEGAL"
    REJECT_FRAUD = "REJECT_FRAUD"


class DelegationMessageTypeEnum(str, enum.Enum):
    DELEGATION = "DELEGATION"
    RESPONSE = "RESPONSE"
    CHALLENGE = "CHALLENGE"
    CONSENSUS = "CONSENSUS"


class SpecialistFindingSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    finding_uuid: str
    persona: str
    finding_type: str
    severity: str
    title: str
    description: str
    confidence: float = 1.0
    financial_impact: Optional[float] = None
    evidence_citations: Optional[List[Dict[str, Any]]] = None
    metrics_payload: Optional[Dict[str, Any]] = None
    created_at: datetime


class AgentDelegationMessageSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    message_uuid: str
    from_persona: str
    to_persona: str
    message_type: str
    content: str
    structured_payload: Optional[Dict[str, Any]] = None
    created_at: datetime


class MultiAxisRiskBreakdown(BaseModel):
    reconciliation_risk: float = Field(default=0.0, ge=0.0, le=100.0)
    procurement_risk: float = Field(default=0.0, ge=0.0, le=100.0)
    fraud_risk: float = Field(default=0.0, ge=0.0, le=100.0)
    operational_risk: float = Field(default=0.0, ge=0.0, le=100.0)
    top_risk_driver: str = "NONE"
    notes: Optional[str] = None


class MultiAgentInvestigationRequest(BaseModel):
    case_id: Optional[int] = Field(None, description="AP Workflow Case ID to investigate")
    document_id: Optional[int] = Field(None, description="Document ID to investigate")
    invoice_number: Optional[str] = Field(None, description="Invoice Number reference")
    vendor_code: Optional[str] = Field(None, description="Vendor Code reference")
    focus_areas: List[str] = Field(
        default_factory=lambda: ["RECONCILIATION", "PROCUREMENT", "FRAUD_RISK"],
        description="Specialist agents to activate"
    )
    strictness_level: str = Field(default="STANDARD", description="Strictness profile: RELAXED, STANDARD, STRICT")
    human_instruction: Optional[str] = Field(None, max_length=2000, description="Optional ad-hoc instruction for the Controller")


class MultiAgentSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_uuid: str
    tenant_id: str
    case_id: Optional[int] = None
    document_id: Optional[int] = None
    status: str
    composite_risk_score: float
    risk_level: str
    confidence_score: float
    recommendation: str
    executive_summary: Optional[str] = None
    risk_breakdown: MultiAxisRiskBreakdown
    consensus_notes: Optional[str] = None
    iterations_count: int = 1
    duration_ms: Optional[float] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    findings_count: int = 0
    findings: List[SpecialistFindingSchema] = Field(default_factory=list)
    messages: List[AgentDelegationMessageSchema] = Field(default_factory=list)


class MultiAgentExecutiveDossier(BaseModel):
    session_uuid: str
    case_id: Optional[int] = None
    document_id: Optional[int] = None
    generated_at: datetime
    composite_risk_score: float
    risk_level: str
    recommendation: str
    total_financial_exposure: float
    executive_summary: str
    critical_findings: List[SpecialistFindingSchema] = Field(default_factory=list)
    warning_findings: List[SpecialistFindingSchema] = Field(default_factory=list)
    reconciliation_analysis: Dict[str, Any] = Field(default_factory=dict)
    procurement_compliance_analysis: Dict[str, Any] = Field(default_factory=dict)
    fraud_intelligence_analysis: Dict[str, Any] = Field(default_factory=dict)
    suggested_action_plan: List[str] = Field(default_factory=list)


class MultiAgentChatRequest(BaseModel):
    session_uuid: Optional[str] = Field(None, description="Existing session UUID, or creates new if omitted")
    case_id: Optional[int] = Field(None, description="Optional case context")
    message: str = Field(..., min_length=1, max_length=5000, description="User prompt or question")
    target_persona: Optional[str] = Field(
        default="CHIEF_CONTROLLER",
        description="Target agent: CHIEF_CONTROLLER, RECONCILIATION_SPECIALIST, PROCUREMENT_SPECIALIST, FRAUD_RISK_SPECIALIST"
    )


class MultiAgentChatResponse(BaseModel):
    session_uuid: str
    replying_persona: str
    message: str
    delegations: List[AgentDelegationMessageSchema] = Field(default_factory=list)
    active_risk_level: str
    recommendation: str


class SpecialistCatalogItem(BaseModel):
    persona: str
    name: str
    title: str
    description: str
    domain: str
    primary_capabilities: List[str]
    is_active: bool = True
