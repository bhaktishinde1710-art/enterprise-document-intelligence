from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class CopilotCitation(BaseModel):
    source_type: str = Field(..., description="DOCUMENT_CHUNK, INVESTIGATION, INVOICE, CONTRACT_CLAUSE, or SUPPLIER")
    document_id: Optional[str] = None
    filename: Optional[str] = None
    page_number: Optional[int] = 1
    section: Optional[str] = None
    source_record_id: Optional[str] = None
    excerpt: Optional[str] = None


class CopilotEvidenceItem(BaseModel):
    finding: Optional[str] = None
    agent: Optional[str] = None
    severity: Optional[str] = None
    financial_impact: Optional[float] = None
    invoice_number: Optional[str] = None


class CopilotAgentExecution(BaseModel):
    agent_or_tool: str
    status: str
    execution_time_ms: float
    error: Optional[str] = None


class CopilotMessageResponse(BaseModel):
    id: Optional[int] = None
    message_uuid: str
    role: str
    content: str
    thought_process: Optional[str] = None
    citations: List[CopilotCitation] = Field(default_factory=list)
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    tool_calls: Optional[List[Dict[str, Any]]] = None
    agent_executions: Optional[List[CopilotAgentExecution]] = None
    tokens_used: Optional[int] = None
    latency_ms: Optional[float] = None
    created_at: datetime


class CopilotConversationSummary(BaseModel):
    id: int
    conversation_uuid: str
    tenant_id: str
    title: str
    is_archived: bool
    message_count: int = 0
    created_at: datetime
    updated_at: Optional[datetime] = None


class CopilotConversationCreate(BaseModel):
    title: Optional[str] = Field("New Finance Chat", max_length=255)
    system_prompt_override: Optional[str] = None


class CopilotConversationDetail(CopilotConversationSummary):
    messages: List[CopilotMessageResponse] = Field(default_factory=list)


class CopilotConversationListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    conversations: List[CopilotConversationSummary]


class CopilotMessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=4000, description="User prompt or question to the Copilot")


class CopilotTurnResponse(BaseModel):
    conversation_uuid: str
    message_uuid: str
    role: str
    content: str
    thought_process: Optional[str] = None
    citations: List[CopilotCitation] = Field(default_factory=list)
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    tool_calls: Optional[List[Dict[str, Any]]] = None
    agent_executions: Optional[List[CopilotAgentExecution]] = None
    tokens_used: Optional[int] = None
    latency_ms: Optional[float] = None
    created_at: str


class CopilotHealthResponse(BaseModel):
    status: str
    provider: str
    is_available: bool
    status_message: str
    chat_model: str
    embedding_model: str
    is_local_inference: bool
    latency_ms: Optional[float] = None
