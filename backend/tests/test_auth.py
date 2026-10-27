from datetime import timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token, get_password_hash
from app.models.user import User, UserRole
from app.models.audit import AuditLog


def create_test_user_in_db(
    db: Session,
    email: str = "testuser@enterprise.com",
    username: str = "testuser",
    password: str = "Password123!",
    role: UserRole = UserRole.EMPLOYEE,
    is_active: bool = True,
    is_superuser: bool = False,
) -> User:
    """Helper to insert a user directly into test DB."""
    user = User(
        email=email.lower(),
        username=username,
        hashed_password=get_password_hash(password),
        full_name="Test User",
        role=role,
        is_active=is_active,
        is_superuser=is_superuser,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_token_for_user(user: User) -> str:
    """Helper to generate JWT for a user."""
    claims = {"role": user.role.value, "username": user.username, "email": user.email}
    return create_access_token(subject=user.id, claims=claims)


# ============================================================
# Registration Tests
# ============================================================

def test_successful_registration(client: TestClient, db_session: Session):
    """Test standard user registration via POST /api/v1/auth/register."""
    payload = {
        "email": "newuser@enterprise.com",
        "username": "newuser",
        "password": "SecurePassword123",
        "full_name": "New Enterprise User",
        "role": "EMPLOYEE",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "newuser@enterprise.com"
    assert data["username"] == "newuser"
    assert data["role"] == "EMPLOYEE"
    assert "password" not in data  # Never expose passwords

    # Verify database state
    user = db_session.query(User).filter_by(email="newuser@enterprise.com").first()
    assert user is not None
    assert user.hashed_password.startswith("$2")  # bcrypt hash signature

    # Verify audit log entry
    audit = db_session.query(AuditLog).filter_by(action="USER_REGISTRATION").first()
    assert audit is not None
    assert audit.resource_id == str(user.id)


def test_duplicate_email_registration(client: TestClient, db_session: Session):
    """Test duplicate email rejection."""
    create_test_user_in_db(db_session, email="existing@enterprise.com", username="existing1")
    payload = {
        "email": "existing@enterprise.com",
        "username": "different_username",
        "password": "Password123",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 400
    assert "email address already exists" in response.json()["detail"]


def test_duplicate_username_registration(client: TestClient, db_session: Session):
    """Test duplicate username rejection."""
    create_test_user_in_db(db_session, email="unique1@enterprise.com", username="samename")
    payload = {
        "email": "unique2@enterprise.com",
        "username": "samename",
        "password": "Password123",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 400
    assert "username already exists" in response.json()["detail"]


def test_weak_password_registration(client: TestClient):
    """Test rejection of weak passwords during registration."""
    # Less than 8 characters
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "weak@enterprise.com", "username": "weakuser1", "password": "abc"},
    )
    assert response.status_code == 422

    # No digits
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "weak2@enterprise.com", "username": "weakuser2", "password": "onlylettershere"},
    )
    assert response.status_code == 422


# ============================================================
# Login Tests
# ============================================================

def test_successful_login_with_email(client: TestClient, db_session: Session):
    """Test login using registered email address."""
    create_test_user_in_db(
        db_session,
        email="login_email@enterprise.com",
        username="login_user",
        password="MySecretPassword99",
    )
    response = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "login_email@enterprise.com", "password": "MySecretPassword99"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "login_email@enterprise.com"


def test_successful_login_with_username(client: TestClient, db_session: Session):
    """Test login using username."""
    create_test_user_in_db(
        db_session,
        email="username_login@enterprise.com",
        username="john_doe",
        password="ValidPassword123",
    )
    response = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "john_doe", "password": "ValidPassword123"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["user"]["username"] == "john_doe"


def test_login_incorrect_password(client: TestClient, db_session: Session):
    """Test login failure on incorrect password."""
    create_test_user_in_db(db_session, email="wrongpw@enterprise.com", password="CorrectPassword1")
    response = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "wrongpw@enterprise.com", "password": "WrongPassword99"},
    )
    assert response.status_code == 401
    assert "Incorrect" in response.json()["detail"]


def test_login_nonexistent_user(client: TestClient):
    """Test login failure on non-existent account."""
    response = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "ghost@enterprise.com", "password": "Password123"},
    )
    assert response.status_code == 401


def test_login_deactivated_user(client: TestClient, db_session: Session):
    """Test login rejection for deactivated accounts."""
    create_test_user_in_db(
        db_session,
        email="deactivated@enterprise.com",
        password="Password123",
        is_active=False,
    )
    response = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "deactivated@enterprise.com", "password": "Password123"},
    )
    assert response.status_code == 403
    assert "deactivated" in response.json()["detail"]


# ============================================================
# Token & /me Endpoint Tests
# ============================================================

def test_current_user_me_endpoint(client: TestClient, db_session: Session):
    """Test authenticated profile retrieval via GET /api/v1/auth/me."""
    user = create_test_user_in_db(db_session, email="me_user@enterprise.com", username="me_user")
    token = get_token_for_user(user)

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == user.id
    assert data["email"] == "me_user@enterprise.com"


