import os
import uuid
import pytest
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models.user import User, UserRole
from app.models.tenant import Tenant, TenantMembership, SupportAccessSession
from app.models.document import Document, DocumentStatus
from app.models.audit import AuditLog
from app.models.agent import AgentConversation, AgentMessage, AgentMessageRole
from app.services.agent.security import check_document_access
from app.services.tenant.service import tenant_service
from app.schemas.tenant import (
    TenantCreate,
    TenantUpdate,
    TenantSuspendRequest,
    TenantMembershipCreate,
    SupportAccessRequest,
)


@pytest.fixture
def auth_tenants_and_users(db_session: Session):
    """
    Creates two distinct isolated tenants (tenant_alpha, tenant_beta)
    with dedicated users for isolation testing.
    """
    # 1. Tenant Alpha
    t_alpha = db_session.query(Tenant).filter(Tenant.tenant_id == "tenant_alpha").first()
    if not t_alpha:
        t_alpha = Tenant(
            tenant_id="tenant_alpha",
            name="Alpha Corp",
            slug="alpha-corp",
            deployment_profile="SAAS",
            is_active=True,
            is_suspended=False,
            max_users=10,
            max_documents_per_month=1000,
            max_storage_bytes=104857600,  # 100 MB
            rate_limit_per_minute=120,
        )
        db_session.add(t_alpha)

    # 2. Tenant Beta
    t_beta = db_session.query(Tenant).filter(Tenant.tenant_id == "tenant_beta").first()
    if not t_beta:
        t_beta = Tenant(
            tenant_id="tenant_beta",
            name="Beta Logistics",
            slug="beta-logistics",
            deployment_profile="SAAS",
            is_active=True,
            is_suspended=False,
            max_users=10,
            max_documents_per_month=1000,
            max_storage_bytes=104857600,  # 100 MB
            rate_limit_per_minute=120,
        )
        db_session.add(t_beta)

    db_session.commit()

    # 3. Users for Tenant Alpha
    u_alpha = db_session.query(User).filter(User.username == "user_alpha").first()
    if not u_alpha:
        u_alpha = User(
            username="user_alpha",
            email="user@alpha.io",
            hashed_password=get_password_hash("Password123!"),
            role=UserRole.EMPLOYEE,
            is_active=True,
            is_superuser=False,
        )
        db_session.add(u_alpha)
        db_session.commit()
        db_session.refresh(u_alpha)

    # Membership Alpha
    mem_alpha = db_session.query(TenantMembership).filter(
        TenantMembership.tenant_id == "tenant_alpha",
        TenantMembership.user_id == u_alpha.id,
    ).first()
    if not mem_alpha:
        mem_alpha = TenantMembership(
            tenant_id="tenant_alpha",
            user_id=u_alpha.id,
            tenant_role="TENANT_MEMBER",
            is_default=True,
            is_active=True,
        )
        db_session.add(mem_alpha)

    # 4. Users for Tenant Beta
    u_beta = db_session.query(User).filter(User.username == "user_beta").first()
    if not u_beta:
        u_beta = User(
            username="user_beta",
            email="user@beta.io",
            hashed_password=get_password_hash("Password123!"),
            role=UserRole.EMPLOYEE,
            is_active=True,
            is_superuser=False,
        )
        db_session.add(u_beta)
        db_session.commit()
        db_session.refresh(u_beta)

    # Membership Beta
    mem_beta = db_session.query(TenantMembership).filter(
        TenantMembership.tenant_id == "tenant_beta",
        TenantMembership.user_id == u_beta.id,
    ).first()
    if not mem_beta:
        mem_beta = TenantMembership(
            tenant_id="tenant_beta",
            user_id=u_beta.id,
            tenant_role="TENANT_MEMBER",
            is_default=True,
            is_active=True,
        )
        db_session.add(mem_beta)

    # 5. Global Admin
    admin_user = db_session.query(User).filter(User.username == "global_platform_admin").first()
    if not admin_user:
        admin_user = User(
            username="global_platform_admin",
            email="platform_admin@enterprise.io",
            hashed_password=get_password_hash("AdminPass123!"),
            role=UserRole.ADMIN,
            is_active=True,
            is_superuser=True,
        )
        db_session.add(admin_user)
        db_session.commit()
        db_session.refresh(admin_user)

    admin_mem = db_session.query(TenantMembership).filter(
        TenantMembership.tenant_id == "default_tenant",
        TenantMembership.user_id == admin_user.id,
    ).first()
    if not admin_mem:
        admin_mem = TenantMembership(
            tenant_id="default_tenant",
            user_id=admin_user.id,
            tenant_role="TENANT_ADMIN",
            is_default=True,
            is_active=True,
        )
        db_session.add(admin_mem)

    db_session.commit()

    token_alpha = create_access_token(subject=str(u_alpha.id), claims={"role": u_alpha.role.value})
    token_beta = create_access_token(subject=str(u_beta.id), claims={"role": u_beta.role.value})
    token_admin = create_access_token(subject=str(admin_user.id), claims={"role": admin_user.role.value, "is_superuser": True})

    return {
        "t_alpha": t_alpha,
        "t_beta": t_beta,
        "u_alpha": u_alpha,
        "u_beta": u_beta,
        "admin": admin_user,
        "headers_alpha": {"Authorization": f"Bearer {token_alpha}", "X-Tenant-ID": "tenant_alpha"},
        "headers_beta": {"Authorization": f"Bearer {token_beta}", "X-Tenant-ID": "tenant_beta"},
        "headers_admin": {"Authorization": f"Bearer {token_admin}", "X-Tenant-ID": "default_tenant"},
    }


