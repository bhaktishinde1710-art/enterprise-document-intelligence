import logging
from datetime import datetime, date, timezone, timedelta
from typing import List, Dict, Any, Optional, Tuple

from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, desc

from app.core.config import settings
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.invoice import InvoiceDetails
from app.models.contract import ContractDetails
from app.models.form import FormDetails
from app.models.review import ReviewCorrection, ReviewQueue, ReviewStatus
from app.models.notification import Notification, NotificationType
from app.models.user import User, UserRole
from app.schemas.notification import (
    DeadlineItem,
    DeadlineStatus,
    DeadlineType,
    DeadlineListResponse,
    DeadlineSummaryResponse,
)
from app.services.email.backend import email_service

logger = logging.getLogger("enterprise_document_intelligence.deadlines")


def parse_date_safely(val: Any) -> Optional[date]:
    """Safely converts string or date object into datetime.date."""
    if val is None:
        return None
    if isinstance(val, date):
        return val
    if isinstance(val, str):
        val_clean = val.strip()
        if not val_clean:
            return None
        # ISO format YYYY-MM-DD
        try:
            return date.fromisoformat(val_clean[:10])
        except Exception:
            pass
        # Common formats: DD-MM-YYYY, MM/DD/YYYY, etc.
        for fmt in ("%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%d %b %Y"):
            try:
                return datetime.strptime(val_clean, fmt).date()
            except Exception:
                continue
    return None