def test_me_endpoint_missing_token(client: TestClient):
    """Test rejection when Authorization header is absent."""
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401


def test_me_endpoint_invalid_token(client: TestClient):
    """Test rejection when token signature or format is corrupted."""
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not.a.valid.jwt.token"},
    )
    assert response.status_code == 401


def test_me_endpoint_expired_token(client: TestClient, db_session: Session):
    """Test rejection of expired JWT token."""
    user = create_test_user_in_db(db_session, email="expired@enterprise.com", username="expired_user")
    # Expired 15 minutes ago
    expired_token = create_access_token(
        subject=user.id,
        expires_delta=timedelta(minutes=-15),
    )
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert response.status_code == 401
    assert "expired" in response.json()["detail"].lower()


# ============================================================
# Role-Based Access Control (RBAC) Tests
# ============================================================

def test_rbac_admin_authorization(client: TestClient, db_session: Session):
    """Verify ADMIN role access to admin-only endpoint, and rejection of non-admins."""
    admin_user = create_test_user_in_db(db_session, email="admin@enterprise.com", username="adm", role=UserRole.ADMIN)
    reviewer = create_test_user_in_db(db_session, email="rev@enterprise.com", username="rev", role=UserRole.REVIEWER)
    employee = create_test_user_in_db(db_session, email="emp@enterprise.com", username="emp", role=UserRole.EMPLOYEE)
    auditor = create_test_user_in_db(db_session, email="aud@enterprise.com", username="aud", role=UserRole.AUDITOR)

    admin_token = get_token_for_user(admin_user)
    reviewer_token = get_token_for_user(reviewer)
    employee_token = get_token_for_user(employee)
    auditor_token = get_token_for_user(auditor)

    # Admin access -> 200 OK
    res_admin = client.get("/api/v1/auth/test/admin-only", headers={"Authorization": f"Bearer {admin_token}"})
    assert res_admin.status_code == 200

    # Reviewer access -> 403 Forbidden
    res_rev = client.get("/api/v1/auth/test/admin-only", headers={"Authorization": f"Bearer {reviewer_token}"})
    assert res_rev.status_code == 403

    # Employee access -> 403 Forbidden
    res_emp = client.get("/api/v1/auth/test/admin-only", headers={"Authorization": f"Bearer {employee_token}"})
    assert res_emp.status_code == 403

    # Auditor access -> 403 Forbidden
    res_aud = client.get("/api/v1/auth/test/admin-only", headers={"Authorization": f"Bearer {auditor_token}"})
    assert res_aud.status_code == 403


def test_rbac_reviewer_authorization(client: TestClient, db_session: Session):
    """Verify REVIEWER role access and rejection of unauthorized roles."""
    admin = create_test_user_in_db(db_session, email="adm2@enterprise.com", username="adm2", role=UserRole.ADMIN)
    reviewer = create_test_user_in_db(db_session, email="rev2@enterprise.com", username="rev2", role=UserRole.REVIEWER)
    employee = create_test_user_in_db(db_session, email="emp2@enterprise.com", username="emp2", role=UserRole.EMPLOYEE)

    admin_token = get_token_for_user(admin)
    reviewer_token = get_token_for_user(reviewer)
    employee_token = get_token_for_user(employee)

    # Reviewer -> 200 OK
    res_rev = client.get("/api/v1/auth/test/reviewer-access", headers={"Authorization": f"Bearer {reviewer_token}"})
    assert res_rev.status_code == 200

    # Admin -> 200 OK (Admin has full privileges)
    res_adm = client.get("/api/v1/auth/test/reviewer-access", headers={"Authorization": f"Bearer {admin_token}"})
    assert res_adm.status_code == 200

    # Employee -> 403 Forbidden
    res_emp = client.get("/api/v1/auth/test/reviewer-access", headers={"Authorization": f"Bearer {employee_token}"})
    assert res_emp.status_code == 403


def test_rbac_employee_authorization(client: TestClient, db_session: Session):
    """Verify EMPLOYEE role access and rejection of non-permitted roles."""
    employee = create_test_user_in_db(db_session, email="emp3@enterprise.com", username="emp3", role=UserRole.EMPLOYEE)
    reviewer = create_test_user_in_db(db_session, email="rev3@enterprise.com", username="rev3", role=UserRole.REVIEWER)

    employee_token = get_token_for_user(employee)
    reviewer_token = get_token_for_user(reviewer)

    # Employee -> 200 OK
    res_emp = client.get("/api/v1/auth/test/employee-access", headers={"Authorization": f"Bearer {employee_token}"})
    assert res_emp.status_code == 200

    # Reviewer -> 403 Forbidden
    res_rev = client.get("/api/v1/auth/test/employee-access", headers={"Authorization": f"Bearer {reviewer_token}"})
    assert res_rev.status_code == 403


