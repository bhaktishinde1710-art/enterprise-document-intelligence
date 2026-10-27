import enum
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.models.ap import GoodsReceipt, PurchaseOrder, Vendor
from app.models.contract import ContractDetails
from app.models.document import Document
from app.models.invoice import InvoiceDetails
from app.models.multi_agent import AgentPersona
from app.models.workflow import APWorkflowCase


class AgentExecutionStatus(str, enum.Enum):
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class AgentExecutionResult(BaseModel):
    agent_name: str
    persona: str
    status: AgentExecutionStatus = AgentExecutionStatus.SUCCESS
    duration_ms: float = 0.0
    risk_score: float = 0.0  # 0.0 to 100.0
    findings: List[Dict[str, Any]] = Field(default_factory=list)
    summary: str = ""
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    metrics: Dict[str, Any] = Field(default_factory=dict)
    data_sufficiency: str = "SUFFICIENT"  # "SUFFICIENT", "PARTIAL", "INSUFFICIENT"
    tasks: List[Dict[str, Any]] = Field(default_factory=list)
    draft_messages: List[Dict[str, Any]] = Field(default_factory=list)
    error_message: Optional[str] = None


class InvestigationContext:
    """
    Context container holding resolved entities, user authorization,
    and runtime parameters for specialist agents.
    """

    def __init__(
        self,
        db: Session,
        tenant_id: str = "default_tenant",
        user_id: Optional[int] = None,
        user_role: Optional[str] = None,
        invoice_id: Optional[int] = None,
        document_id: Optional[int] = None,
        case_id: Optional[int] = None,
        strictness: str = "STANDARD",
        price_tolerance_pct: float = 2.0,
        qty_tolerance_pct: float = 0.0,
        amount_tolerance: float = 5.0,
    ):
        self.db = db
        self.tenant_id = tenant_id
        self.user_id = user_id
        self.user_role = user_role
        self.invoice_id = invoice_id
        self.document_id = document_id
        self.case_id = case_id
        self.strictness = strictness
        self.price_tolerance_pct = price_tolerance_pct
        self.qty_tolerance_pct = qty_tolerance_pct
        self.amount_tolerance = amount_tolerance

        # Resolved domain objects
        self.invoice: Optional[InvoiceDetails] = None
        self.document: Optional[Document] = None
        self.case: Optional[APWorkflowCase] = None
        self.vendor: Optional[Vendor] = None
        self.po: Optional[PurchaseOrder] = None
        self.grns: List[GoodsReceipt] = []
        self.contracts: List[ContractDetails] = []
        self.active_contract: Optional[ContractDetails] = None

        # Prior agent execution outputs for chaining
        self.prior_results: Dict[str, AgentExecutionResult] = {}


class BaseSpecialistAgent(ABC):
    """Abstract base class for all enterprise specialist agents."""

    name: str
    persona: AgentPersona
    description: str
    timeout_seconds: float = 10.0

    @abstractmethod
    def run(self, ctx: InvestigationContext) -> AgentExecutionResult:
        """Executes the specialist agent's domain logic and returns structured findings."""
        pass

    def execute_with_guardrails(self, ctx: InvestigationContext) -> AgentExecutionResult:
        """Executes the agent with performance timing, isolation, and fail-safe error handling."""
        start_time = time.perf_counter()
        try:
            result = self.run(ctx)
            result.duration_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
            return result
        except Exception as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
            return AgentExecutionResult(
                agent_name=self.name,
                persona=self.persona.value,
                status=AgentExecutionStatus.FAILED,
                duration_ms=duration_ms,
                risk_score=25.0,  # Baseline uncertainty penalty
                summary=f"Agent '{self.name}' execution failed: {str(exc)}",
                error_message=str(exc),
                data_sufficiency="PARTIAL",
            )
