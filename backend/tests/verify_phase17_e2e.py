import os
import sys
import json
import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, Any

# Ensure backend root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database.session import get_db
from app.database.base_class import Base
from app.models.user import User, UserRole
from app.models.document import Document, DocumentStatus
from app.models.audit import AuditLog
from app.services.audit import AuditService, AuditEvent, audit_service, sanitize_audit_metadata
from app.core.security import create_access_token, get_password_hash


def setup_in_memory_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    return TestingSessionLocal(), client


def auth_headers_for(user: User) -> dict:
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


def main():
    print("=" * 80)
    print("PHASE 17 E2E VERIFICATION: AUDIT LOGGING & COMPLIANCE TRACEABILITY")
    print("=" * 80)

    db, client = setup_in_memory_db()

    # 1. Seed enterprise users across distinct roles
    admin = User(
        username="admin_secops",
        email="admin_secops@enterprise.io",
        hashed_password=get_password_hash("AdminPass123!"),
        full_name="SecOps Admin",
        role=UserRole.ADMIN,
        is_active=True,
    )
    auditor = User(
        username="compliance_auditor",
        email="auditor@enterprise.io",
        hashed_password=get_password_hash("AuditorPass123!"),
        full_name="Chief Compliance Auditor",
        role=UserRole.AUDITOR,
        is_active=True,
    )
    employee = User(
        username="employee_dave",
        email="dave@enterprise.io",
        hashed_password=get_password_hash("EmployeePass123!"),
        full_name="Dave Employee",
        role=UserRole.EMPLOYEE,
        is_active=True,
    )
    reviewer = User(
        username="reviewer_sarah",
        email="sarah@enterprise.io",
        hashed_password=get_password_hash("ReviewerPass123!"),
        full_name="Sarah Reviewer",
        role=UserRole.REVIEWER,
        is_active=True,
    )
    db.add_all([admin, auditor, employee, reviewer])
    db.commit()

    admin_hdr = auth_headers_for(admin)
    auditor_hdr = auth_headers_for(auditor)
    emp_hdr = auth_headers_for(employee)
    rev_hdr = auth_headers_for(reviewer)

    # -------------------------------------------------------------------------
    # TEST 1: Sanitization & Zero Secret / PII Leakage
    # -------------------------------------------------------------------------
    print("\n[TEST 1] Verifying Metadata Sanitization & Secret Scrubbing...")
    sensitive_data = {
        "user_email": "dave@enterprise.io",
        "password": "CleartextPassword999!",
        "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOjV9.signature",
        "api_key": "live_sk_abcdef123456",
        "credit_card": "4111-2222-3333-4444",
        "nested": {
            "token": "bearer_token_xyz",
            "safe_property": "production_cluster_eu",
        },
    }
    sanitized = sanitize_audit_metadata(sensitive_data)
    assert sanitized["password"] == "[REDACTED]"
    assert sanitized["access_token"] == "[REDACTED]"
    assert sanitized["api_key"] == "[REDACTED]"
    assert sanitized["credit_card"] == "[REDACTED]"
    assert sanitized["nested"]["token"] == "[REDACTED]"
    assert sanitized["nested"]["safe_property"] == "production_cluster_eu"
    print("  -> All passwords, tokens, API keys, and nested cards redacted cleanly.")
    print("  [PASS] Metadata sanitization successfully verified.")

    # -------------------------------------------------------------------------
    # TEST 2: Event Completeness across Categories & Before/After Values
    # -------------------------------------------------------------------------
    print("\n[TEST 2] Verifying Event Completeness across Lifecycle Categories...")
    corr_id = f"corr_{uuid.uuid4().hex[:10]}"

    # A. Authentication Event (Login success & failure)
    AuditService.log_event(
        db=db,
        action=AuditEvent.USER_LOGIN,
        resource_type="USER",
        resource_id=str(employee.id),
        actor=employee,
        outcome="SUCCESS",
        correlation_id=corr_id,
        ip_address="10.0.4.15",
    )
    AuditService.log_event(
        db=db,
        action=AuditEvent.USER_LOGIN_FAILED,
        resource_type="USER",
        actor="intruder_bot",
        outcome="FAILURE",
        correlation_id=corr_id,
        details={"reason": "Invalid password attempt", "ip": "198.51.100.22"},
        ip_address="198.51.100.22",
    )

    # B. Document Lifecycle (Upload & Delete)
    AuditService.log_event(
        db=db,
        action=AuditEvent.DOCUMENT_UPLOADED,
        resource_type="document",
        resource_id="doc_compliance_101",
        actor=employee,
        outcome="SUCCESS",
        correlation_id=corr_id,
        details={"filename": "Q3_Financials.pdf", "size_bytes": 45000},
    )
    AuditService.log_event(
        db=db,
        action=AuditEvent.DOCUMENT_DELETED,
        resource_type="document",
        resource_id="doc_compliance_101",
        actor=admin,
        outcome="SUCCESS",
        details={"reason": "Retention policy expiry"},
    )

    # C. Processing & Extraction
    AuditService.log_event(
        db=db,
        action=AuditEvent.OCR_COMPLETED,
        resource_type="document",
        resource_id="doc_compliance_101",
        actor=employee,
        outcome="SUCCESS",
        details={"pages": 4, "avg_confidence": 0.94},
    )

    # D. Human-in-the-Loop Field Correction with Before/After State
    corr_entry = AuditService.log_correction(
        db=db,
        actor=reviewer,
        document_id="doc_compliance_101",
        field_name="total_amount",
        original_value="12500.00",
        corrected_value="14500.00",
        reason="OCR misread 4 as 2",
        correlation_id=corr_id,
    )
    assert corr_entry.action == AuditEvent.REVIEW_CORRECTION_SUBMITTED
    corr_parsed = json.loads(corr_entry.details)
    assert corr_parsed["original_value"] == "12500.00"
    assert corr_parsed["corrected_value"] == "14500.00"

    # E. Sensitive Search Query
    AuditService.log_event(
        db=db,
        action=AuditEvent.SEARCH_QUERY_EXECUTED,
        resource_type="search",
        actor=auditor,
        outcome="SUCCESS",
        details={"filters": {"has_pii": True}, "total_results": 14},
    )

    # F. System Configuration
    AuditService.log_event(
        db=db,
        action=AuditEvent.SYSTEM_CONFIGURATION_UPDATED,
        resource_type="system_settings",
        resource_id="deadline_settings",
        actor=admin,
        outcome="SUCCESS",
        details={"reminder_intervals": [30, 15, 7, 1]},
    )

    total_seeded = db.query(AuditLog).count()
    print(f"  -> Successfully recorded {total_seeded} distinct compliance events across lifecycle categories.")
    print("  [PASS] Event completeness and before/after corrections verified.")

    # -------------------------------------------------------------------------
    # TEST 3: Immutability Enforcement & Append-Only Controls
    # -------------------------------------------------------------------------
    print("\n[TEST 3] Verifying Immutability Safeguards & Disallowed Methods...")

    # 1. ORM-level event listeners prevent update and delete
    sample_entry = db.query(AuditLog).first()
    from app.models.audit import _prevent_audit_update, _prevent_audit_delete

    try:
        _prevent_audit_update(None, None, sample_entry)
        assert False, "Should have raised PermissionError on update"
    except PermissionError as pe:
        assert "append-only and cannot be updated" in str(pe)

    try:
        _prevent_audit_delete(None, None, sample_entry)
        assert False, "Should have raised PermissionError on delete"
    except PermissionError as pe:
        assert "append-only and cannot be deleted" in str(pe)

    # 2. REST API PUT /api/v1/audit-logs/{id} -> 405 Method Not Allowed
    res_put = client.put(f"/api/v1/audit-logs/{sample_entry.id}", json={"action": "TAMPERED"}, headers=admin_hdr)
    assert res_put.status_code == 405, f"Expected 405 on PUT, got {res_put.status_code}"

    # 3. REST API DELETE /api/v1/audit-logs/{id} -> 405 Method Not Allowed
    res_del = client.delete(f"/api/v1/audit-logs/{sample_entry.id}", headers=admin_hdr)
    assert res_del.status_code == 405, f"Expected 405 on DELETE, got {res_del.status_code}"
    print("  -> Application-level ORM listeners and HTTP 405 disallow update and deletion.")
    print("  [PASS] Immutability safeguards verified.")

    # -------------------------------------------------------------------------
    # TEST 4: Backend RBAC Enforcement
    # -------------------------------------------------------------------------
    print("\n[TEST 4] Verifying Role-Based Access Control (RBAC)...")
    # Admin (200 OK)
    resp_adm = client.get("/api/v1/audit-logs", headers=admin_hdr)
    assert resp_adm.status_code == 200

    # Auditor (200 OK)
    resp_aud = client.get("/api/v1/audit-logs", headers=auditor_hdr)
    assert resp_aud.status_code == 200

    # Employee (403 Forbidden)
    resp_emp = client.get("/api/v1/audit-logs", headers=emp_hdr)
    assert resp_emp.status_code == 403, f"Expected 403 for employee, got {resp_emp.status_code}"

    # Reviewer (403 Forbidden)
    resp_rev = client.get("/api/v1/audit-logs", headers=rev_hdr)
    assert resp_rev.status_code == 403, f"Expected 403 for reviewer, got {resp_rev.status_code}"

    # Unauthenticated (401 Unauthorized)
    resp_anon = client.get("/api/v1/audit-logs")
    assert resp_anon.status_code == 401
    print("  -> Only ADMIN and AUDITOR roles permitted access to audit trails.")
    print("  [PASS] RBAC access controls strictly verified.")

    # -------------------------------------------------------------------------
    # TEST 5: REST API Filtering, Pagination & Summary
    # -------------------------------------------------------------------------
    print("\n[TEST 5] Verifying API Filtering, Keyword Search, and Summary Telemetry...")

    # Filter by action
    resp_act = client.get(f"/api/v1/audit-logs?action={AuditEvent.DOCUMENT_DELETED}", headers=auditor_hdr)
    assert resp_act.status_code == 200
    act_data = resp_act.json()
    assert act_data["total"] >= 1
    assert all(it["action"] == AuditEvent.DOCUMENT_DELETED for it in act_data["items"])
    print(f"  -> Filter by action 'DOCUMENT_DELETED' returned {len(act_data['items'])} matching items.")

    # Filter by outcome
    resp_fail = client.get("/api/v1/audit-logs?outcome=FAILURE", headers=auditor_hdr)
    assert resp_fail.status_code == 200
    fail_data = resp_fail.json()
    assert fail_data["total"] >= 1
    assert all(it["outcome"] == "FAILURE" for it in fail_data["items"])
    print(f"  -> Filter by outcome 'FAILURE' returned {len(fail_data['items'])} security failure events.")

    # Filter by correlation_id
    resp_corr = client.get(f"/api/v1/audit-logs?correlation_id={corr_id}", headers=auditor_hdr)
    assert resp_corr.status_code == 200
    assert resp_corr.json()["total"] >= 4
    print(f"  -> Filter by correlation ID returned {resp_corr.json()['total']} correlated lifecycle events.")

    # Keyword Search
    resp_search = client.get("/api/v1/audit-logs?search=Financials", headers=auditor_hdr)
    assert resp_search.status_code == 200
    assert resp_search.json()["total"] >= 1

    # Pagination
    resp_page = client.get("/api/v1/audit-logs?page=1&page_size=3", headers=auditor_hdr)
    assert resp_page.status_code == 200
    p_data = resp_page.json()
    assert len(p_data["items"]) == 3
    assert p_data["page"] == 1
    assert p_data["page_size"] == 3
    assert p_data["total_pages"] >= 2
    print(f"  -> Pagination verified: 3 items returned on page 1 of {p_data['total_pages']}.")

    # Summary metrics
    resp_sum = client.get("/api/v1/audit-logs/summary", headers=auditor_hdr)
    assert resp_sum.status_code == 200
    sum_data = resp_sum.json()
    assert sum_data["total_events"] >= 8
    assert "SUCCESS" in sum_data["outcomes"]
    assert "FAILURE" in sum_data["outcomes"]
    assert sum_data["recent_failures"] >= 1
    print(f"  -> Summary: Total={sum_data['total_events']}, Failures={sum_data['recent_failures']}, Outcomes={sum_data['outcomes']}")

    # Check route aliases
    resp_alias_list = client.get("/api/audit-logs", headers=admin_hdr)
    assert resp_alias_list.status_code == 200
    resp_alias_sum = client.get("/api/audit-logs/summary", headers=admin_hdr)
    assert resp_alias_sum.status_code == 200
    print("  -> Route aliases `/api/audit-logs` and `/api/audit-logs/summary` verified.")
    print("  [PASS] REST API filters, pagination, and summaries verified.")

    # -------------------------------------------------------------------------
    # TEST 6: Real Endpoint Triggered Audit (Failed Login Event)
    # -------------------------------------------------------------------------
    print("\n[TEST 6] Verifying Live Endpoint Trigger (Authentication Failure Logging)...")
    prior_fails = db.query(AuditLog).filter(AuditLog.action == AuditEvent.USER_LOGIN_FAILED).count()

    # Submit bad login attempt
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "admin_secops@enterprise.io", "password": "WrongPassword999!"},
    )
    assert bad_login.status_code == 401

    post_fails = db.query(AuditLog).filter(AuditLog.action == AuditEvent.USER_LOGIN_FAILED).count()
    assert post_fails == prior_fails + 1

    latest_fail = (
        db.query(AuditLog)
        .filter(AuditLog.action == AuditEvent.USER_LOGIN_FAILED)
        .order_by(AuditLog.id.desc())
        .first()
    )
    assert latest_fail.outcome == "FAILURE"
    assert "Invalid credentials" in latest_fail.details
    print("  -> Real authentication failure automatically logged with outcome 'FAILURE'.")
    print("  [PASS] Live endpoint audit trigger successfully verified.")

    print("\n" + "=" * 80)
    print("ALL PHASE 17 E2E VERIFICATION CHECKS PASSED SUCCESSFULLY!")
    print("=" * 80)


if __name__ == "__main__":
    main()