def test_rbac_auditor_authorization(client: TestClient, db_session: Session):
    """Verify AUDITOR role access and rejection of non-permitted roles."""
    auditor = create_test_user_in_db(db_session, email="aud4@enterprise.com", username="aud4", role=UserRole.AUDITOR)
    employee = create_test_user_in_db(db_session, email="emp4@enterprise.com", username="emp4", role=UserRole.EMPLOYEE)

    auditor_token = get_token_for_user(auditor)
    employee_token = get_token_for_user(employee)

    # Auditor -> 200 OK
    res_aud = client.get("/api/v1/auth/test/auditor-access", headers={"Authorization": f"Bearer {auditor_token}"})
    assert res_aud.status_code == 200

    # Employee -> 403 Forbidden
    res_emp = client.get("/api/v1/auth/test/auditor-access", headers={"Authorization": f"Bearer {employee_token}"})
    assert res_emp.status_code == 403


def test_api_auth_alias_routing(client: TestClient, db_session: Session):
    """Verify that /api/auth alias endpoints route properly."""
    user = create_test_user_in_db(db_session, email="alias@enterprise.com", username="alias_user", password="Password123")
    
    # Login via /api/auth/login
    res_login = client.post("/api/auth/login", json={"username_or_email": "alias_user", "password": "Password123"})
    assert res_login.status_code == 200
    token = res_login.json()["access_token"]

    # Profile via /api/auth/me
    res_me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res_me.status_code == 200
    assert res_me.json()["username"] == "alias_user"


def test_logout_endpoint(client: TestClient, db_session: Session):
    """Verify logout endpoint creates audit entry."""
    user = create_test_user_in_db(db_session, email="logout@enterprise.com", username="logout_user")
    token = get_token_for_user(user)

    response = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["message"] == "Successfully logged out."

    # Verify audit log
    audit = db_session.query(AuditLog).filter_by(action="USER_LOGOUT", user_id=user.id).first()
    assert audit is not None


def test_admin_seed_and_idempotent_synchronization(monkeypatch, db_session: Session):
    """Verify that seed_initial_data safely creates and synchronizes admin credentials."""
    from app.database.init_db import seed_initial_data
    from app.core.security import verify_password

    # Configure initial seed environment
    monkeypatch.setenv("ADMIN_EMAIL", "seedadmin@enterprise.io")
    monkeypatch.setenv("ADMIN_USERNAME", "seedadmin")
    monkeypatch.setenv("ADMIN_PASSWORD", "InitialPass123!")

    # 1. First run seeds new administrator
    seed_initial_data(db_session)
    admin = db_session.query(User).filter_by(email="seedadmin@enterprise.io").first()
    assert admin is not None
    assert admin.username == "seedadmin"
    assert admin.role == UserRole.ADMIN
    assert admin.is_superuser is True
    assert admin.is_active is True
    assert verify_password("InitialPass123!", admin.hashed_password) is True

    # 2. Second run with same credentials is a safe idempotent no-op
    seed_initial_data(db_session)
    admin_after = db_session.query(User).filter_by(email="seedadmin@enterprise.io").first()
    assert admin_after.hashed_password == admin.hashed_password

    # 3. Third run with updated environment password synchronizes the hash
    monkeypatch.setenv("ADMIN_PASSWORD", "UpdatedPass123!")
    seed_initial_data(db_session)
    db_session.refresh(admin)
    assert verify_password("UpdatedPass123!", admin.hashed_password) is True
    assert verify_password("InitialPass123!", admin.hashed_password) is False

    # 4. Inactive admin is re-activated during bootstrap
    admin.is_active = False
    db_session.commit()
    seed_initial_data(db_session)
    db_session.refresh(admin)
    assert admin.is_active is True


def test_admin_login_with_username_and_email(client: TestClient, db_session: Session):
    """Verify administrator can log in using either username or email with documented credentials."""
    create_test_user_in_db(
        db_session,
        email="admin@enterprise.io",
        username="admin",
        password="AdminPass123!",
        role=UserRole.ADMIN,
        is_active=True,
        is_superuser=True,
    )

    # 1. Login with username "admin"
    res_username = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "admin", "password": "AdminPass123!"},
    )
    assert res_username.status_code == 200
    data_username = res_username.json()
    assert "access_token" in data_username
    assert data_username["token_type"] == "bearer"
    assert data_username["user"]["username"] == "admin"
    assert data_username["user"]["role"] == "ADMIN"
    assert data_username["user"]["is_superuser"] is True

    # 2. Login with email "admin@enterprise.io"
    res_email = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "admin@enterprise.io", "password": "AdminPass123!"},
    )
    assert res_email.status_code == 200
    data_email = res_email.json()
    assert "access_token" in data_email
    assert data_email["token_type"] == "bearer"
    assert data_email["user"]["email"] == "admin@enterprise.io"
    assert data_email["user"]["role"] == "ADMIN"