class DeadlineService:
    """
    Central deadline management engine unifying extraction dates from invoices,
    contracts, forms, and human review corrections.
    """

    def __init__(self, reminder_intervals: Optional[List[int]] = None):
        self.reminder_intervals = reminder_intervals or list(settings.DEFAULT_REMINDER_DAYS)

    def extract_deadlines(
        self,
        db: Session,
        current_user: User,
        status_filter: Optional[str] = None,
        document_type_filter: Optional[str] = None,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> DeadlineListResponse:
        """
        Extracts and evaluates all deadlines accessible by current_user.
        Applies role-based scoping, human corrections, and status determination.
        """
        today = date.today()

        # 1. Base documents query with left outer joins
        doc_query = (
            db.query(Document, InvoiceDetails, ContractDetails, FormDetails)
            .outerjoin(InvoiceDetails, Document.id == InvoiceDetails.document_id)
            .outerjoin(ContractDetails, Document.id == ContractDetails.document_id)
            .outerjoin(FormDetails, Document.id == FormDetails.document_id)
        )

        # 2. Strict Role Scoping: EMPLOYEE users see only their uploaded documents
        if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
            doc_query = doc_query.filter(Document.uploader_id == current_user.id)

        rows = doc_query.all()

        # Cache human corrections to override extracted dates with verified values
        corrections_by_doc: Dict[int, Dict[str, str]] = {}
        correction_rows = (
            db.query(ReviewCorrection)
            .order_by(desc(ReviewCorrection.created_at))
            .all()
        )
        for corr in correction_rows:
            if corr.document_id not in corrections_by_doc:
                corrections_by_doc[corr.document_id] = {}
            if corr.field_name not in corrections_by_doc[corr.document_id]:
                corrections_by_doc[corr.document_id][corr.field_name] = corr.corrected_value

        all_deadlines: List[DeadlineItem] = []

        for doc, inv, con, form in rows:
            doc_corrections = corrections_by_doc.get(doc.id, {})

            # -------------------------------------------------------------
            # A. INVOICES: Due Date
            # -------------------------------------------------------------
            if inv:
                raw_due = doc_corrections.get("due_date", inv.due_date)
                parsed_due = parse_date_safely(raw_due)
                conf_val = getattr(inv, "overall_confidence", None)
                conf = float(conf_val) if conf_val is not None else (float(doc.ocr_confidence) if doc.ocr_confidence is not None else 0.85)

                if parsed_due is None or conf < 0.70:
                    status = DeadlineStatus.UNCERTAIN
                    days_rem = None
                    is_overdue = False
                    is_unc = True
                else:
                    days_rem = (parsed_due - today).days
                    is_unc = False
                    if doc.status == DocumentStatus.APPROVED:
                        status = DeadlineStatus.COMPLETED
                        is_overdue = False
                    elif days_rem < 0:
                        status = DeadlineStatus.OVERDUE
                        is_overdue = True
                    else:
                        status = DeadlineStatus.UPCOMING
                        is_overdue = False

                all_deadlines.append(
                    DeadlineItem(
                        id=f"dl_inv_{doc.id}",
                        document_id=doc.id,
                        document_code=doc.document_id,
                        document_title=doc.original_filename,
                        document_type="invoice",
                        deadline_type=DeadlineType.INVOICE_DUE,
                        target_entity=inv.vendor_name or "Unknown Vendor",
                        deadline_date=parsed_due,
                        days_remaining=days_rem,
                        status=status,
                        confidence=conf,
                        is_overdue=is_overdue,
                        is_uncertain=is_unc,
                        amount=float(inv.total_amount) if inv.total_amount is not None else None,
                        currency=inv.currency,
                        link_url=f"/documents/{doc.document_id}",
                        is_completed=(status == DeadlineStatus.COMPLETED),
                        details={"invoice_number": inv.invoice_number, "subtotal": float(inv.subtotal) if inv.subtotal else None},
                    )
                )

            # -------------------------------------------------------------
            # B. CONTRACTS: Expiration, Renewal, Notice Period
            # -------------------------------------------------------------
            if con:
                conf_val = getattr(con, "overall_confidence", None)
                conf = float(conf_val) if conf_val is not None else (float(doc.ocr_confidence) if doc.ocr_confidence is not None else 0.85)
                parties_display = con.contract_title or con.parties or "Commercial Contract"

                # 1. Expiration Date
                raw_exp = doc_corrections.get("expiration_date", con.expiration_date)
                parsed_exp = parse_date_safely(raw_exp)

                if parsed_exp is None or conf < 0.70:
                    status = DeadlineStatus.UNCERTAIN
                    days_rem = None
                    is_overdue = False
                    is_unc = True
                else:
                    days_rem = (parsed_exp - today).days
                    is_unc = False
                    if doc.status == DocumentStatus.APPROVED:
                        status = DeadlineStatus.COMPLETED
                        is_overdue = False
                    elif days_rem < 0:
                        status = DeadlineStatus.OVERDUE
                        is_overdue = True
                    else:
                        status = DeadlineStatus.UPCOMING
                        is_overdue = False

                all_deadlines.append(
                    DeadlineItem(
                        id=f"dl_con_exp_{doc.id}",
                        document_id=doc.id,
                        document_code=doc.document_id,
                        document_title=doc.original_filename,
                        document_type="contract",
                        deadline_type=DeadlineType.CONTRACT_EXPIRATION,
                        target_entity=parties_display,
                        deadline_date=parsed_exp,
                        days_remaining=days_rem,
                        status=status,
                        confidence=conf,
                        is_overdue=is_overdue,
                        is_uncertain=is_unc,
                        amount=float(con.contract_value) if con.contract_value is not None else None,
                        currency=con.currency,
                        link_url=f"/documents/{doc.document_id}",
                        is_completed=(status == DeadlineStatus.COMPLETED),
                        details={"contract_type": con.contract_type, "contract_number": con.contract_number},
                    )
                )

                # 2. Renewal Date (if configured)
                raw_renew = doc_corrections.get("renewal_date", con.renewal_date)
                parsed_renew = parse_date_safely(raw_renew)
                if parsed_renew:
                    renew_days = (parsed_renew - today).days
                    renew_status = (
                        DeadlineStatus.COMPLETED if doc.status == DocumentStatus.APPROVED
                        else (DeadlineStatus.OVERDUE if renew_days < 0 else DeadlineStatus.UPCOMING)
                    )
                    all_deadlines.append(
                        DeadlineItem(
                            id=f"dl_con_ren_{doc.id}",
                            document_id=doc.id,
                            document_code=doc.document_id,
                            document_title=doc.original_filename,
                            document_type="contract",
                            deadline_type=DeadlineType.CONTRACT_RENEWAL,
                            target_entity=parties_display,
                            deadline_date=parsed_renew,
                            days_remaining=renew_days,
                            status=renew_status,
                            confidence=conf,
                            is_overdue=(renew_days < 0),
                            is_uncertain=False,
                            amount=float(con.contract_value) if con.contract_value is not None else None,
                            currency=con.currency,
                            link_url=f"/documents/{doc.document_id}",
                            is_completed=(renew_status == DeadlineStatus.COMPLETED),
                        )
                    )

                # 3. Notice Period Deadline (e.g. Expiration minus notice_period_days)
                if parsed_exp and con.notice_period_days and con.notice_period_days > 0:
                    notice_date = parsed_exp - timedelta(days=con.notice_period_days)
                    notice_days = (notice_date - today).days
                    notice_status = (
                        DeadlineStatus.COMPLETED if doc.status == DocumentStatus.APPROVED
                        else (DeadlineStatus.OVERDUE if notice_days < 0 else DeadlineStatus.UPCOMING)
                    )
                    all_deadlines.append(
                        DeadlineItem(
                            id=f"dl_con_not_{doc.id}",
                            document_id=doc.id,
                            document_code=doc.document_id,
                            document_title=doc.original_filename,
                            document_type="contract",
                            deadline_type=DeadlineType.CONTRACT_NOTICE_PERIOD,
                            target_entity=parties_display,
                            deadline_date=notice_date,
                            days_remaining=notice_days,
                            status=notice_status,
                            confidence=conf,
                            is_overdue=(notice_days < 0),
                            is_uncertain=False,
                            notice_period_days=con.notice_period_days,
                            link_url=f"/documents/{doc.document_id}",
                            is_completed=(notice_status == DeadlineStatus.COMPLETED),
                            details={"notice_period": con.notice_period},
                        )
                    )

            # -------------------------------------------------------------
            # C. FORMS: Submission Deadline
            # -------------------------------------------------------------
            if form:
                conf_val = getattr(form, "overall_confidence", None)
                conf = float(conf_val) if conf_val is not None else (float(doc.ocr_confidence) if doc.ocr_confidence is not None else 0.85)
                entity_display = form.organization_name or form.person_name or form.form_name or "Form Submission"
                raw_dead = doc_corrections.get("submission_deadline", form.submission_deadline)
                parsed_dead = parse_date_safely(raw_dead)

                if parsed_dead is None:
                    # Missing submission deadline is tracked as UNCERTAIN
                    status = DeadlineStatus.UNCERTAIN
                    days_rem = None
                    is_overdue = False
                    is_unc = True
                else:
                    days_rem = (parsed_dead - today).days
                    is_unc = False
                    if doc.status == DocumentStatus.APPROVED:
                        status = DeadlineStatus.COMPLETED
                        is_overdue = False
                    elif days_rem < 0:
                        status = DeadlineStatus.OVERDUE
                        is_overdue = True
                    else:
                        status = DeadlineStatus.UPCOMING
                        is_overdue = False

                all_deadlines.append(
                    DeadlineItem(
                        id=f"dl_form_{doc.id}",
                        document_id=doc.id,
                        document_code=doc.document_id,
                        document_title=doc.original_filename,
                        document_type="form",
                        deadline_type=DeadlineType.FORM_SUBMISSION,
                        target_entity=entity_display,
                        deadline_date=parsed_dead,
                        days_remaining=days_rem,
                        status=status,
                        confidence=conf,
                        is_overdue=is_overdue,
                        is_uncertain=is_unc,
                        link_url=f"/documents/{doc.document_id}",
                        is_completed=(status == DeadlineStatus.COMPLETED),
                        details={"form_name": form.form_name, "form_type": form.form_type},
                    )
                )

        # 3. Apply Filters
        filtered = all_deadlines

        if status_filter and status_filter.upper() != "ALL":
            s_val = status_filter.upper()
            filtered = [d for d in filtered if d.status.value == s_val]

        if document_type_filter and document_type_filter.lower() != "all":
            dt_val = document_type_filter.lower()
            filtered = [d for d in filtered if d.document_type == dt_val]

        if date_from:
            filtered = [d for d in filtered if d.deadline_date and d.deadline_date >= date_from]

        if date_to:
            filtered = [d for d in filtered if d.deadline_date and d.deadline_date <= date_to]

        # 4. Sorting: OVERDUE first (most urgent), then UPCOMING by earliest date, then UNCERTAIN / COMPLETED
        def sort_key(item: DeadlineItem):
            if item.status == DeadlineStatus.OVERDUE:
                return (0, item.days_remaining if item.days_remaining is not None else 0)
            if item.status == DeadlineStatus.UPCOMING:
                return (1, item.days_remaining if item.days_remaining is not None else 9999)
            if item.status == DeadlineStatus.UNCERTAIN:
                return (2, 9999)
            return (3, item.days_remaining if item.days_remaining is not None else 9999)

        filtered.sort(key=sort_key)

        # 5. Counts
        total = len(filtered)
        overdue_cnt = sum(1 for d in filtered if d.status == DeadlineStatus.OVERDUE)
        upcoming_cnt = sum(1 for d in filtered if d.status == DeadlineStatus.UPCOMING)
        completed_cnt = sum(1 for d in filtered if d.status == DeadlineStatus.COMPLETED)
        uncertain_cnt = sum(1 for d in filtered if d.status == DeadlineStatus.UNCERTAIN)

        # 6. Pagination
        start = (page - 1) * page_size
        end = start + page_size
        paginated_items = filtered[start:end]

        return DeadlineListResponse(
            total=total,
            overdue_count=overdue_cnt,
            upcoming_count=upcoming_cnt,
            completed_count=completed_cnt,
            uncertain_count=uncertain_cnt,
            items=paginated_items,
            page=page,
            page_size=page_size,
        )

    def check_and_dispatch_reminders(
        self,
        db: Session,
        admin_or_system_user: Optional[User] = None,
    ) -> Dict[str, Any]:
        """
        Executes a deadline verification sweep:
        - Evaluates confirmed deadlines for invoice due dates, contract expiration, and form deadlines.
        - Checks configured intervals (e.g., [30, 15, 7, 1] days, day-of 0, and overdue).
        - Enforces strict DUPLICATE PREVENTION: skips if notification for the document,
          event type, and reminder interval was already generated.
        - Dispatches in-app notifications and email alerts if enabled.
        """
        today = date.today()
        # Retrieve system/admin user context for unconstrained enterprise scan
        if not admin_or_system_user:
            admin_or_system_user = (
                db.query(User).filter(User.role == UserRole.ADMIN).first()
                or db.query(User).first()
            )

        if not admin_or_system_user:
            logger.warning("No user found in database. Cannot execute deadline check.")
            return {"generated_count": 0, "duplicate_prevented_count": 0}

        # Run extraction sweep across all enterprise documents
        deadlines_resp = self.extract_deadlines(
            db=db,
            current_user=admin_or_system_user,
            page_size=10000,
        )

        generated_notifications: List[Notification] = []
        duplicate_prevented_count = 0

        for item in deadlines_resp.items:
            # Skip uncertain or already completed deadlines
            if item.status in (DeadlineStatus.UNCERTAIN, DeadlineStatus.COMPLETED):
                continue

            if item.deadline_date is None or item.days_remaining is None:
                continue

            days_rem = item.days_remaining
            doc_id = item.document_id

            # Determine appropriate NotificationType & Title
            if item.deadline_type == DeadlineType.INVOICE_DUE:
                if days_rem < 0:
                    notif_type = NotificationType.INVOICE_OVERDUE
                    title = f"Invoice Overdue ({abs(days_rem)} days)"
                else:
                    notif_type = NotificationType.INVOICE_DUE_REMINDER
                    title = f"Invoice Payment Due ({days_rem} days)"
            elif item.deadline_type == DeadlineType.CONTRACT_EXPIRATION:
                if days_rem < 0:
                    notif_type = NotificationType.CONTRACT_EXPIRATION
                    title = f"Contract Expired ({abs(days_rem)} days ago)"
                else:
                    notif_type = NotificationType.CONTRACT_EXPIRATION_REMINDER
                    title = f"Contract Expiration Approaching ({days_rem} days)"
            elif item.deadline_type == DeadlineType.CONTRACT_RENEWAL:
                notif_type = NotificationType.CONTRACT_RENEWAL
                title = f"Contract Renewal Deadline ({days_rem} days)"
            elif item.deadline_type == DeadlineType.CONTRACT_NOTICE_PERIOD:
                notif_type = NotificationType.CONTRACT_NOTICE_PERIOD
                title = f"Contract Notice Period Deadline ({days_rem} days)"
            elif item.deadline_type == DeadlineType.FORM_SUBMISSION:
                if days_rem < 0:
                    notif_type = NotificationType.DEADLINE_OVERDUE
                    title = f"Form Submission Overdue ({abs(days_rem)} days)"
                else:
                    notif_type = NotificationType.FORM_DEADLINE_REMINDER
                    title = f"Form Submission Deadline ({days_rem} days)"
            else:
                notif_type = NotificationType.DEADLINE_REMINDER
                title = f"Deadline Reminder ({days_rem} days)"

            # Check if this days_remaining matches a configured interval or boundary
            should_notify = False
            trigger_interval = days_rem

            if days_rem in self.reminder_intervals:
                should_notify = True
                trigger_interval = days_rem
            elif days_rem == 0:
                should_notify = True
                trigger_interval = 0
            elif days_rem < 0:
                # Overdue: trigger overdue notification once (using trigger_days_remaining = -1)
                should_notify = True
                trigger_interval = -1

            if not should_notify:
                continue

            # -------------------------------------------------------------
            # STRICT DUPLICATE PREVENTION (Requirement 4)
            # -------------------------------------------------------------
            existing_notif = (
                db.query(Notification)
                .filter(
                    Notification.reference_document_id == doc_id,
                    Notification.notification_type == notif_type,
                    Notification.trigger_days_remaining == trigger_interval,
                )
                .first()
            )

            if existing_notif:
                duplicate_prevented_count += 1
                continue

            # Retrieve Document record for uploader and email info
            doc_rec = db.query(Document).filter(Document.id == doc_id).first()
            if not doc_rec:
                continue

            # Build detailed message
            if days_rem < 0:
                msg = (
                    f"Action required: Document '{doc_rec.original_filename}' with entity "
                    f"'{item.target_entity}' is overdue since {item.deadline_date.isoformat()}."
                )
            elif days_rem == 0:
                msg = (
                    f"Urgent: Document '{doc_rec.original_filename}' with entity "
                    f"'{item.target_entity}' deadline is due TODAY ({item.deadline_date.isoformat()})."
                )
            else:
                msg = (
                    f"Reminder: Document '{doc_rec.original_filename}' with entity "
                    f"'{item.target_entity}' has an upcoming deadline on {item.deadline_date.isoformat()} "
                    f"({days_rem} days remaining)."
                )

            new_notif = Notification(
                user_id=doc_rec.uploader_id,  # Target specific uploader or global if None
                title=title,
                message=msg,
                notification_type=notif_type,
                reference_document_id=doc_id,
                trigger_days_remaining=trigger_interval,
                is_read=False,
                channel="IN_APP",
                link_url=f"/documents/{doc_rec.document_id}",
            )
            db.add(new_notif)
            generated_notifications.append(new_notif)

            # Optional email dispatch (Requirement 8)
            if settings.ENABLE_EMAIL_ALERTS and doc_rec.uploader and doc_rec.uploader.email:
                email_service.send_deadline_alert(
                    to_email=doc_rec.uploader.email,
                    title=title,
                    document_title=doc_rec.original_filename,
                    deadline_date=item.deadline_date.isoformat(),
                    days_remaining=days_rem,
                    document_url=f"{settings.FRONTEND_URL}/documents/{doc_rec.document_id}",
                )

        if generated_notifications:
            db.commit()

        logger.info(
            f"Deadline check completed: generated {len(generated_notifications)} notifications, "
            f"prevented {duplicate_prevented_count} duplicates."
        )

        return {
            "generated_count": len(generated_notifications),
            "duplicate_prevented_count": duplicate_prevented_count,
            "scan_timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def mark_deadline_completed(
        self,
        db: Session,
        document_id: str,
        current_user: User,
    ) -> bool:
        """
        Marks an item's deadline as acknowledged / completed by approving or clearing
        active reminder flags.
        """
        doc = db.query(Document).filter(
            or_(Document.document_id == document_id, Document.id == int(document_id) if document_id.isdigit() else False)
        ).first()
        if not doc:
            return False

        # Role verification: Employees can only complete their own document deadlines
        if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
            if doc.uploader_id != current_user.id:
                return False

        # Update underlying models
        if doc.invoice_details:
            doc.invoice_details.is_overdue = False
        if doc.contract_details:
            doc.contract_details.is_expired = False
        doc.status = DocumentStatus.APPROVED

        # Mark all related notifications as read
        db.query(Notification).filter(
            Notification.reference_document_id == doc.id
        ).update({"is_read": True})

        from app.services.audit import audit_service, AuditEvent
        audit_service.log_event(
            db=db,
            action=AuditEvent.DEADLINE_COMPLETED,
            resource_type="document",
            resource_id=doc.document_id,
            actor=current_user,
            outcome="SUCCESS",
            details={"document_id": doc.document_id, "status": "APPROVED"},
            commit=False,
        )

        db.commit()
        return True

    def get_deadlines_summary(
        self,
        db: Session,
        current_user: User,
    ) -> DeadlineSummaryResponse:
        """
        Calculates high-level deadline status distributions and scheduler health.
        """
        today = date.today()
        deadlines_resp = self.extract_deadlines(
            db=db,
            current_user=current_user,
            page_size=10000,
        )

        upcoming_7 = 0
        upcoming_30 = 0

        for item in deadlines_resp.items:
            if item.status == DeadlineStatus.UPCOMING and item.days_remaining is not None:
                if item.days_remaining <= 7:
                    upcoming_7 += 1
                if item.days_remaining <= 30:
                    upcoming_30 += 1

        from app.services.deadline.scheduler import deadline_scheduler

        return DeadlineSummaryResponse(
            total=deadlines_resp.total,
            overdue_count=deadlines_resp.overdue_count,
            upcoming_count=deadlines_resp.upcoming_count,
            upcoming_7_days=upcoming_7,
            upcoming_30_days=upcoming_30,
            completed_count=deadlines_resp.completed_count,
            uncertain_count=deadlines_resp.uncertain_count,
            scheduler_running=deadline_scheduler.is_running(),
            last_scheduler_run=deadline_scheduler.last_run_at,
        )


# Global singleton instance
deadline_service = DeadlineService()
