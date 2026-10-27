import enum
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, ConfigDict


class CitationType(str, enum.Enum):
    VERIFIED_SOURCE_FACT = "VERIFIED_SOURCE_FACT"
    DETERMINISTIC_VALIDATION_RESULT = "DETERMINISTIC_VALIDATION_RESULT"
    AGENT_EXPLANATION = "AGENT_EXPLANATION"
    RECOMMENDATION_AWAITING_REVIEW = "RECOMMENDATION_AWAITING_REVIEW"


class DocumentCitation(BaseModel):
    citation_type: CitationType = Field(
        default=CitationType.VERIFIED_SOURCE_FACT,
        description="Epistemic nature of the citation"
    )
    document_id: str = Field(..., description="Document identifier reference")
    filename: Optional[str] = Field(None, description="Original or display filename")
    page_number: Optional[int] = Field(None, description="Page number where evidence appears")
    field_name: Optional[str] = Field(None, description="Extracted entity or field name")
    bounding_box: Optional[List[float]] = Field(None, description="Normalized coordinates [x1, y1, x2, y2]")
    snippet: Optional[str] = Field(None, description="Verbatim textual snippet from source")
    confidence: Optional[float] = Field(None, description="Confidence score of source extraction")


class ToolCallRecord(BaseModel):
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    call_id: Optional[str] = None


class ToolResultRecord(BaseModel):
    tool_name: str
    call_id: Optional[str] = None
    success: bool
    data: Optional[Any] = None
    error: Optional[str] = None
    execution_time_ms: Optional[float] = None


class AgentMessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=10000, description="User prompt or instruction")
    system_instructions: Optional[str] = Field(None, max_length=2000, description="Optional per-turn system guidance")
    async_mode: bool = Field(False, description="Whether to dispatch as an asynchronous background task")


class AgentMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    message_uuid: str
    conversation_id: int
    role: str
    content: str
    thought_process: Optional[str] = None
    citations: List[DocumentCitation] = Field(default_factory=list)
    tool_calls: List[ToolCallRecord] = Field(default_factory=list)
    tool_results: List[ToolResultRecord] = Field(default_factory=list)
    tokens_used: Optional[int] = None
    latency_ms: Optional[float] = None
    created_at: datetime


class AgentConversationCreate(BaseModel):
    title: Optional[str] = Field(None, max_length=255, description="Conversation session title")
    system_prompt_override: Optional[str] = Field(None, max_length=4000)
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict)


class AgentConversationUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=255)
    is_archived: Optional[bool] = None
    metadata: Optional[Dict[str, Any]] = None


class AgentConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_uuid: str
    user_id: int
    tenant_id: str
    title: str
    is_archived: bool
    message_count: int = 0
    created_at: datetime
    updated_at: Optional[datetime] = None
    metadata: Optional[Dict[str, Any]] = None


class AgentConversationDetailResponse(AgentConversationResponse):
    messages: List[AgentMessageResponse] = Field(default_factory=list)


class AgentConversationListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    conversations: List[AgentConversationResponse]


class AgentTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_uuid: str
    conversation_id: Optional[int] = None
    user_id: int
    tenant_id: str
    task_type: str
    status: str
    iterations_count: int = 0
    duration_ms: Optional[float] = None
    result: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None


class ToolDefinitionResponse(BaseModel):
    name: str
    description: str
    parameters_schema: Dict[str, Any]
    requires_permission: Optional[str] = None
    is_sensitive: bool = False
