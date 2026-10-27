from typing import Optional
from fastapi import APIRouter, Depends, Query, Path, status, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, desc

from app.database.session import get_db
from app.api.deps import require_permissions, get_current_active_user
from app.core.rbac import Permission
from app.models.user import User, UserRole
from app.models.document import Document
from app.models.notification import Notification, NotificationType
from app.schemas.notification import (
    NotificationResponse,
    NotificationListResponse,
    UnreadCountResponse,
)

router = APIRouter()


@router.get(
    "",
    response_model=NotificationListResponse,
    summary="List Notifications",
    description="Retrieves in-app notifications with read-state filters and role-based document scoping.",
)
def list_notifications(
    is_read: Optional[bool] = Query(None, description="Filter by read/unread state"),
    notification_type: Optional[str] = Query(None, description="Filter by notification type"),
    page: int = Query(1, ge=1, description="Page number starting at 1"),
    page_size: int = Query(20, ge=1, le=100, description="Page size"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.NOTIFICATION_VIEW)),
):
    query = db.query(Notification).outerjoin(Document, Notification.reference_document_id == Document.id)

    # Role Scoping
    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        query = query.filter(
            or_(
                Notification.user_id == current_user.id,
                and_(Notification.user_id.is_(None), Document.uploader_id == current_user.id),
            )
        )

    if is_read is not None:
        query = query.filter(Notification.is_read == is_read)

    if notification_type:
        query = query.filter(Notification.notification_type == notification_type.upper())

    total = query.count()

    # Calculate unread count specifically for this user
    unread_q = db.query(Notification).outerjoin(Document, Notification.reference_document_id == Document.id)
    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        unread_q = unread_q.filter(
            or_(
                Notification.user_id == current_user.id,
                and_(Notification.user_id.is_(None), Document.uploader_id == current_user.id),
            )
        )
    unread_count = unread_q.filter(Notification.is_read == False).count()

    # Order by newest first
    offset = (page - 1) * page_size
    items = (
        query.order_by(desc(Notification.created_at))
        .offset(offset)
        .limit(page_size)
        .all()
    )

    response_items = []
    for item in items:
        resp = NotificationResponse.model_validate(item)
        if item.document:
            resp.document_title = item.document.original_filename
        response_items.append(resp)

    return NotificationListResponse(
        total=total,
        unread_count=unread_count,
        items=response_items,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/unread-count",
    response_model=UnreadCountResponse,
    summary="Get Unread Notification Count",
    description="Returns count of unread notifications for navbar badges and alerts.",
)
def get_unread_count(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.NOTIFICATION_VIEW)),
):
    unread_q = db.query(Notification).outerjoin(Document, Notification.reference_document_id == Document.id)
    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        unread_q = unread_q.filter(
            or_(
                Notification.user_id == current_user.id,
                and_(Notification.user_id.is_(None), Document.uploader_id == current_user.id),
            )
        )
    count = unread_q.filter(Notification.is_read == False).count()
    return UnreadCountResponse(unread_count=count)


@router.patch(
    "/{id}/read",
    response_model=NotificationResponse,
    summary="Mark Notification as Read",
    description="Marks a specific notification as read.",
)
def mark_notification_as_read(
    id: int = Path(..., description="Notification ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.NOTIFICATION_VIEW)),
):
    notif = db.query(Notification).filter(Notification.id == id).first()
    if not notif:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Notification with ID {id} not found",
        )

    # Role permission check: Employee can only modify their own notification
    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        if notif.user_id and notif.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Cannot modify notifications addressed to other users",
            )

    notif.is_read = True
    db.commit()
    db.refresh(notif)

    resp = NotificationResponse.model_validate(notif)
    if notif.document:
        resp.document_title = notif.document.original_filename
    return resp


@router.post(
    "/mark-all-read",
    response_model=UnreadCountResponse,
    summary="Mark All Notifications as Read",
    description="Marks all accessible unread notifications as read for current user.",
)
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.NOTIFICATION_VIEW)),
):
    query = db.query(Notification).filter(Notification.is_read == False)

    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        query = query.filter(
            or_(
                Notification.user_id == current_user.id,
                and_(Notification.user_id.is_(None), Notification.reference_document_id.in_(
                    db.query(Document.id).filter(Document.uploader_id == current_user.id)
                )),
            )
        )

    query.update({"is_read": True}, synchronize_session=False)
    db.commit()

    return UnreadCountResponse(unread_count=0)


@router.get(
    "/{id}",
    response_model=NotificationResponse,
    summary="Get Notification Detail",
    description="Retrieves a single notification record.",
)
def get_notification(
    id: int = Path(..., description="Notification ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.NOTIFICATION_VIEW)),
):
    notif = db.query(Notification).filter(Notification.id == id).first()
    if not notif:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Notification with ID {id} not found",
        )

    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        if notif.user_id and notif.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Cannot view notifications belonging to other users",
            )

    resp = NotificationResponse.model_validate(notif)
    if notif.document:
        resp.document_title = notif.document.original_filename
    return resp
