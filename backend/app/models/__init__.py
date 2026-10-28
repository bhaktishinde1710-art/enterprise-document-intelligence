from app.database.base_class import Base
from app.models.user import User, UserRole
from app.models.document import (
    Document,
    DocumentVersion,
    DocumentStatus,
    DocumentType,
    DocumentOCRResult,
    DocumentLayout,
    DocumentLayoutElement,
)
from app.models.classification import Classification
from app.models.extraction import ExtractedField
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.contract import ContractDetails, ContractClause
from app.models.form import FormDetails, FormField
from app.models.validation import ValidationResult, ValidationStatus, ValidationRun, ValidationSeverity
from app.models.review import (
    ReviewQueue,
    ReviewCorrection,
    ReviewHistory,
    ReviewStatus,
    ReviewPriority,
    ReviewActionType,
)
from app.models.pii import PIIDetection, PIIType, PIIStatus, PIIDetectionMethod
from app.models.notification import Notification, NotificationType
from app.models.ml_lifecycle import MLModel, ModelVersion, Experiment
from app.models.monitoring import DriftMetric
from app.models.audit import AuditLog
from app.models.retraining import RetrainingJob
from app.models.ap import (
    POStatus,
    GRNStatus,
    MatchMode,
    ReconciliationStatus,
    FindingSeverity,
    ApprovalStatus,
    Vendor,
    PurchaseOrder,
    PurchaseOrderLine,
    GoodsReceipt,
    GoodsReceiptLine,
    InvoicePOAllocation,
    InvoiceLineAllocation,
    ReconciliationRun,
    ReconciliationFinding,
    APApprovalCase,
    APDecisionHistory,
)
from app.models.agent import (
    AgentConversation,
    AgentMessage,
    AgentTask,
    AgentMessageRole,
    AgentTaskStatus,
)
from app.models.workflow import (
    WorkflowState,
    OutboxStatus,
    APApprovalPolicy,
    APWorkflowCase,
    APWorkflowEvent,
    WorkflowOutboxItem,
)
from app.models.integration import (
    APIKey,
    WebhookSubscription,
    WebhookDeliveryAttempt,
    IdempotencyRecord,
)
from app.models.tenant import (
    Tenant,
    TenantMembership,
    SupportAccessSession,
    TenantPolicy,
)
from app.models.multi_agent import (
    AgentPersona,
    MultiAgentSessionStatus,
    RiskLevel,
    RecommendationType,
    DelegationMessageType,
    MultiAgentSession,
    SpecialistAgentFinding,
    AgentDelegationMessage,
)
from app.models.copilot import (
    CopilotConversation,
    CopilotMessage,
    CopilotMessageRole,
    DocumentChunk,
)

__all__ = [
    "Base",
    "User",
    "UserRole",
    "Document",
    "DocumentVersion",
    "DocumentStatus",
    "DocumentType",
    "DocumentOCRResult",
    "DocumentLayout",
    "DocumentLayoutElement",
    "Classification",
    "ExtractedField",
    "InvoiceDetails",
    "InvoiceLineItem",
    "ContractDetails",
    "ContractClause",
    "FormDetails",
    "FormField",
    "ValidationResult",
    "ValidationStatus",
    "ValidationRun",
    "ValidationSeverity",
    "ReviewQueue",
    "ReviewCorrection",
    "ReviewHistory",
    "ReviewStatus",
    "ReviewPriority",
    "ReviewActionType",
    "PIIDetection",
    "PIIType",
    "PIIStatus",
    "PIIDetectionMethod",
    "Notification",
    "NotificationType",
    "MLModel",
    "ModelVersion",
    "Experiment",
    "DriftMetric",
    "AuditLog",
    "RetrainingJob",
    # Accounts Payable Models & Enums
    "POStatus",
    "GRNStatus",
    "MatchMode",
    "ReconciliationStatus",
    "FindingSeverity",
    "ApprovalStatus",
    "Vendor",
    "PurchaseOrder",
    "PurchaseOrderLine",
    "GoodsReceipt",
    "GoodsReceiptLine",
    "InvoicePOAllocation",
    "InvoiceLineAllocation",
    "ReconciliationRun",
    "ReconciliationFinding",
    "APApprovalCase",
    "APDecisionHistory",
    # Operational Agent Models & Enums
    "AgentConversation",
    "AgentMessage",
    "AgentTask",
    "AgentMessageRole",
    "AgentTaskStatus",
    # Workflow & Approval Models & Enums
    "WorkflowState",
    "OutboxStatus",
    "APApprovalPolicy",
    "APWorkflowCase",
    "APWorkflowEvent",
    "WorkflowOutboxItem",
    # Integrations & Webhooks Models
    "APIKey",
    "WebhookSubscription",
    "WebhookDeliveryAttempt",
    "IdempotencyRecord",
    # SaaS Tenancy Models (Phase 6)
    "Tenant",
    "TenantMembership",
    "SupportAccessSession",
    "TenantPolicy",
    # Multi-Agent Enterprise Intelligence Models (Phase 9/Evolution)
    "AgentPersona",
    "MultiAgentSessionStatus",
    "RiskLevel",
    "RecommendationType",
    "DelegationMessageType",
    "MultiAgentSession",
    "SpecialistAgentFinding",
    "AgentDelegationMessage",
    # Private Enterprise Finance Copilot & RAG (Phase 11)
    "CopilotConversation",
    "CopilotMessage",
    "CopilotMessageRole",
    "DocumentChunk",
]
