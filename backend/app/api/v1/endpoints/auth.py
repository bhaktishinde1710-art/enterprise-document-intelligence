from datetime import datetime, timezone
import json
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, require_roles
from app.core.config import settings
from app.core.security import verify_password, get_password_hash, create_access_token
from app.models.user import User, UserRole
from app.models.audit import AuditLog
from app.services.audit import audit_service, AuditEvent
from app.schemas.user import UserCreate, UserResponse, LoginRequest, Token
from app.schemas.common import MessageResponse

router = APIRouter()


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new enterprise user",
)
def register(
    user_in: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
) -> UserResponse:
    """
    Registers a new user in the platform after checking email/username uniqueness
    and validating password strength requirements.
    """
    # Check duplicate email
    if db.query(User).filter(User.email == user_in.email.lower()).first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A user with this email address already exists.",
        )

    # Check duplicate username
    if db.query(User).filter(User.username == user_in.username).first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A user with this username already exists.",
        )

    # Create user with bcrypt password hash
    user = User(
        email=user_in.email.lower(),
        username=user_in.username,
        hashed_password=get_password_hash(user_in.password),
        full_name=user_in.full_name,
        role=user_in.role,
        is_active=user_in.is_active,
        is_superuser=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Audit log
    audit_service.log_event(
        db=db,
        action=AuditEvent.USER_REGISTRATION,
        resource_type="USER",
        resource_id=str(user.id),
        actor=user,
        outcome="SUCCESS",
        details={"email": user.email, "role": user.role.value},
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )

    return user


@router.post(
    "/login",
    response_model=Token,
    status_code=status.HTTP_200_OK,
    summary="Authenticate and receive JWT access token",
)
def login(
    login_data: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> Token:
    """
    Validates user credentials (by email or username) and issues a signed JWT access token.
    """
    identifier = login_data.username_or_email.strip().lower()

    # Search by email or username
    user = (
        db.query(User)
        .filter(or_(User.email == identifier, User.username == login_data.username_or_email.strip()))
        .first()
    )

    if not user or not verify_password(login_data.password, user.hashed_password):
        audit_service.log_event(
            db=db,
            action=AuditEvent.USER_LOGIN_FAILED,
            resource_type="USER",
            resource_id=str(user.id) if user else None,
            actor=user if user else identifier,
            outcome="FAILURE",
            details={"identifier": identifier, "reason": "Invalid credentials"},
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username/email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        audit_service.log_event(
            db=db,
            action=AuditEvent.USER_LOGIN_FAILED,
            resource_type="USER",
            resource_id=str(user.id),
            actor=user,
            outcome="DENIED",
            details={"email": user.email, "reason": "Account deactivated"},
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Please contact an administrator.",
        )

    # Claims payload
    claims = {
        "email": user.email,
        "username": user.username,
        "role": user.role.value,
        "is_superuser": user.is_superuser,
    }
    access_token = create_access_token(subject=user.id, claims=claims)
    expires_in_seconds = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60

    # Audit log
    audit_service.log_event(
        db=db,
        action=AuditEvent.USER_LOGIN,
        resource_type="USER",
        resource_id=str(user.id),
        actor=user,
        outcome="SUCCESS",
        details={"email": user.email, "role": user.role.value},
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )

    return Token(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in_seconds,
        user=UserResponse.model_validate(user),
    )


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve current authenticated user profile",
)
def get_current_user_profile(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """Returns the details and role of the currently authenticated user."""
    return current_user


@router.post(
    "/logout",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Acknowledge user logout",
)
def logout(
    current_user: User = Depends(get_current_user),
    request: Request = None,
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Logs the logout event for audit trail."""
    audit_service.log_event(
        db=db,
        action=AuditEvent.USER_LOGOUT,
        resource_type="USER",
        resource_id=str(current_user.id),
        actor=current_user,
        outcome="SUCCESS",
        ip_address=request.client.host if request and request.client else None,
        user_agent=request.headers.get("user-agent") if request else None,
    )
    return MessageResponse(message="Successfully logged out.")


# ============================================================
# Role-Based Access Control (RBAC) Demonstration Endpoints
# ============================================================

@router.get(
    "/test/admin-only",
    response_model=MessageResponse,
    summary="RBAC Test: Admin-only access",
)
def test_admin_access(
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> MessageResponse:
    return MessageResponse(
        message=f"Access granted for ADMIN user '{current_user.username}'.",
        details={"role": current_user.role.value},
    )


@router.get(
    "/test/reviewer-access",
    response_model=MessageResponse,
    summary="RBAC Test: Reviewer and Admin access",
)
def test_reviewer_access(
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
) -> MessageResponse:
    return MessageResponse(
        message=f"Access granted for REVIEWER user '{current_user.username}'.",
        details={"role": current_user.role.value},
    )


@router.get(
    "/test/employee-access",
    response_model=MessageResponse,
    summary="RBAC Test: Employee and Admin access",
)
def test_employee_access(
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.EMPLOYEE)),
) -> MessageResponse:
    return MessageResponse(
        message=f"Access granted for EMPLOYEE user '{current_user.username}'.",
        details={"role": current_user.role.value},
    )


@router.get(
    "/test/auditor-access",
    response_model=MessageResponse,
    summary="RBAC Test: Auditor and Admin access",
)
def test_auditor_access(
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.AUDITOR)),
) -> MessageResponse:
    return MessageResponse(
        message=f"Access granted for AUDITOR user '{current_user.username}'.",
        details={"role": current_user.role.value},
    )
