from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, ConfigDict, Field


class AuditLogResponse(BaseModel):
    id: int
    user_id: Optional[int] = None
    actor_username: Optional[str] = None
    action: str
    resource_type: str
    resource_id: Optional[str] = None
    outcome: str = "SUCCESS"
    correlation_id: Optional[str] = None
    details: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    timestamp: datetime

    model_config = ConfigDict(from_attributes=True)


class AuditLogListResponse(BaseModel):
    total: int
    items: List[AuditLogResponse]
    page: int
    page_size: int
    total_pages: int


class AuditLogSummaryResponse(BaseModel):
    total_events: int
    outcomes: Dict[str, int] = Field(default_factory=dict)
    top_actions: List[Dict[str, Any]] = Field(default_factory=list)
    recent_failures: int = 0
