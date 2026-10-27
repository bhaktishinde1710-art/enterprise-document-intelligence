import json
import uuid
import pytest
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient

from app.models.user import User, UserRole
from app.models.audit import AuditLog
from app.core.security import get_password_hash, create_access_token
from app.services.audit import AuditService, AuditEvent, audit_service, sanitize_audit_metadata


@pytest.fixture
def test_users(db_session: Session):
    admin = User(
        username="admin_audit",
        email="admin_audit@enterprise.io",
        hashed_password=get_password_hash("AdminPass123!"),
        full_name="Audit Administrator",
        role=UserRole.ADMIN,
        is_active=True,
    )
    auditor = User(
        username="auditor_jane",
        email="auditor_jane@enterprise.io",
        hashed_password=get_password_hash("AuditorPass123!"),
        full_name="Jane Auditor",
        role=UserRole.AUDITOR,
        is_active=True,
    )
    employee = User(
        username="employee_mark",
        email="employee_mark@enterprise.io",
        hashed_password=get_password_hash("EmployeePass123!"),
        full_name="Mark Employee",
        role=UserRole.EMPLOYEE,
        is_active=True,
    )
    reviewer = User(
        username="reviewer_sam",
        email="reviewer_sam@enterprise.io",
        hashed_password=get_password_hash("ReviewerPass123!"),
        full_name="Sam Reviewer",
        role=UserRole.REVIEWER,
        is_active=True,
    )
    db_session.add_all([admin, auditor, employee, reviewer])
    db_session.commit()
    return {
        "admin": admin,
        "auditor": auditor,
        "employee": employee,
        "reviewer": reviewer,
    }


def auth_headers(user: User) -> dict:
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


# =============================================================================
# 1. Unit Tests for Audit Sanitization & Immutability
# =============================================================================

def test_sanitize_audit_metadata_scrubs_secrets():
    """Verify passwords, tokens, API keys, and JWT patterns are redacted."""
    raw_payload = {
        "user_email": "operator@enterprise.io",
        "password": "SuperSecretPassword123!",
        "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOjF9.signature",
        "api_key": "sec_live_998877665544",
        "nested_meta": {
            "token": "token_val_123",
            "safe_field": "public_metadata_ok",
            "credit_card": "4111111111111111",
        },
    }

    sanitized = sanitize_audit_metadata(raw_payload)

    assert sanitized["user_email"] == "operator@enterprise.io"
    assert sanitized["password"] == "[REDACTED]"
    assert sanitized["access_token"] == "[REDACTED]"
    assert sanitized["api_key"] == "[REDACTED]"
    assert sanitized["nested_meta"]["token"] == "[REDACTED]"
    assert sanitized["nested_meta"]["credit_card"] == "[REDACTED]"
    assert sanitized["nested_meta"]["safe_field"] == "public_metadata_ok"


def test_audit_log_orm_immutability(db_session: Session, test_users):
    """Verify application-level listeners prevent update and delete on AuditLog."""
    from app.models.audit import _prevent_audit_update, _prevent_audit_delete

    admin = test_users["admin"]
    entry = AuditLog(
        user_id=admin.id,
        action="TEST_ACTION",
        resource_type="system",
        resource_id="sys_1",
        details=json.dumps({"test": "value"}),
    )

    # 1. Verify UPDATE event raises PermissionError
    with pytest.raises(PermissionError, match="append-only and cannot be updated"):
        _prevent_audit_update(None, None, entry)

    # 2. Verify DELETE event raises PermissionError
    with pytest.raises(PermissionError, match="append-only and cannot be deleted"):
        _prevent_audit_delete(None, None, entry)


# =============================================================================
# 2. Service Layer: Event Completeness & Before/After Corrections
# =============================================================================

