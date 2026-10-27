import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.notification import Notification, NotificationType
from app.models.workflow import OutboxStatus, WorkflowOutboxItem

logger = logging.getLogger("enterprise_document_intelligence.workflow.outbox")


class WorkflowOutboxDispatcher:
    """
    Transactional outbox dispatcher delivering business notifications reliably.
    Guarantees idempotency via unique deduplication keys and provides exponential backoff
    with dead-letter queue routing for repeated failures.
    """

    @classmethod
    def enqueue(
        cls,
        db: Session,
        case_id: int,
        tenant_id: str,
        event_type: str,
        deduplication_key: str,
        payload: Dict[str, Any],
        recipient_role: Optional[str] = None,
        recipient_user_id: Optional[int] = None,
        max_retries: int = 3,
    ) -> WorkflowOutboxItem:
        """
        Enqueues an outbox message inside the caller's database transaction.
        If a message with deduplication_key already exists, returns the existing record (idempotent).
        """
        existing = db.execute(
            select(WorkflowOutboxItem).where(
                WorkflowOutboxItem.deduplication_key == deduplication_key
            )
        ).scalars().first()

        if existing:
            logger.info(
                f"Outbox message deduplicated: Key '{deduplication_key}' already enqueued (ID {existing.id})."
            )
            return existing

        outbox_item = WorkflowOutboxItem(
            case_id=case_id,
            tenant_id=tenant_id,
            event_type=event_type,
            recipient_role=recipient_role,
            recipient_user_id=recipient_user_id,
            deduplication_key=deduplication_key,
            payload=payload,
            status=OutboxStatus.PENDING,
            retry_count=0,
            max_retries=max_retries,
            created_at=datetime.now(timezone.utc),
        )
        db.add(outbox_item)
        return outbox_item

    @classmethod
    def dispatch_pending(
        cls,
        db: Session,
        batch_size: int = 50,
        simulated_failure: bool = False,
    ) -> Dict[str, int]:
        """
        Drains pending and eligible failed outbox items.
        Applies exponential backoff and routes repeatedly failing items to DEAD_LETTER.
        """
        now = datetime.now(timezone.utc)
        stmt = (
            select(WorkflowOutboxItem)
            .where(
                or_(
                    WorkflowOutboxItem.status == OutboxStatus.PENDING,
                    (
                        (WorkflowOutboxItem.status == OutboxStatus.FAILED)
                        & (WorkflowOutboxItem.retry_count < WorkflowOutboxItem.max_retries)
                        & (
                            (WorkflowOutboxItem.next_retry_at == None)
                            | (WorkflowOutboxItem.next_retry_at <= now)
                        )
                    ),
                )
            )
            .order_by(WorkflowOutboxItem.created_at.asc())
            .limit(batch_size)
        )
        items = db.execute(stmt).scalars().all()

        results = {"sent": 0, "retried": 0, "dead_letter": 0, "total": len(items)}

        for item in items:
            try:
                if simulated_failure:
                    raise ConnectionError("Simulated external notification channel network error.")

                # Deliver notification into platform notifications table if recipient is specified
                if item.recipient_user_id:
                    notif = Notification(
                        user_id=item.recipient_user_id,
                        type=NotificationType.DEADLINE_WARNING,
                        title=f"Workflow Alert: {item.event_type}",
                        message=item.payload.get("message", f"Workflow case {item.case_id} updated."),
                        read=False,
                        created_at=now,
                    )
                    db.add(notif)

                item.status = OutboxStatus.SENT
                item.sent_at = now
                item.last_error = None
                results["sent"] += 1

            except Exception as exc:
                item.retry_count += 1
                item.last_error = str(exc)
                if item.retry_count >= item.max_retries:
                    item.status = OutboxStatus.DEAD_LETTER
                    logger.error(
                        f"Outbox item {item.id} (key: {item.deduplication_key}) moved to DEAD_LETTER "
                        f"after {item.retry_count} retries: {exc}"
                    )
                    results["dead_letter"] += 1
                else:
                    item.status = OutboxStatus.FAILED
                    backoff_sec = 2 ** item.retry_count * 10
                    item.next_retry_at = now + timedelta(seconds=backoff_sec)
                    logger.warning(
                        f"Outbox item {item.id} delivery attempt {item.retry_count} failed, "
                        f"scheduled retry in {backoff_sec}s: {exc}"
                    )
                    results["retried"] += 1

        db.commit()
        return results