def test_tenant_provisioning_and_lifecycle(client: TestClient, db_session: Session, auth_tenants_and_users):
    """Verifies tenant creation, details querying, quota updates, suspension, and reactivation."""
    admin_headers = auth_tenants_and_users["headers_admin"]
    tid = f"tenant_{uuid.uuid4().hex[:8]}"

    # 1. Create Tenant
    create_payload = {
        "tenant_id": tid,
        "name": "Gamma Manufacturing",
        "slug": f"gamma-{uuid.uuid4().hex[:6]}",
        "deployment_profile": "SAAS",
        "max_users": 25,
        "max_documents_per_month": 5000,
        "max_storage_bytes": 52428800,  # 50 MB
        "rate_limit_per_minute": 100,
        "data_retention_days": 180,
    }
    resp = client.post("/api/v1/tenants", json=create_payload, headers=admin_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["tenant_id"] == tid
    assert data["name"] == "Gamma Manufacturing"
    assert data["is_active"] is True
    assert data["is_suspended"] is False

    # 2. Get Details
    get_resp = client.get(f"/api/v1/tenants/{tid}", headers=admin_headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["max_users"] == 25

    # 3. Update Quotas
    patch_resp = client.patch(
        f"/api/v1/tenants/{tid}",
        json={"name": "Gamma Industries", "max_users": 40},
        headers=admin_headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "Gamma Industries"
    assert patch_resp.json()["max_users"] == 40

    # 4. Suspend Tenant
    suspend_resp = client.post(
        f"/api/v1/tenants/{tid}/suspend",
        json={"reason": "Overdue billing invoice payment"},
        headers=admin_headers,
    )
    assert suspend_resp.status_code == 200
    assert suspend_resp.json()["is_suspended"] is True
    assert suspend_resp.json()["suspension_reason"] == "Overdue billing invoice payment"

    # 5. Reactivate Tenant
    reactivate_resp = client.post(
        f"/api/v1/tenants/{tid}/activate",
        headers=admin_headers,
    )
    assert reactivate_resp.status_code == 200
    assert reactivate_resp.json()["is_suspended"] is False
    assert reactivate_resp.json()["suspension_reason"] is None


def test_tenant_id_manipulation_defense(client: TestClient, auth_tenants_and_users):
    """Ensures a user cannot forge X-Tenant-ID to access another tenant where they lack membership."""
    headers_alpha = auth_tenants_and_users["headers_alpha"]

    # User Alpha tries to masquerade as Tenant Beta
    spoofed_headers = {
        "Authorization": headers_alpha["Authorization"],
        "X-Tenant-ID": "tenant_beta",
    }
    resp = client.get("/api/v1/documents", headers=spoofed_headers)
    assert resp.status_code == 403
    assert "not an authorized member" in resp.json()["detail"].lower()


def test_cross_tenant_document_retrieval_blocking(client: TestClient, db_session: Session, auth_tenants_and_users):
    """Verifies that Tenant B cannot read or download documents belonging to Tenant A."""
    u_alpha = auth_tenants_and_users["u_alpha"]
    headers_beta = auth_tenants_and_users["headers_beta"]

    # 1. Create a document directly under Tenant Alpha
    doc_id = f"doc_{uuid.uuid4().hex[:10]}"
    doc_alpha = Document(
        document_id=doc_id,
        tenant_id="tenant_alpha",
        filename=f"{doc_id}_invoice.pdf",
        original_filename="secret_alpha_invoice.pdf",
        file_path="documents/secret_alpha.pdf",
        file_size_bytes=4096,
        file_type="application/pdf",
        file_hash=uuid.uuid4().hex,
        status=DocumentStatus.UPLOADED,
        uploader_id=u_alpha.id,
        ocr_raw_text="CONFIDENTIAL ALPHA CONTRACT DATA",
    )
    db_session.add(doc_alpha)
    db_session.commit()

    # 2. User Beta attempts to query Document Alpha
    resp = client.get(f"/api/v1/documents/{doc_id}", headers=headers_beta)
    assert resp.status_code == 403
    assert "belongs to another organization" in resp.json()["detail"].lower()

    # 3. User Beta attempts to download Document Alpha
    file_resp = client.get(f"/api/v1/documents/{doc_id}/file", headers=headers_beta)
    assert file_resp.status_code == 403


def test_cross_tenant_document_search_isolation(client: TestClient, db_session: Session, auth_tenants_and_users):
    """Verifies search results strictly isolate records by tenant."""
    u_alpha = auth_tenants_and_users["u_alpha"]
    u_beta = auth_tenants_and_users["u_beta"]
    headers_alpha = auth_tenants_and_users["headers_alpha"]
    headers_beta = auth_tenants_and_users["headers_beta"]

    unique_keyword = f"KWD_{uuid.uuid4().hex[:6]}"

    # Document in Alpha
    doc_a = Document(
        document_id=f"doc_{uuid.uuid4().hex[:8]}",
        tenant_id="tenant_alpha",
        filename="alpha_search.pdf",
        original_filename=f"alpha_{unique_keyword}.pdf",
        file_path="documents/a.pdf",
        file_size_bytes=1024,
        file_type="application/pdf",
        file_hash=uuid.uuid4().hex,
        status=DocumentStatus.UPLOADED,
        uploader_id=u_alpha.id,
        ocr_raw_text=f"Alpha content matching {unique_keyword}",
    )
    # Document in Beta
    doc_b = Document(
        document_id=f"doc_{uuid.uuid4().hex[:8]}",
        tenant_id="tenant_beta",
        filename="beta_search.pdf",
        original_filename=f"beta_{unique_keyword}.pdf",
        file_path="documents/b.pdf",
        file_size_bytes=1024,
        file_type="application/pdf",
        file_hash=uuid.uuid4().hex,
        status=DocumentStatus.UPLOADED,
        uploader_id=u_beta.id,
        ocr_raw_text=f"Beta content matching {unique_keyword}",
    )
    db_session.add_all([doc_a, doc_b])
    db_session.commit()

    # Search by Tenant Alpha
    res_a = client.post("/api/v1/search", json={"query": unique_keyword}, headers=headers_alpha)
    assert res_a.status_code == 200
    items_a = res_a.json()["items"]
    assert len(items_a) == 1
    assert items_a[0]["document_id"] == doc_a.document_id

    # Search by Tenant Beta
    res_b = client.post("/api/v1/search", json={"query": unique_keyword}, headers=headers_beta)
    assert res_b.status_code == 200
    items_b = res_b.json()["items"]
    assert len(items_b) == 1
    assert items_b[0]["document_id"] == doc_b.document_id


def test_cross_tenant_agent_tool_isolation(db_session: Session, auth_tenants_and_users):
    """Verifies that the agent tool security layer rejects cross-tenant document inspections."""
    u_alpha = auth_tenants_and_users["u_alpha"]

    doc_b = Document(
        document_id=f"doc_{uuid.uuid4().hex[:8]}",
        tenant_id="tenant_beta",
        filename="b.pdf",
        original_filename="b.pdf",
        file_path="b.pdf",
        file_size_bytes=500,
        file_type="application/pdf",
        file_hash=uuid.uuid4().hex,
        status=DocumentStatus.UPLOADED,
    )
    db_session.add(doc_b)
    db_session.commit()

    # User Alpha in Tenant Alpha attempting to access Document B
    allowed, err = check_document_access(user=u_alpha, document=doc_b, tenant_id="tenant_alpha")
    assert allowed is False
    assert "belongs to a different organization" in err


def test_cross_tenant_conversation_isolation(client: TestClient, db_session: Session, auth_tenants_and_users):
    """Verifies that agent conversations created in one tenant cannot be accessed from another."""
    u_alpha = auth_tenants_and_users["u_alpha"]
    headers_beta = auth_tenants_and_users["headers_beta"]

    conv = AgentConversation(
        conversation_uuid=f"conv_{uuid.uuid4().hex[:12]}",
        user_id=u_alpha.id,
        tenant_id="tenant_alpha",
        title="Confidential Alpha Investigation",
    )
    db_session.add(conv)
    db_session.commit()

    # User Beta tries to read Alpha conversation
    resp = client.get(f"/api/v1/agent/conversations/{conv.conversation_uuid}", headers=headers_beta)
    assert resp.status_code == 403
    assert "belongs to another organization" in resp.json()["detail"].lower()


def test_cross_tenant_audit_log_scoping(client: TestClient, db_session: Session, auth_tenants_and_users):
    """Verifies audit logs query filters by tenant_id for authorized auditors."""
    # Auditors with AUDIT_LOG_VIEW permission
    aud_alpha = User(
        username=f"aud_a_{uuid.uuid4().hex[:6]}",
        email=f"aud_a_{uuid.uuid4().hex[:6]}@alpha.io",
        hashed_password=get_password_hash("Pass123!"),
        role=UserRole.AUDITOR,
        is_active=True,
    )
    aud_beta = User(
        username=f"aud_b_{uuid.uuid4().hex[:6]}",
        email=f"aud_b_{uuid.uuid4().hex[:6]}@beta.io",
        hashed_password=get_password_hash("Pass123!"),
        role=UserRole.AUDITOR,
        is_active=True,
    )
    db_session.add_all([aud_alpha, aud_beta])
    db_session.commit()

    db_session.add_all([
        TenantMembership(tenant_id="tenant_alpha", user_id=aud_alpha.id, tenant_role="TENANT_AUDITOR", is_default=True, is_active=True),
        TenantMembership(tenant_id="tenant_beta", user_id=aud_beta.id, tenant_role="TENANT_AUDITOR", is_default=True, is_active=True),
    ])
    db_session.commit()

    t_aud_a = create_access_token(subject=str(aud_alpha.id), claims={"role": aud_alpha.role.value})
    t_aud_b = create_access_token(subject=str(aud_beta.id), claims={"role": aud_beta.role.value})
    headers_aud_a = {"Authorization": f"Bearer {t_aud_a}", "X-Tenant-ID": "tenant_alpha"}
    headers_aud_b = {"Authorization": f"Bearer {t_aud_b}", "X-Tenant-ID": "tenant_beta"}

    # Insert audit logs
    log_a = AuditLog(
        tenant_id="tenant_alpha",
        action="ALPHA_EVENT",
        resource_type="document",
        resource_id="doc_alpha_1",
    )
    log_b = AuditLog(
        tenant_id="tenant_beta",
        action="BETA_EVENT",
        resource_type="document",
        resource_id="doc_beta_1",
    )
    db_session.add_all([log_a, log_b])
    db_session.commit()

    resp_a = client.get("/api/v1/audit-logs", headers=headers_aud_a)
    assert resp_a.status_code == 200
    actions_a = [entry["action"] for entry in resp_a.json()["items"]]
    assert "ALPHA_EVENT" in actions_a
    assert "BETA_EVENT" not in actions_a

    resp_b = client.get("/api/v1/audit-logs", headers=headers_aud_b)
    assert resp_b.status_code == 200
    actions_b = [entry["action"] for entry in resp_b.json()["items"]]
    assert "BETA_EVENT" in actions_b
    assert "ALPHA_EVENT" not in actions_b


def test_tenant_suspension_enforcement(client: TestClient, db_session: Session, auth_tenants_and_users):
    """Verifies that suspended tenant users are blocked with 403 Forbidden."""
    t_alpha = auth_tenants_and_users["t_alpha"]
    headers_alpha = auth_tenants_and_users["headers_alpha"]

    t_alpha.is_suspended = True
    t_alpha.suspension_reason = "Payment overdue."
    db_session.commit()

    try:
        resp = client.get("/api/v1/documents", headers=headers_alpha)
        assert resp.status_code == 403
        assert "currently suspended" in resp.json()["detail"].lower()
    finally:
        t_alpha.is_suspended = False
        db_session.commit()


def test_global_admin_support_access_requirement(client: TestClient, db_session: Session, auth_tenants_and_users):
    """
    Verifies that a Global Admin cannot peek at customer tenant data without
    an explicit, audited support access session.
    """
    admin_headers = auth_tenants_and_users["headers_admin"]

    # 1. Admin attempts to directly switch into tenant_alpha without support session
    customer_headers = {
        "Authorization": admin_headers["Authorization"],
        "X-Tenant-ID": "tenant_alpha",
    }
    resp = client.get("/api/v1/documents", headers=customer_headers)
    assert resp.status_code == 403
    assert "require an active, audited support access session" in resp.json()["detail"]

    # 2. Admin initiates an audited support access session
    req_payload = {
        "reason": "Customer ticket #9824: investigate invoice parsing issue",
        "ticket_reference": "TICK-9824",
        "duration_minutes": 30,
    }
    session_resp = client.post(
        "/api/v1/tenants/tenant_alpha/support-access",
        json=req_payload,
        headers=admin_headers,
    )
    assert session_resp.status_code == 201
    session_data = session_resp.json()
    assert session_data["is_active"] is True
    session_uuid = session_data["session_uuid"]

    # 3. Now admin with customer_headers can access tenant_alpha!
    ok_resp = client.get("/api/v1/documents", headers=customer_headers)
    assert ok_resp.status_code == 200

    # 4. Revoke support access session
    revoke_resp = client.delete(
        f"/api/v1/tenants/tenant_alpha/support-access/{session_uuid}",
        headers=admin_headers,
    )
    assert revoke_resp.status_code == 200

    # 5. Access is immediately blocked again!
    blocked_again = client.get("/api/v1/documents", headers=customer_headers)
    assert blocked_again.status_code == 403


def test_tenant_usage_metrics_and_quota_enforcement(client: TestClient, db_session: Session, auth_tenants_and_users):
    """Tests usage metrics calculation and quota limits."""
    admin_headers = auth_tenants_and_users["headers_admin"]
    resp = client.get("/api/v1/tenants/tenant_alpha/usage", headers=admin_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["tenant_id"] == "tenant_alpha"
    assert "total_storage_bytes" in data
    assert "monthly_documents_count" in data
    assert "storage_usage_percent" in data

    # Test quota check via service
    can_upload, err = tenant_service.check_upload_quota(
        db=db_session,
        tenant_id="tenant_alpha",
        incoming_file_size_bytes=200000000,  # 200 MB exceeds 100 MB quota
    )
    assert can_upload is False
    assert "storage quota exceeded" in err.lower()


def test_private_deployment_mode_auto_binding(client: TestClient, db_session: Session, auth_tenants_and_users):
    """Verifies that in private mode, requests automatically bind to DEFAULT_TENANT_ID without X-Tenant-ID."""
    admin_headers = auth_tenants_and_users["headers_admin"]
    original_mode = settings.DEPLOYMENT_MODE
    try:
        settings.DEPLOYMENT_MODE = "private"
        # Request with no X-Tenant-ID header
        no_tenant_headers = {"Authorization": admin_headers["Authorization"]}
        resp = client.get("/api/v1/documents", headers=no_tenant_headers)
        assert resp.status_code == 200
    finally:
        settings.DEPLOYMENT_MODE = original_mode