def test_audit_service_log_event_and_correction(db_session: Session, test_users):
    """Verify log_event records actor, outcome, correlation_id, and before/after values."""
    admin = test_users["admin"]
    corr_id = f"req_{uuid.uuid4().hex[:8]}"

    # Log standard event
    event = AuditService.log_event(
        db=db_session,
        action=AuditEvent.DOCUMENT_UPLOADED,
        resource_type="document",
        resource_id="doc_xyz",
        actor=admin,
        outcome="SUCCESS",
        correlation_id=corr_id,
        details={"filename": "invoice_sample.pdf", "size": 12000},
        ip_address="192.168.1.50",
        user_agent="pytest-client",
    )
    assert event.id is not None
    assert event.actor_username == admin.username
    assert event.outcome == "SUCCESS"
    assert event.correlation_id == corr_id

    # Log field correction with before/after values
    corr_event = AuditService.log_correction(
        db=db_session,
        actor=admin,
        document_id="doc_xyz",
        field_name="total_amount",
        original_value="100.00",
        corrected_value="150.00",
        reason="OCR misread 5 as 0",
        correlation_id=corr_id,
    )
    assert corr_event.action == AuditEvent.REVIEW_CORRECTION_SUBMITTED
    assert "total_amount" in corr_event.resource_id
    corr_details = json.loads(corr_event.details)
    assert corr_details["original_value"] == "100.00"
    assert corr_details["corrected_value"] == "150.00"
    assert corr_details["reason"] == "OCR misread 5 as 0"


# =============================================================================
# 3. RBAC Enforcement on Audit Log APIs
# =============================================================================

def test_audit_log_rbac_permissions(client: TestClient, test_users):
    """Verify ADMIN and AUDITOR can access audit logs; EMPLOYEE and REVIEWER are blocked."""
    admin_hdr = auth_headers(test_users["admin"])
    auditor_hdr = auth_headers(test_users["auditor"])
    emp_hdr = auth_headers(test_users["employee"])
    rev_hdr = auth_headers(test_users["reviewer"])

    # 1. Admin: 200 OK
    res_admin = client.get("/api/v1/audit-logs", headers=admin_hdr)
    assert res_admin.status_code == 200

    # 2. Auditor: 200 OK
    res_auditor = client.get("/api/v1/audit-logs", headers=auditor_hdr)
    assert res_auditor.status_code == 200

    # 3. Employee: 403 Forbidden
    res_emp = client.get("/api/v1/audit-logs", headers=emp_hdr)
    assert res_emp.status_code == 403

    # 4. Reviewer: 403 Forbidden
    res_rev = client.get("/api/v1/audit-logs", headers=rev_hdr)
    assert res_rev.status_code == 403

    # 5. Unauthenticated: 401 Unauthorized
    res_unauth = client.get("/api/v1/audit-logs")
    assert res_unauth.status_code == 401


# =============================================================================
# 4. REST API: Filtering, Search, Pagination, and Summary
# =============================================================================

def test_audit_log_query_filters_and_pagination(client: TestClient, db_session: Session, test_users):
    """Verify granular filters by action, outcome, actor, keyword search, and pagination."""
    admin = test_users["admin"]
    auditor = test_users["auditor"]
    admin_hdr = auth_headers(admin)

    # Seed diverse audit events
    now = datetime.now(timezone.utc)
    AuditService.log_event(
        db=db_session,
        action=AuditEvent.USER_LOGIN,
        resource_type="USER",
        resource_id=str(admin.id),
        actor=admin,
        outcome="SUCCESS",
    )
    AuditService.log_event(
        db=db_session,
        action=AuditEvent.USER_LOGIN_FAILED,
        resource_type="USER",
        actor="unknown_attacker",
        outcome="FAILURE",
        details={"reason": "Invalid password"},
    )
    AuditService.log_event(
        db=db_session,
        action=AuditEvent.DOCUMENT_DELETED,
        resource_type="document",
        resource_id="doc_del_99",
        actor=admin,
        outcome="SUCCESS",
        details={"filename": "Confidential_Specs.pdf"},
    )

    # Filter by action
    res_act = client.get(f"/api/v1/audit-logs?action={AuditEvent.USER_LOGIN_FAILED}", headers=admin_hdr)
    assert res_act.status_code == 200
    data_act = res_act.json()
    assert data_act["total"] >= 1
    assert all(it["action"] == AuditEvent.USER_LOGIN_FAILED for it in data_act["items"])

    # Filter by outcome
    res_out = client.get("/api/v1/audit-logs?outcome=FAILURE", headers=admin_hdr)
    assert res_out.status_code == 200
    data_out = res_out.json()
    assert data_out["total"] >= 1
    assert all(it["outcome"] == "FAILURE" for it in data_out["items"])

    # Search keyword
    res_search = client.get("/api/v1/audit-logs?search=Confidential_Specs", headers=admin_hdr)
    assert res_search.status_code == 200
    data_search = res_search.json()
    assert data_search["total"] >= 1
    assert "Confidential_Specs" in data_search["items"][0]["details"]

    # Pagination
    res_page = client.get("/api/v1/audit-logs?page=1&page_size=2", headers=admin_hdr)
    assert res_page.status_code == 200
    data_page = res_page.json()
    assert len(data_page["items"]) <= 2
    assert data_page["page"] == 1
    assert data_page["page_size"] == 2


