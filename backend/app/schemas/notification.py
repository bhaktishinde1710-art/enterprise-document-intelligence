import enum
from datetime import datetime, date
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class DeadlineStatus(str, enum.Enum):
    OVERDUE = "OVERDUE"
    UPCOMING = "UPCOMING"
    COMPLETED = "COMPLETED"
    UNCERTAIN = "UNCERTAIN"


class DeadlineType(str, enum.Enum):
    INVOICE_DUE = "INVOICE_DUE"
    CONTRACT_EXPIRATION = "CONTRACT_EXPIRATION"
    CONTRACT_RENEWAL = "CONTRACT_RENEWAL"
    CONTRACT_NOTICE_PERIOD = "CONTRACT_NOTICE_PERIOD"
    FORM_SUBMISSION = "FORM_SUBMISSION"


class NotificationResponse(BaseModel):
    id: int
    user_id: Optional[int] = None
    title: str
    message: str
    notification_type: str
    reference_document_id: Optional[int] = None
    is_read: bool = False
    trigger_days_remaining: Optional[int] = None
    channel: str = "IN_APP"
    link_url: Optional[str] = None
    document_title: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class NotificationListResponse(BaseModel):
    total: int
    unread_count: int
    items: List[NotificationResponse]
    page: int
    page_size: int


class UnreadCountResponse(BaseModel):
    unread_count: int


class DeadlineItem(BaseModel):
    id: str
    document_id: int
    document_code: str
    document_title: str
    document_type: str
    deadline_type: DeadlineType
    target_entity: Optional[str] = None
    deadline_date: Optional[date] = None
    days_remaining: Optional[int] = None
    status: DeadlineStatus
    confidence: Optional[float] = None
    is_overdue: bool = False
    is_uncertain: bool = False
    amount: Optional[float] = None
    currency: Optional[str] = None
    link_url: str
    notice_period_days: Optional[int] = None
    last_notification_days: Optional[int] = None
    is_completed: bool = False
    details: Dict[str, Any] = Field(default_factory=dict)

    model_config = {"from_attributes": True}


class DeadlineListResponse(BaseModel):
    total: int
    overdue_count: int
    upcoming_count: int
    completed_count: int
    uncertain_count: int
    items: List[DeadlineItem]
    page: int
    page_size: int


class DeadlineSummaryResponse(BaseModel):
    total: int
    overdue_count: int
    upcoming_count: int
    upcoming_7_days: int
    upcoming_30_days: int
    completed_count: int
    uncertain_count: int
    scheduler_running: bool = False
    last_scheduler_run: Optional[datetime] = None


class DeadlineSettingsResponse(BaseModel):
    reminder_intervals: List[int]
    email_alerts_enabled: bool
    scheduler_enabled: bool
    scheduler_interval_minutes: int
    scheduler_running: bool
    last_run_at: Optional[datetime] = None
    next_run_at: Optional[datetime] = None


class DeadlineSettingsUpdate(BaseModel):
    reminder_intervals: Optional[List[int]] = None
    email_alerts_enabled: Optional[bool] = None
