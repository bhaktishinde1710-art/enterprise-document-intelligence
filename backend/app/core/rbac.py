import enum
from typing import Callable, List, Set, Dict
from fastapi import HTTPException, status, Depends
from app.models.user import User, UserRole


class Permission(str, enum.Enum):
    # User Management
    USER_MANAGEMENT = "user:manage"

    # Document Operations
    DOCUMENT_UPLOAD = "document:upload"
    DOCUMENT_VIEW = "document:view"
    DOCUMENT_DELETE = "document:delete"

    # Extraction & Layout
    EXTRACTION_VIEW = "extraction:view"
    EXTRACTION_EDIT = "extraction:edit"

    # Review Queue & Human-in-the-Loop
    REVIEW_QUEUE_VIEW = "review:view"
    REVIEW_QUEUE_DECISION = "review:decision"

    # Deadlines & Notifications
    DEADLINE_TRACKING = "deadline:track"
    NOTIFICATION_VIEW = "notification:view"
    SEARCH_DOCUMENTS = "document:search"

    # Observability & Monitoring
    MONITORING_VIEW = "monitoring:view"

    # MLOps & Models
    MODEL_MANAGEMENT = "model:manage"

    # Audit & Compliance
    AUDIT_LOG_VIEW = "audit:view"

    # PII & Redaction
    PII_VIEW = "pii:view"
    PII_MANAGE = "pii:manage"

    # System Configuration
    SYSTEM_CONFIGURATION = "system:configure"

    # Accounts Payable & Workflow Governance
    AP_REVIEW = "ap:review"
    AP_APPROVE = "ap:approve"
    AP_POLICY_MANAGE = "ap:policy:manage"
    AP_VENDOR_MANAGE = "ap:vendor:manage"
    AP_INTEGRATION_MANAGE = "ap:integration:manage"


ROLE_PERMISSIONS: Dict[UserRole, Set[Permission]] = {
    UserRole.ADMIN: {
        Permission.USER_MANAGEMENT,
        Permission.DOCUMENT_UPLOAD,
        Permission.DOCUMENT_VIEW,
        Permission.DOCUMENT_DELETE,
        Permission.EXTRACTION_VIEW,
        Permission.EXTRACTION_EDIT,
        Permission.REVIEW_QUEUE_VIEW,
        Permission.REVIEW_QUEUE_DECISION,
        Permission.DEADLINE_TRACKING,
        Permission.NOTIFICATION_VIEW,
        Permission.SEARCH_DOCUMENTS,
        Permission.MONITORING_VIEW,
        Permission.MODEL_MANAGEMENT,
        Permission.AUDIT_LOG_VIEW,
        Permission.PII_VIEW,
        Permission.PII_MANAGE,
        Permission.SYSTEM_CONFIGURATION,
        Permission.AP_REVIEW,
        Permission.AP_APPROVE,
        Permission.AP_POLICY_MANAGE,
        Permission.AP_VENDOR_MANAGE,
        Permission.AP_INTEGRATION_MANAGE,
    },
    UserRole.REVIEWER: {
        Permission.DOCUMENT_VIEW,
        Permission.EXTRACTION_VIEW,
        Permission.EXTRACTION_EDIT,
        Permission.REVIEW_QUEUE_VIEW,
        Permission.REVIEW_QUEUE_DECISION,
        Permission.DEADLINE_TRACKING,
        Permission.NOTIFICATION_VIEW,
        Permission.SEARCH_DOCUMENTS,
        Permission.PII_VIEW,
        Permission.PII_MANAGE,
        Permission.AP_REVIEW,
        Permission.AP_APPROVE,
        Permission.AP_VENDOR_MANAGE,
    },
    UserRole.EMPLOYEE: {
        Permission.DOCUMENT_UPLOAD,
        Permission.DOCUMENT_VIEW,
        Permission.EXTRACTION_VIEW,
        Permission.DEADLINE_TRACKING,
        Permission.NOTIFICATION_VIEW,
        Permission.SEARCH_DOCUMENTS,
        Permission.PII_VIEW,
    },
    UserRole.AUDITOR: {
        Permission.DOCUMENT_VIEW,
        Permission.EXTRACTION_VIEW,
        Permission.DEADLINE_TRACKING,
        Permission.MONITORING_VIEW,
        Permission.AUDIT_LOG_VIEW,
        Permission.SEARCH_DOCUMENTS,
        Permission.PII_VIEW,
        Permission.AP_REVIEW,
    },
}


def has_permission(role: UserRole, permission: Permission) -> bool:
    """Checks whether a given UserRole possesses a specific Permission."""
    allowed_permissions = ROLE_PERMISSIONS.get(role, set())
    return permission in allowed_permissions


def check_role_access(user: User, allowed_roles: List[UserRole]) -> None:
    """Validates that the user's role is within the list of authorized roles."""
    if user.is_superuser:
        return
    if user.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Forbidden: Role '{user.role.value}' does not have sufficient permissions to access this resource.",
        )


def check_permission_access(user: User, required_permissions: List[Permission]) -> None:
    """Validates that the user possesses all required permissions."""
    if user.is_superuser:
        return
    user_perms = ROLE_PERMISSIONS.get(user.role, set())
    for perm in required_permissions:
        if perm not in user_perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Forbidden: Missing required permission '{perm.value}'.",
            )