def test_audit_summary_endpoint(client: TestClient, db_session: Session, test_users):
    """Verify /api/v1/audit-logs/summary aggregates event counts and outcomes."""
    admin = test_users["admin"]
    admin_hdr = auth_headers(admin)

    # Seed an audit event to verify summary aggregation
    AuditService.log_event(
        db=db_session,
        action=AuditEvent.USER_LOGIN,
        resource_type="USER",
        resource_id=str(admin.id),
        actor=admin,
        outcome="SUCCESS",
    )

    res_sum = client.get("/api/v1/audit-logs/summary", headers=admin_hdr)
    assert res_sum.status_code == 200
    data_sum = res_sum.json()
    assert "total_events" in data_sum
    assert "outcomes" in data_sum
    assert "top_actions" in data_sum
    assert data_sum["total_events"] >= 1

    # Check route alias /api/audit-logs/summary
    res_alias = client.get("/api/audit-logs/summary", headers=admin_hdr)
    assert res_alias.status_code == 200


def test_audit_log_delete_and_put_endpoints_disallowed(client: TestClient, db_session: Session, test_users):
    """Verify PUT and DELETE endpoints on audit logs return 405 Method Not Allowed."""
    admin_hdr = auth_headers(test_users["admin"])

    # Attempt DELETE
    res_del = client.delete("/api/v1/audit-logs/1", headers=admin_hdr)
    assert res_del.status_code == 405
    assert "append-only" in res_del.json()["detail"]

    # Attempt PUT
    res_put = client.put("/api/v1/audit-logs/1", json={"action": "HACKED"}, headers=admin_hdr)
    assert res_put.status_code == 405
    assert "append-only" in res_put.json()["detail"]


# =============================================================================
# 5. End-to-End Integration: Authentication Failure Audit Logging
# =============================================================================

def test_login_failure_records_audit_event(client: TestClient, db_session: Session, test_users):
    """Verify unsuccessful authentication attempts record USER_LOGIN_FAILED audit entries."""
    admin = test_users["admin"]
    initial_fail_count = db_session.query(AuditLog).filter(
        AuditLog.action == AuditEvent.USER_LOGIN_FAILED
    ).count()

    # Attempt login with wrong password
    bad_login_resp = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": admin.email, "password": "WrongPassword999!"},
    )
    assert bad_login_resp.status_code == 401

    # Verify audit log was recorded
    new_fail_count = db_session.query(AuditLog).filter(
        AuditLog.action == AuditEvent.USER_LOGIN_FAILED
    ).count()
    assert new_fail_count == initial_fail_count + 1

    latest_fail = (
        db_session.query(AuditLog)
        .filter(AuditLog.action == AuditEvent.USER_LOGIN_FAILED)
        .order_by(AuditLog.id.desc())
        .first()
    )
    assert latest_fail.outcome == "FAILURE"
    assert latest_fail.resource_type == "USER"
    assert admin.email in latest_fail.details
