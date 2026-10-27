import json
import logging
import re
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List, Union
from sqlalchemy import or_, and_, func, desc
from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.user import User
from app.schemas.audit import AuditLogResponse, AuditLogListResponse, AuditLogSummaryResponse

logger = logging.getLogger("enterprise_document_intelligence.audit")


class AuditEvent:
    # 1. Authentication & Session
    USER_REGISTRATION = "USER_REGISTRATION"
    USER_LOGIN = "USER_LOGIN"
    USER_LOGIN_FAILED = "USER_LOGIN_FAILED"
    USER_LOGOUT = "USER_LOGOUT"
    PASSWORD_RESET = "PASSWORD_RESET"

    # 2. Document Operations
    DOCUMENT_UPLOADED = "DOCUMENT_UPLOADED"
    DOCUMENT_VIEWED = "DOCUMENT_VIEWED"
    DOCUMENT_DOWNLOADED = "DOCUMENT_DOWNLOADED"
    DOCUMENT_DELETED = "DOCUMENT_DELETED"

    # 3. Processing & OCR
    OCR_STARTED = "OCR_STARTED"
    OCR_COMPLETED = "OCR_COMPLETED"
    OCR_FAILED = "OCR_FAILED"
    CLASSIFICATION_RUN = "CLASSIFICATION_RUN"
    CLASSIFICATION_OVERRIDDEN = "CLASSIFICATION_OVERRIDDEN"
    LAYOUT_ANALYSIS_RUN = "LAYOUT_ANALYSIS_RUN"

    # 4. Extraction
    INVOICE_EXTRACTION = "INVOICE_EXTRACTION"
    CONTRACT_EXTRACTION = "CONTRACT_EXTRACTION"
    FORM_EXTRACTION = "FORM_EXTRACTION"

    # 5. Validation
    VALIDATION_RUN = "VALIDATION_RUN"
    VALIDATION_COMPLETED = "VALIDATION_COMPLETED"
    VALIDATION_FAILED = "VALIDATION_FAILED"

    # 6. PII & Privacy
    PII_DETECTION_RUN = "PII_DETECTION_RUN"
    PII_REDACTION_GENERATED = "PII_REDACTION_GENERATED"
    PII_REDACTION_VERIFIED = "PII_REDACTION_VERIFIED"
    PII_STATUS_UPDATED = "PII_STATUS_UPDATED"

    # 7. Human Review
    REVIEW_ENQUEUED = "REVIEW_ENQUEUED"
    REVIEW_ASSIGNED = "REVIEW_ASSIGNED"
    REVIEW_COMMENT_ADDED = "REVIEW_COMMENT_ADDED"
    REVIEW_CORRECTION_SUBMITTED = "REVIEW_CORRECTION_SUBMITTED"
    REVIEW_APPROVED = "REVIEW_APPROVED"
    REVIEW_REJECTED = "REVIEW_REJECTED"

    # 8. Deadlines & Alerts
    DEADLINE_SWEEP_EXECUTED = "DEADLINE_SWEEP_EXECUTED"
    NOTIFICATION_DISPATCHED = "NOTIFICATION_DISPATCHED"
    NOTIFICATION_READ = "NOTIFICATION_READ"
    DEADLINE_COMPLETED = "DEADLINE_COMPLETED"

    # 9. Search & Governance
    SEARCH_QUERY_EXECUTED = "SEARCH_QUERY_EXECUTED"
    USER_ROLE_UPDATED = "USER_ROLE_UPDATED"
    USER_STATUS_UPDATED = "USER_STATUS_UPDATED"
    SYSTEM_CONFIGURATION_UPDATED = "SYSTEM_CONFIGURATION_UPDATED"
    MODEL_OPERATION = "MODEL_OPERATION"


# Prohibited/sensitive credential tokens to sanitize
SENSITIVE_FIELD_NAMES = {
    "password",
    "passwd",
    "token",
    "secret",
    "authorization",
    "api_key",
    "apikey",
    "access_token",
    "refresh_token",
    "private_key",
    "credit_card",
    "card_number",
    "cvv",
    "ssn",
}

JWT_PATTERN = re.compile(r"^[A-Za-z0-9-_]+\.[A-Za-z0-9-_]+\.[A-Za-z0-9-_]+$")


def sanitize_audit_metadata(data: Any) -> Any:
    """
    Recursively scrubs credentials, passwords, tokens, and raw secrets from audit details.
    Preserves audit metadata while ensuring zero secret leakage.
    """
    if isinstance(data, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in data.items():
            k_lower = str(k).lower()
            if any(sens in k_lower for sens in SENSITIVE_FIELD_NAMES):
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = sanitize_audit_metadata(v)
        return cleaned
    elif isinstance(data, list):
        return [sanitize_audit_metadata(item) for item in data]
    elif isinstance(data, str):
        # Mask JWT tokens if present in plain string
        if JWT_PATTERN.match(data.strip()):
            return "[REDACTED_JWT_TOKEN]"
        return data
    return data


class AuditService:
    """
    Centralized service for logging, sanitizing, querying, and filtering compliance audit events.
    Enforces append-only storage and zero credential/raw secret leakage.
    """

    @staticmethod
    def log_event(
        db: Session,
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        actor: Optional[Union[User, int, str]] = None,
        outcome: str = "SUCCESS",
        details: Optional[Union[Dict[str, Any], str]] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        correlation_id: Optional[str] = None,
        commit: bool = True,
        tenant_id: Optional[str] = None,
    ) -> AuditLog:
        """
        Records a compliance audit entry with metadata sanitization and actor resolution.
        """
        user_id: Optional[int] = None
        actor_username: Optional[str] = None

        if isinstance(actor, User):
            user_id = actor.id
            actor_username = actor.username
            if not tenant_id and hasattr(actor, "tenant_memberships") and actor.tenant_memberships:
                default_mem = next((m for m in actor.tenant_memberships if m.is_default and m.is_active), None)
                if default_mem:
                    tenant_id = default_mem.tenant_id
        elif isinstance(actor, int):
            user_id = actor
            user_obj = db.query(User).filter(User.id == actor).first()
            if user_obj:
                actor_username = user_obj.username
        elif isinstance(actor, str):
            actor_username = actor

        if not tenant_id:
            tenant_id = "default_tenant"

        # Sanitize details payload
        sanitized_details_str: Optional[str] = None
        if details is not None:
            if isinstance(details, str):
                try:
                    parsed = json.loads(details)
                    sanitized_details_str = json.dumps(sanitize_audit_metadata(parsed))
                except Exception:
                    sanitized_details_str = details
            elif isinstance(details, dict) or isinstance(details, list):
                sanitized_details_str = json.dumps(sanitize_audit_metadata(details))

        entry = AuditLog(
            tenant_id=tenant_id,
            user_id=user_id,
            actor_username=actor_username,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            outcome=outcome.upper(),
            correlation_id=correlation_id,
            details=sanitized_details_str,
            ip_address=ip_address,
            user_agent=user_agent,
        )

        db.add(entry)
        if commit:
            db.commit()
            db.refresh(entry)

        return entry

    @staticmethod
    def log_correction(
        db: Session,
        actor: Optional[Union[User, int, str]],
        document_id: Union[int, str],
        field_name: str,
        original_value: Any,
        corrected_value: Any,
        reason: Optional[str] = None,
        correlation_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> AuditLog:
        """
        Convenience method to log authorized human-in-the-loop field corrections with before/after state.
        """
        payload = {
            "field_name": field_name,
            "original_value": str(original_value) if original_value is not None else None,
            "corrected_value": str(corrected_value) if corrected_value is not None else None,
            "reason": reason,
        }
        return AuditService.log_event(
            db=db,
            action=AuditEvent.REVIEW_CORRECTION_SUBMITTED,
            resource_type="document_field",
            resource_id=f"{document_id}:{field_name}",
            actor=actor,
            outcome="SUCCESS",
            details=payload,
            ip_address=ip_address,
            user_agent=user_agent,
            correlation_id=correlation_id,
        )

    @staticmethod
    def list_audit_logs(
        db: Session,
        actor_id: Optional[int] = None,
        actor_username: Optional[str] = None,
        action: Optional[str] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        outcome: Optional[str] = None,
        correlation_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
        tenant_id: Optional[str] = None,
    ) -> AuditLogListResponse:
        """
        Retrieves paginated, filtered audit events ordered by timestamp descending.
        """
        query = db.query(AuditLog)

        if tenant_id:
            query = query.filter(AuditLog.tenant_id == tenant_id)

        if actor_id is not None:
            query = query.filter(AuditLog.user_id == actor_id)

        if actor_username:
            query = query.filter(
                or_(
                    AuditLog.actor_username.ilike(f"%{actor_username}%"),
                    AuditLog.user.has(User.username.ilike(f"%{actor_username}%")),
                )
            )

        if action and action.upper() != "ALL":
            query = query.filter(AuditLog.action == action.upper())

        if resource_type and resource_type.lower() != "all":
            query = query.filter(func.lower(AuditLog.resource_type) == resource_type.lower())

        if resource_id:
            query = query.filter(AuditLog.resource_id == resource_id)

        if outcome and outcome.upper() != "ALL":
            query = query.filter(AuditLog.outcome == outcome.upper())

        if correlation_id:
            query = query.filter(AuditLog.correlation_id == correlation_id)

        if date_from:
            query = query.filter(AuditLog.timestamp >= date_from)

        if date_to:
            query = query.filter(AuditLog.timestamp <= date_to)

        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    AuditLog.action.ilike(term),
                    AuditLog.resource_type.ilike(term),
                    AuditLog.resource_id.ilike(term),
                    AuditLog.actor_username.ilike(term),
                    AuditLog.details.ilike(term),
                )
            )

        total = query.count()
        total_pages = max(1, (total + page_size - 1) // page_size)

        items = (
            query.order_by(desc(AuditLog.timestamp), desc(AuditLog.id))
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )

        # Backfill actor_username if missing from user relationship
        result_items: List[AuditLogResponse] = []
        for it in items:
            username = it.actor_username
            if not username and it.user:
                username = it.user.username
            
            result_items.append(
                AuditLogResponse(
                    id=it.id,
                    user_id=it.user_id,
                    actor_username=username,
                    action=it.action,
                    resource_type=it.resource_type,
                    resource_id=it.resource_id,
                    outcome=it.outcome,
                    correlation_id=it.correlation_id,
                    details=it.details,
                    ip_address=it.ip_address,
                    user_agent=it.user_agent,
                    timestamp=it.timestamp,
                )
            )

        return AuditLogListResponse(
            total=total,
            items=result_items,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    @staticmethod
    def get_audit_summary(db: Session) -> AuditLogSummaryResponse:
        """
        Aggregates summary telemetry across all audit events.
        """
        total = db.query(AuditLog).count()

        # Outcomes breakdown
        outcomes_rows = (
            db.query(AuditLog.outcome, func.count(AuditLog.id))
            .group_by(AuditLog.outcome)
            .all()
        )
        outcomes_map: Dict[str, int] = {row[0]: row[1] for row in outcomes_rows}

        # Top 5 actions
        top_actions_rows = (
            db.query(AuditLog.action, func.count(AuditLog.id).label("count"))
            .group_by(AuditLog.action)
            .order_by(desc("count"))
            .limit(5)
            .all()
        )
        top_actions = [{"action": r[0], "count": r[1]} for r in top_actions_rows]

        # Recent failures (FAILURE, DENIED, ERROR)
        recent_failures = (
            db.query(AuditLog)
            .filter(AuditLog.outcome.in_(["FAILURE", "DENIED", "ERROR"]))
            .count()
        )

        return AuditLogSummaryResponse(
            total_events=total,
            outcomes=outcomes_map,
            top_actions=top_actions,
            recent_failures=recent_failures,
        )


audit_service = AuditService()
