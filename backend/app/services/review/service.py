import json
import re
from datetime import datetime, date, timezone
from decimal import Decimal
from typing import List, Optional, Tuple, Any, Dict, Union
from sqlalchemy import or_, and_, func, desc
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app.core.config import settings
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.user import User, UserRole
from app.models.classification import Classification
from app.models.extraction import ExtractedField
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.contract import ContractDetails, ContractClause
from app.models.form import FormDetails, FormField
from app.models.validation import ValidationRun, ValidationResult
from app.models.review import (
    ReviewQueue,
    ReviewCorrection,
    ReviewHistory,
    ReviewStatus,
    ReviewPriority,
    ReviewActionType,
)
from app.models.audit import AuditLog
from app.schemas.review import (
    ReviewQueueItemResponse,
    ReviewQueueListResponse,
    ReviewQueueStatsResponse,
    ReviewCorrectionCreate,
    ReviewCorrectionResponse,
    ReviewHistoryItemResponse,
    ReviewDetailResponse,
    ReviewAssignRequest,
    ReviewCommentRequest,
    ReviewApproveRequest,
    ReviewRejectRequest,
)


class ReviewQueueService:
    """
    Central orchestration service for the Human-in-the-Loop Review Queue.
    Handles evaluation, queueing, assignment, field corrections, resolution rule enforcement,
    and audit logging across Invoices, Contracts, and Forms.
    """

    @staticmethod
    def evaluate_and_enqueue_document(
        db: Session,
        document_id: Union[int, str],
        reason: Optional[str] = None,
        priority: Optional[ReviewPriority] = None,
        trigger_type: Optional[str] = None,
    ) -> Optional[ReviewQueue]:
        """
        Evaluates a document against confidence thresholds, validation results, missing fields,
        and poor OCR quality. Automatically routes to ReviewQueue if intervention is warranted.
        Prevents duplicate active items for the same issue.
        """
        if isinstance(document_id, str):
            doc = db.query(Document).filter(Document.document_id == document_id).first()
        else:
            doc = db.query(Document).filter(Document.id == document_id).first()

        if not doc:
            return None

        reasons: List[str] = []
        computed_priority = priority
        computed_trigger = trigger_type

        # 1. Evaluate OCR Quality
        if doc.ocr_confidence is not None and doc.ocr_confidence < 0.65:
            reasons.append(f"Degraded OCR confidence ({round(doc.ocr_confidence * 100, 1)}% < 65.0%)")
            computed_priority = computed_priority or ReviewPriority.MEDIUM
            computed_trigger = computed_trigger or "POOR_OCR_QUALITY"

        # 2. Evaluate Document Classification
        cls = db.query(Classification).filter(Classification.document_id == doc.id).first()
        if cls and cls.confidence < settings.CLASSIFICATION_CONFIDENCE_THRESHOLD:
            reasons.append(f"Low classification confidence ({round(cls.confidence * 100, 1)}% < 70.0%)")
            computed_priority = computed_priority or ReviewPriority.MEDIUM
            computed_trigger = computed_trigger or "LOW_CLASSIFICATION_CONFIDENCE"

        # 3. Evaluate Domain Extraction Completeness & Confidence
        doc_type_val = cls.predicted_type.value.lower() if cls else "unknown"

        # 3a. Invoices
        inv = db.query(InvoiceDetails).filter(InvoiceDetails.document_id == doc.id).first()
        if inv:
            doc_type_val = "invoice"
            missing_inv_fields = []
            if not inv.invoice_number:
                missing_inv_fields.append("invoice_number")
            if not inv.vendor_name:
                missing_inv_fields.append("vendor_name")
            if not inv.invoice_date:
                missing_inv_fields.append("invoice_date")
            if inv.total_amount is None:
                missing_inv_fields.append("total_amount")

            if missing_inv_fields:
                reasons.append(f"Missing required invoice field(s): {', '.join(missing_inv_fields)}")
                computed_priority = ReviewPriority.HIGH
                computed_trigger = computed_trigger or "MISSING_REQUIRED_FIELDS"

            # Check average extraction field confidence
            fields = db.query(ExtractedField).filter(ExtractedField.document_id == doc.id).all()
            if fields:
                avg_conf = sum(f.confidence for f in fields) / len(fields)
                if avg_conf < settings.EXTRACTION_CONFIDENCE_THRESHOLD:
                    reasons.append(f"Low invoice extraction confidence ({round(avg_conf * 100, 1)}% < 75.0%)")
                    computed_priority = computed_priority or ReviewPriority.HIGH
                    computed_trigger = computed_trigger or "LOW_CONFIDENCE"

        # 3b. Contracts
        con = db.query(ContractDetails).filter(ContractDetails.document_id == doc.id).first()
        if con:
            doc_type_val = "contract"
            missing_con_fields = []
            if not con.parties:
                missing_con_fields.append("parties")
            if not con.effective_date:
                missing_con_fields.append("effective_date")
            if not con.contract_title:
                missing_con_fields.append("contract_title")

            if missing_con_fields:
                reasons.append(f"Missing essential contract metadata: {', '.join(missing_con_fields)}")
                computed_priority = computed_priority or ReviewPriority.HIGH
                computed_trigger = computed_trigger or "MISSING_REQUIRED_FIELDS"

            # High risk or attention-requiring clauses
            risky_clauses = [c for c in con.clauses if c.requires_human_attention or c.risk_level == "HIGH"]
            if risky_clauses:
                reasons.append(f"{len(risky_clauses)} clause(s) require legal reviewer attention or carry HIGH risk")
                computed_priority = computed_priority or ReviewPriority.MEDIUM
                computed_trigger = computed_trigger or "HIGH_RISK_CLAUSES"

        # 3c. Forms
        form = db.query(FormDetails).filter(FormDetails.document_id == doc.id).first()
        if form:
            doc_type_val = "form"
            if form.completion_status in ("INCOMPLETE", "NEEDS_REVIEW", "UNREADABLE") or form.missing_field_count > 0:
                reasons.append(f"Form marked as {form.completion_status} ({form.missing_field_count} missing field(s))")
                computed_priority = computed_priority or ReviewPriority.HIGH
                computed_trigger = computed_trigger or "FORM_INCOMPLETE"
            elif form.overall_confidence < settings.EXTRACTION_CONFIDENCE_THRESHOLD:
                reasons.append(f"Low form extraction confidence ({round(form.overall_confidence * 100, 1)}% < 75.0%)")
                computed_priority = computed_priority or ReviewPriority.MEDIUM
                computed_trigger = computed_trigger or "LOW_CONFIDENCE"

        # 4. Evaluate Active Validation Run
        val_run = (
            db.query(ValidationRun)
            .filter(ValidationRun.document_id == doc.id, ValidationRun.is_active == True)
            .first()
        )
        if val_run:
            if val_run.overall_status == "ERROR":
                reasons.append(f"Validation failed with {val_run.error_rules} deterministic error(s)")
                computed_priority = ReviewPriority.CRITICAL
                computed_trigger = "VALIDATION_ERROR"
            elif val_run.overall_status == "REVIEW_REQUIRED":
                reasons.append(f"Validation flagged {val_run.review_required_rules} review-required check(s)")
                if computed_priority != ReviewPriority.CRITICAL:
                    computed_priority = ReviewPriority.HIGH
                computed_trigger = computed_trigger or "VALIDATION_REVIEW_REQUIRED"
            elif val_run.overall_status == "WARNING":
                reasons.append(f"Validation emitted {val_run.warning_rules} warning(s)")
                if not computed_priority:
                    computed_priority = ReviewPriority.MEDIUM
                computed_trigger = computed_trigger or "VALIDATION_WARNING"

        # Incorporate explicit caller reason if provided
        if reason:
            reasons.insert(0, reason)

        # If document status is explicitly REVIEW_REQUIRED and no specific reason emerged:
        if doc.status == DocumentStatus.REVIEW_REQUIRED and not reasons:
            reasons.append("Document routed to review by workflow status REVIEW_REQUIRED")
            computed_priority = computed_priority or ReviewPriority.MEDIUM
            computed_trigger = computed_trigger or "STATUS_TRIGGERED"

        # If no reasons were identified, document does NOT require review
        if not reasons:
            return None

        final_priority = computed_priority or ReviewPriority.MEDIUM
        final_trigger = computed_trigger or "CONFIDENCE_OR_VALIDATION"
        combined_reason = "; ".join(reasons)

        cached_conf = doc.ocr_confidence
        if cls:
            cached_conf = cls.confidence

        # Check existing ReviewQueue item for duplicate prevention
        existing = db.query(ReviewQueue).filter(ReviewQueue.document_id == doc.id).first()
        if existing:
            priority_rank = {
                ReviewPriority.LOW: 1,
                ReviewPriority.MEDIUM: 2,
                ReviewPriority.HIGH: 3,
                ReviewPriority.CRITICAL: 4,
            }

            if existing.status in (ReviewStatus.PENDING, ReviewStatus.IN_REVIEW):
                # Update in-flight review item without duplicate creation
                existing.reason = combined_reason
                if priority_rank.get(final_priority, 1) > priority_rank.get(existing.priority, 1):
                    existing.priority = final_priority
                existing.trigger_type = final_trigger
                existing.document_type = doc_type_val
                existing.confidence_score = cached_conf
                existing.updated_at = datetime.now(timezone.utc)
                db.commit()
                db.refresh(existing)
                return existing
            else:
                # Re-activate previously approved/rejected item due to newly flagged issues
                existing.status = ReviewStatus.PENDING
                existing.priority = final_priority
                existing.reason = combined_reason
                existing.trigger_type = final_trigger
                existing.document_type = doc_type_val
                existing.confidence_score = cached_conf
                existing.reviewed_by_id = None
                existing.reviewed_at = None
                existing.resolution_notes = None
                existing.rejection_reason = None
                existing.updated_at = datetime.now(timezone.utc)

                hist = ReviewHistory(
                    review_id=existing.id,
                    document_id=doc.id,
                    action=ReviewActionType.QUEUED,
                    new_status=ReviewStatus.PENDING.value,
                    notes=f"Re-queued for review: {combined_reason}",
                )
                db.add(hist)
                doc.status = DocumentStatus.REVIEW_REQUIRED
                db.commit()
                db.refresh(existing)
                return existing

        # Create new ReviewQueue item
        new_item = ReviewQueue(
            document_id=doc.id,
            priority=final_priority,
            reason=combined_reason,
            status=ReviewStatus.PENDING,
            trigger_type=final_trigger,
            document_type=doc_type_val,
            confidence_score=cached_conf,
        )
        db.add(new_item)
        db.flush()

        hist = ReviewHistory(
            review_id=new_item.id,
            document_id=doc.id,
            action=ReviewActionType.QUEUED,
            new_status=ReviewStatus.PENDING.value,
            notes=f"Queued for human review: {combined_reason}",
        )
        db.add(hist)
        doc.status = DocumentStatus.REVIEW_REQUIRED

        audit = AuditLog(
            user_id=doc.uploader_id,
            action="REVIEW_ITEM_QUEUED",
            resource_type="review_queue",
            resource_id=str(new_item.id),
            details=json.dumps({
                "document_id": doc.document_id,
                "priority": final_priority.value,
                "trigger_type": final_trigger,
                "reason": combined_reason,
            }),
        )
        db.add(audit)
        db.commit()
        db.refresh(new_item)
        return new_item

    @staticmethod
    def to_item_response(r: ReviewQueue) -> ReviewQueueItemResponse:
        """Helper to transform ReviewQueue model to ReviewQueueItemResponse."""
        doc = r.document
        assigned_name = r.assigned_to.full_name or r.assigned_to.username if r.assigned_to else None
        reviewed_name = r.reviewed_by.full_name or r.reviewed_by.username if r.reviewed_by else None

        return ReviewQueueItemResponse(
            id=r.id,
            document_id=r.document_id,
            document_uuid=doc.document_id if doc else f"doc_{r.document_id}",
            filename=doc.original_filename if doc else "unknown",
            document_type=r.document_type or "unknown",
            priority=r.priority,
            reason=r.reason,
            status=r.status,
            trigger_type=r.trigger_type,
            confidence_score=r.confidence_score,
            assigned_to_id=r.assigned_to_id,
            assigned_to_name=assigned_name,
            reviewed_by_id=r.reviewed_by_id,
            reviewed_by_name=reviewed_name,
            reviewer_comments=r.reviewer_comments,
            rejection_reason=r.rejection_reason,
            resolution_notes=r.resolution_notes,
            reviewed_at=r.reviewed_at,
            corrections_count=len(r.corrections) if r.corrections else 0,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )

    @staticmethod
    def list_reviews(
        db: Session,
        document_type: Optional[str] = None,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        assigned_to_id: Optional[Union[int, str]] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> ReviewQueueListResponse:
        """
        Lists review queue items with multi-dimensional filtering, searching, and pagination.
        """
        query = db.query(ReviewQueue).join(Document, ReviewQueue.document_id == Document.id)

        # Filter by Document Type
        if document_type and document_type.upper() != "ALL":
            dt = document_type.lower()
            query = query.filter(ReviewQueue.document_type == dt)

        # Filter by Review Status
        if status and status.upper() != "ALL":
            try:
                st_enum = ReviewStatus(status.upper())
                query = query.filter(ReviewQueue.status == st_enum)
            except ValueError:
                pass

        # Filter by Priority
        if priority and priority.upper() != "ALL":
            try:
                pr_enum = ReviewPriority(priority.upper())
                query = query.filter(ReviewQueue.priority == pr_enum)
            except ValueError:
                pass

        # Filter by Assigned Reviewer
        if assigned_to_id is not None:
            if str(assigned_to_id).lower() == "unassigned":
                query = query.filter(ReviewQueue.assigned_to_id == None)
            else:
                try:
                    aid = int(assigned_to_id)
                    query = query.filter(ReviewQueue.assigned_to_id == aid)
                except ValueError:
                    pass

        # Filter by Date Range
        if date_from:
            query = query.filter(ReviewQueue.created_at >= date_from)
        if date_to:
            query = query.filter(ReviewQueue.created_at <= date_to)

        # Filter by Search term
        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    Document.original_filename.ilike(term),
                    Document.document_id.ilike(term),
                    ReviewQueue.reason.ilike(term),
                )
            )

        total = query.count()

        # Order by status (PENDING/IN_REVIEW first), then priority (CRITICAL -> HIGH -> MEDIUM -> LOW), then created_at desc
        query = query.order_by(
            ReviewQueue.status.asc(),
            ReviewQueue.priority.desc(),
            ReviewQueue.created_at.desc(),
        )

        offset = max(0, (page - 1) * page_size)
        items_db = query.offset(offset).limit(page_size).all()

        items: List[ReviewQueueItemResponse] = []
        for r in items_db:
            doc = r.document
            assigned_name = r.assigned_to.full_name or r.assigned_to.username if r.assigned_to else None
            reviewed_name = r.reviewed_by.full_name or r.reviewed_by.username if r.reviewed_by else None

            items.append(
                ReviewQueueItemResponse(
                    id=r.id,
                    document_id=r.document_id,
                    document_uuid=doc.document_id if doc else f"doc_{r.document_id}",
                    filename=doc.original_filename if doc else "unknown",
                    document_type=r.document_type or "unknown",
                    priority=r.priority,
                    reason=r.reason,
                    status=r.status,
                    trigger_type=r.trigger_type,
                    confidence_score=r.confidence_score,
                    assigned_to_id=r.assigned_to_id,
                    assigned_to_name=assigned_name,
                    reviewed_by_id=r.reviewed_by_id,
                    reviewed_by_name=reviewed_name,
                    reviewer_comments=r.reviewer_comments,
                    rejection_reason=r.rejection_reason,
                    resolution_notes=r.resolution_notes,
                    reviewed_at=r.reviewed_at,
                    corrections_count=len(r.corrections),
                    created_at=r.created_at,
                    updated_at=r.updated_at,
                )
            )

        total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 1
        return ReviewQueueListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    @staticmethod
    def get_review_stats(db: Session) -> ReviewQueueStatsResponse:
        """
        Computes real-time review queue statistics from live database records.
        """
        pending = db.query(ReviewQueue).filter(ReviewQueue.status == ReviewStatus.PENDING).count()
        in_review = db.query(ReviewQueue).filter(ReviewQueue.status == ReviewStatus.IN_REVIEW).count()
        approved = db.query(ReviewQueue).filter(ReviewQueue.status == ReviewStatus.APPROVED).count()
        rejected = db.query(ReviewQueue).filter(ReviewQueue.status == ReviewStatus.REJECTED).count()

        critical = db.query(ReviewQueue).filter(ReviewQueue.priority == ReviewPriority.CRITICAL).count()
        high = db.query(ReviewQueue).filter(ReviewQueue.priority == ReviewPriority.HIGH).count()
        med = db.query(ReviewQueue).filter(ReviewQueue.priority == ReviewPriority.MEDIUM).count()
        low = db.query(ReviewQueue).filter(ReviewQueue.priority == ReviewPriority.LOW).count()

        corrections_count = db.query(ReviewCorrection).count()

        # Compute average confidence
        avg_conf_query = db.query(func.avg(ReviewQueue.confidence_score)).filter(ReviewQueue.confidence_score != None).scalar()
        avg_conf = float(avg_conf_query) if avg_conf_query is not None else 0.82

        return ReviewQueueStatsResponse(
            pending_count=pending,
            in_review_count=in_review,
            approved_count=approved,
            rejected_count=rejected,
            total_active=pending + in_review,
            critical_priority_count=critical,
            high_priority_count=high,
            medium_priority_count=med,
            low_priority_count=low,
            avg_confidence=round(avg_conf, 3),
            corrections_count=corrections_count,
        )

    @staticmethod
    def get_review_detail(db: Session, review_id: int) -> ReviewDetailResponse:
        """
        Constructs the comprehensive reviewer workspace payload including original document scan,
        OCR text, classification, domain extraction, validation results, and historical corrections.
        """
        r = db.query(ReviewQueue).filter(ReviewQueue.id == review_id).first()
        if not r:
            raise HTTPException(status_code=404, detail=f"Review queue item #{review_id} not found.")

        doc = r.document
        if not doc:
            raise HTTPException(status_code=404, detail="Associated document not found.")

        assigned_name = r.assigned_to.full_name or r.assigned_to.username if r.assigned_to else None
        reviewed_name = r.reviewed_by.full_name or r.reviewed_by.username if r.reviewed_by else None

        review_item = ReviewQueueItemResponse(
            id=r.id,
            document_id=r.document_id,
            document_uuid=doc.document_id,
            filename=doc.original_filename,
            document_type=r.document_type or "unknown",
            priority=r.priority,
            reason=r.reason,
            status=r.status,
            trigger_type=r.trigger_type,
            confidence_score=r.confidence_score,
            assigned_to_id=r.assigned_to_id,
            assigned_to_name=assigned_name,
            reviewed_by_id=r.reviewed_by_id,
            reviewed_by_name=reviewed_name,
            reviewer_comments=r.reviewer_comments,
            rejection_reason=r.rejection_reason,
            resolution_notes=r.resolution_notes,
            reviewed_at=r.reviewed_at,
            corrections_count=len(r.corrections),
            created_at=r.created_at,
            updated_at=r.updated_at,
        )

        doc_dict = {
            "id": doc.id,
            "document_id": doc.document_id,
            "filename": doc.filename,
            "original_filename": doc.original_filename,
            "file_type": doc.file_type,
            "file_size_bytes": doc.file_size_bytes,
            "status": doc.status.value,
            "ocr_page_count": doc.ocr_page_count,
            "ocr_confidence": doc.ocr_confidence,
            "has_pii": doc.has_pii or False,
            "pii_detected_count": doc.pii_detected_count or 0,
            "pii_status": doc.pii_status or "NOT_SCANNED",
            "redacted_file_path": doc.redacted_file_path,
            "redaction_verified": doc.redaction_verified or False,
            "created_at": doc.created_at.isoformat() if doc.created_at else None,
        }

        # Classification info
        cls = db.query(Classification).filter(Classification.document_id == doc.id).first()
        cls_dict = None
        if cls:
            probs = {}
            if cls.probabilities:
                try:
                    probs = json.loads(cls.probabilities)
                except Exception:
                    pass
            cls_dict = {
                "predicted_type": cls.predicted_type.value,
                "confidence": cls.confidence,
                "probabilities": probs,
                "classification_status": cls.classification_status,
            }

        # Extraction info
        ext_dict: Dict[str, Any] = {}
        inv = db.query(InvoiceDetails).filter(InvoiceDetails.document_id == doc.id).first()
        if inv:
            ext_dict["type"] = "INVOICE"
            ext_dict["invoice_number"] = inv.invoice_number
            ext_dict["vendor_name"] = inv.vendor_name
            ext_dict["vendor_address"] = inv.vendor_address
            ext_dict["customer_name"] = inv.customer_name
            ext_dict["invoice_date"] = inv.invoice_date.isoformat() if inv.invoice_date else None
            ext_dict["due_date"] = inv.due_date.isoformat() if inv.due_date else None
            ext_dict["subtotal"] = float(inv.subtotal) if inv.subtotal is not None else None
            ext_dict["tax_amount"] = float(inv.tax_amount) if inv.tax_amount is not None else None
            ext_dict["total_amount"] = float(inv.total_amount) if inv.total_amount is not None else None
            ext_dict["currency"] = inv.currency
            ext_dict["payment_terms"] = inv.payment_terms
            ext_dict["line_items"] = [
                {
                    "line_number": li.line_number,
                    "description": li.description,
                    "quantity": float(li.quantity),
                    "unit_price": float(li.unit_price) if li.unit_price is not None else None,
                    "line_total": float(li.line_total) if li.line_total is not None else None,
                }
                for li in inv.line_items
            ]

        con = db.query(ContractDetails).filter(ContractDetails.document_id == doc.id).first()
        if con:
            ext_dict["type"] = "CONTRACT"
            ext_dict["contract_title"] = con.contract_title
            ext_dict["contract_type"] = con.contract_type
            ext_dict["parties"] = con.parties
            ext_dict["effective_date"] = con.effective_date.isoformat() if con.effective_date else None
            ext_dict["expiration_date"] = con.expiration_date.isoformat() if con.expiration_date else None
            ext_dict["renewal_date"] = con.renewal_date.isoformat() if con.renewal_date else None
            ext_dict["notice_period_days"] = con.notice_period_days
            ext_dict["governing_law"] = con.governing_law
            ext_dict["contract_value"] = float(con.contract_value) if con.contract_value is not None else None
            ext_dict["clauses"] = [
                {
                    "clause_type": cl.clause_type,
                    "clause_text": cl.clause_text,
                    "risk_level": cl.risk_level,
                    "requires_human_attention": cl.requires_human_attention,
                    "confidence": cl.confidence,
                }
                for cl in con.clauses
            ]

        form = db.query(FormDetails).filter(FormDetails.document_id == doc.id).first()
        if form:
            ext_dict["type"] = "FORM"
            ext_dict["form_name"] = form.form_name
            ext_dict["form_type"] = form.form_type
            ext_dict["person_name"] = form.person_name
            ext_dict["email"] = form.email
            ext_dict["phone"] = form.phone
            ext_dict["address"] = form.address
            ext_dict["department"] = form.department
            ext_dict["designation"] = form.designation
            ext_dict["completion_status"] = form.completion_status
            ext_dict["missing_field_count"] = form.missing_field_count
            ext_dict["fields"] = [
                {
                    "field_label": f.field_label,
                    "field_value": f.field_value,
                    "field_type": f.field_type,
                    "is_required": f.is_required,
                    "completion_status": f.completion_status,
                    "confidence": f.confidence,
                }
                for f in form.fields
            ]

        # Validation info
        val_run = (
            db.query(ValidationRun)
            .filter(ValidationRun.document_id == doc.id, ValidationRun.is_active == True)
            .first()
        )
        val_dict = None
        if val_run:
            val_dict = {
                "run_id": val_run.run_id,
                "overall_status": val_run.overall_status,
                "rule_set_version": val_run.rule_set_version,
                "total_rules": val_run.total_rules,
                "passed_rules": val_run.passed_rules,
                "warning_rules": val_run.warning_rules,
                "review_required_rules": val_run.review_required_rules,
                "error_rules": val_run.error_rules,
                "requires_review": val_run.requires_review,
                "results": [
                    {
                        "rule_id": res.rule_id,
                        "validation_type": res.validation_type,
                        "field_name": res.field_name,
                        "affected_fields": json.loads(res.affected_fields) if res.affected_fields else [],
                        "status": res.status,
                        "severity": res.severity,
                        "message": res.message,
                        "observed_value": res.observed_value,
                        "expected_value": res.expected_value,
                        "evidence": res.evidence,
                    }
                    for res in val_run.results
                ],
            }

        # Corrections
        corrections: List[ReviewCorrectionResponse] = [
            ReviewCorrectionResponse(
                id=c.id,
                review_id=c.review_id,
                document_id=c.document_id,
                field_name=c.field_name,
                original_value=c.original_value,
                corrected_value=c.corrected_value,
                reason=c.reason,
                reviewer_id=c.reviewer_id,
                reviewer_name=c.reviewer.full_name or c.reviewer.username if c.reviewer else None,
                is_training_candidate=c.is_training_candidate,
                exported_to_dataset=c.exported_to_dataset,
                created_at=c.created_at,
            )
            for c in r.corrections
        ]

        # History
        history: List[ReviewHistoryItemResponse] = [
            ReviewHistoryItemResponse(
                id=h.id,
                review_id=h.review_id,
                document_id=h.document_id,
                action=h.action,
                actor_id=h.actor_id,
                actor_name=h.actor.full_name or h.actor.username if h.actor else None,
                previous_status=h.previous_status,
                new_status=h.new_status,
                notes=h.notes,
                details=h.details,
                created_at=h.created_at,
            )
            for h in r.history
        ]

        # PII Detections
        pii_dets = [
            {
                "id": d.id,
                "pii_type": d.pii_type.value,
                "original_text": d.original_text,
                "redacted_text": d.redacted_text,
                "mask_preview": d.mask_preview,
                "confidence": d.confidence,
                "status": d.status.value,
                "page_number": d.page_number,
                "bounding_box": json.loads(d.bounding_box) if d.bounding_box else None,
                "detection_method": d.detection_method,
                "is_redacted": d.is_redacted,
            }
            for d in doc.pii_detections
        ]

        return ReviewDetailResponse(
            review=review_item,
            document=doc_dict,
            ocr_raw_text=doc.ocr_raw_text,
            classification=cls_dict,
            extraction=ext_dict or None,
            validation=val_dict,
            corrections=corrections,
            history=history,
            pii_detections=pii_dets,
        )

    @staticmethod
    def assign_review(
        db: Session,
        review_id: int,
        request: ReviewAssignRequest,
        current_user: User,
    ) -> ReviewQueueItemResponse:
        """
        Assigns or re-assigns a review item to a designated reviewer or self-assigns.
        """
        r = db.query(ReviewQueue).filter(ReviewQueue.id == review_id).first()
        if not r:
            raise HTTPException(status_code=404, detail=f"Review queue item #{review_id} not found.")

        target_user_id = current_user.id if request.self_assign else request.reviewer_id

        if target_user_id:
            assigned_user = db.query(User).filter(User.id == target_user_id).first()
            if not assigned_user:
                raise HTTPException(status_code=404, detail=f"Target reviewer #{target_user_id} not found.")
            if assigned_user.role not in (UserRole.REVIEWER, UserRole.ADMIN):
                raise HTTPException(
                    status_code=400,
                    detail=f"User '{assigned_user.username}' has role '{assigned_user.role.value}' and cannot be assigned reviews.",
                )
            target_name = assigned_user.full_name or assigned_user.username
        else:
            target_name = "Unassigned"

        prev_assigned = r.assigned_to_id
        r.assigned_to_id = target_user_id
        if r.status == ReviewStatus.PENDING and target_user_id is not None:
            r.status = ReviewStatus.IN_REVIEW

        r.updated_at = datetime.now(timezone.utc)

        hist = ReviewHistory(
            review_id=r.id,
            document_id=r.document_id,
            action=ReviewActionType.ASSIGNED if target_user_id else ReviewActionType.UNASSIGNED,
            actor_id=current_user.id,
            notes=f"Review assigned to {target_name} by {current_user.username}",
        )
        db.add(hist)

        audit = AuditLog(
            user_id=current_user.id,
            action="REVIEW_ITEM_ASSIGNED",
            resource_type="review_queue",
            resource_id=str(r.id),
            details=json.dumps({
                "assigned_to_id": target_user_id,
                "previous_assigned_to_id": prev_assigned,
                "assigned_by": current_user.username,
            }),
        )
        db.add(audit)
        db.commit()
        db.refresh(r)

        return ReviewQueueItemResponse(
            id=r.id,
            document_id=r.document_id,
            document_uuid=r.document.document_id if r.document else f"doc_{r.document_id}",
            filename=r.document.original_filename if r.document else "unknown",
            document_type=r.document_type or "unknown",
            priority=r.priority,
            reason=r.reason,
            status=r.status,
            trigger_type=r.trigger_type,
            confidence_score=r.confidence_score,
            assigned_to_id=r.assigned_to_id,
            assigned_to_name=target_name if target_user_id else None,
            reviewed_by_id=r.reviewed_by_id,
            reviewed_by_name=r.reviewed_by.full_name or r.reviewed_by.username if r.reviewed_by else None,
            reviewer_comments=r.reviewer_comments,
            rejection_reason=r.rejection_reason,
            resolution_notes=r.resolution_notes,
            reviewed_at=r.reviewed_at,
            corrections_count=len(r.corrections),
            created_at=r.created_at,
            updated_at=r.updated_at,
        )

    @staticmethod
    def apply_correction(
        db: Session,
        review_id: int,
        data: ReviewCorrectionCreate,
        current_user: User,
    ) -> ReviewCorrectionResponse:
        """
        Validates, applies, and persists an extracted field correction.
        Safely synchronizes the underlying domain models (Invoices, Contracts, Forms, ExtractedFields)
        while preserving original evidence and rationale for future MLOps retraining candidate pools.
        """
        r = db.query(ReviewQueue).filter(ReviewQueue.id == review_id).first()
        if not r:
            raise HTTPException(status_code=404, detail=f"Review queue item #{review_id} not found.")

        doc = r.document
        if not doc:
            raise HTTPException(status_code=404, detail="Document associated with this review not found.")

        field_name = data.field_name.strip()
        val_str = data.corrected_value.strip()

        # 1. Type validation and parsing
        parsed_val: Any = val_str
        is_numeric_field = any(k in field_name.lower() for k in ["amount", "total", "subtotal", "tax", "price", "value"])
        is_date_field = any(k in field_name.lower() for k in ["date", "deadline"])
        is_email_field = field_name.lower() == "email"

        if is_numeric_field:
            try:
                # Clean currency symbols or commas
                cleaned = re.sub(r"[^\d.-]", "", val_str)
                parsed_val = float(Decimal(cleaned))
            except Exception:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid numeric value '{val_str}' for field '{field_name}'.",
                )

        if is_date_field:
            try:
                parsed_date = datetime.strptime(val_str, "%Y-%m-%d").date()
                parsed_val = parsed_date
            except Exception:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid ISO date format '{val_str}' for field '{field_name}'. Expected YYYY-MM-DD.",
                )

        if is_email_field:
            email_pattern = r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"
            if not re.match(email_pattern, val_str):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid email address syntax '{val_str}' for field '{field_name}'.",
                )

        # 2. Extract original value & update underlying domain entity
        orig_val: Optional[str] = data.original_value

        # Invoice update
        inv = db.query(InvoiceDetails).filter(InvoiceDetails.document_id == doc.id).first()
        if inv and hasattr(inv, field_name):
            if orig_val is None:
                current_attr = getattr(inv, field_name)
                orig_val = str(current_attr) if current_attr is not None else None
            setattr(inv, field_name, parsed_val)

        # Contract update
        con = db.query(ContractDetails).filter(ContractDetails.document_id == doc.id).first()
        if con and hasattr(con, field_name):
            if orig_val is None:
                current_attr = getattr(con, field_name)
                orig_val = str(current_attr) if current_attr is not None else None
            setattr(con, field_name, parsed_val)

        # Form update
        form = db.query(FormDetails).filter(FormDetails.document_id == doc.id).first()
        if form:
            if hasattr(form, field_name):
                if orig_val is None:
                    current_attr = getattr(form, field_name)
                    orig_val = str(current_attr) if current_attr is not None else None
                setattr(form, field_name, parsed_val)
            # Update individual FormField if matching
            ff = db.query(FormField).filter(FormField.form_id == form.id, FormField.field_label == field_name).first()
            if ff:
                if orig_val is None and ff.field_value:
                    orig_val = ff.field_value
                ff.field_value = val_str
                ff.completion_status = "FILLED"

        # Update matching ExtractedField if present
        ef = (
            db.query(ExtractedField)
            .filter(ExtractedField.document_id == doc.id, ExtractedField.field_name == field_name)
            .first()
        )
        if ef:
            if orig_val is None:
                orig_val = ef.field_value
            ef.field_value = val_str
            ef.is_corrected = True
            ef.corrected_value = val_str

        # 3. Persist ReviewCorrection
        correction = ReviewCorrection(
            review_id=r.id,
            document_id=doc.id,
            field_name=field_name,
            original_value=orig_val,
            corrected_value=val_str,
            reason=data.reason,
            reviewer_id=current_user.id,
            is_training_candidate=data.is_training_candidate,
            exported_to_dataset=False,
        )
        db.add(correction)

        # Transition review to IN_REVIEW if PENDING
        if r.status == ReviewStatus.PENDING:
            r.status = ReviewStatus.IN_REVIEW
        r.updated_at = datetime.now(timezone.utc)

        # History
        hist = ReviewHistory(
            review_id=r.id,
            document_id=doc.id,
            action=ReviewActionType.CORRECTION_SUBMITTED,
            actor_id=current_user.id,
            notes=f"Field '{field_name}' corrected from '{orig_val}' to '{val_str}'. Reason: {data.reason or 'Not specified'}",
            details=json.dumps({
                "field_name": field_name,
                "original_value": orig_val,
                "corrected_value": val_str,
                "reason": data.reason,
            }),
        )
        db.add(hist)

        # Audit
        audit = AuditLog(
            user_id=current_user.id,
            action="REVIEW_CORRECTION_SUBMITTED",
            resource_type="review_corrections",
            resource_id=f"{r.id}:{field_name}",
            details=json.dumps({
                "review_id": r.id,
                "field_name": field_name,
                "original_value": orig_val,
                "corrected_value": val_str,
                "reason": data.reason,
            }),
        )
        db.add(audit)
        db.commit()
        db.refresh(correction)

        reviewer_name = current_user.full_name or current_user.username
        return ReviewCorrectionResponse(
            id=correction.id,
            review_id=correction.review_id,
            document_id=correction.document_id,
            field_name=correction.field_name,
            original_value=correction.original_value,
            corrected_value=correction.corrected_value,
            reason=correction.reason,
            reviewer_id=correction.reviewer_id,
            reviewer_name=reviewer_name,
            is_training_candidate=correction.is_training_candidate,
            exported_to_dataset=correction.exported_to_dataset,
            created_at=correction.created_at,
        )

    @staticmethod
    def add_comment(
        db: Session,
        review_id: int,
        request: ReviewCommentRequest,
        current_user: User,
    ) -> ReviewQueueItemResponse:
        """
        Adds a reviewer remark or collaboration note to the review timeline.
        """
        r = db.query(ReviewQueue).filter(ReviewQueue.id == review_id).first()
        if not r:
            raise HTTPException(status_code=404, detail=f"Review queue item #{review_id} not found.")

        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        author = current_user.username
        formatted_comment = f"[{stamp} - {author}]: {request.comment.strip()}"

        if r.reviewer_comments:
            r.reviewer_comments = f"{r.reviewer_comments}\n{formatted_comment}"
        else:
            r.reviewer_comments = formatted_comment

        r.updated_at = datetime.now(timezone.utc)

        hist = ReviewHistory(
            review_id=r.id,
            document_id=r.document_id,
            action=ReviewActionType.COMMENT_ADDED,
            actor_id=current_user.id,
            notes=request.comment.strip(),
        )
        db.add(hist)

        audit = AuditLog(
            user_id=current_user.id,
            action="REVIEW_COMMENT_ADDED",
            resource_type="review_queue",
            resource_id=str(r.id),
            details=json.dumps({"comment": request.comment.strip()}),
        )
        db.add(audit)
        db.commit()
        db.refresh(r)

        return ReviewQueueItemResponse(
            id=r.id,
            document_id=r.document_id,
            document_uuid=r.document.document_id if r.document else f"doc_{r.document_id}",
            filename=r.document.original_filename if r.document else "unknown",
            document_type=r.document_type or "unknown",
            priority=r.priority,
            reason=r.reason,
            status=r.status,
            trigger_type=r.trigger_type,
            confidence_score=r.confidence_score,
            assigned_to_id=r.assigned_to_id,
            assigned_to_name=r.assigned_to.full_name or r.assigned_to.username if r.assigned_to else None,
            reviewed_by_id=r.reviewed_by_id,
            reviewed_by_name=r.reviewed_by.full_name or r.reviewed_by.username if r.reviewed_by else None,
            reviewer_comments=r.reviewer_comments,
            rejection_reason=r.rejection_reason,
            resolution_notes=r.resolution_notes,
            reviewed_at=r.reviewed_at,
            corrections_count=len(r.corrections),
            created_at=r.created_at,
            updated_at=r.updated_at,
        )

    @staticmethod
    def approve_review(
        db: Session,
        review_id: int,
        request: ReviewApproveRequest,
        current_user: User,
    ) -> ReviewQueueItemResponse:
        """
        Approves a document review item. Enforces auditable resolution rules:
        Documents with unresolved critical validation errors CANNOT be approved without
        an explicit, detailed resolution override explanation.
        """
        r = db.query(ReviewQueue).filter(ReviewQueue.id == review_id).first()
        if not r:
            raise HTTPException(status_code=404, detail=f"Review queue item #{review_id} not found.")

        doc = r.document
        if not doc:
            raise HTTPException(status_code=404, detail="Associated document not found.")

        # Inspect Active Validation Run for Unresolved Errors
        val_run = (
            db.query(ValidationRun)
            .filter(ValidationRun.document_id == doc.id, ValidationRun.is_active == True)
            .first()
        )

        has_unresolved_errors = val_run is not None and (
            val_run.error_rules > 0 or val_run.overall_status == "ERROR"
        )

        action_type = ReviewActionType.APPROVED
        audit_action = "REVIEW_APPROVED"

        if has_unresolved_errors:
            # Explicit resolution notes are strictly mandatory
            notes = (request.resolution_notes or "").strip()
            if len(notes) < 10:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Cannot approve document with unresolved critical validation errors ({val_run.error_rules} error(s)). "
                        "An explicit, auditable resolution explanation ('resolution_notes', min 10 chars) is required to override."
                    ),
                )
            action_type = ReviewActionType.APPROVED_WITH_OVERRIDE
            audit_action = "REVIEW_APPROVED_WITH_OVERRIDE"
            r.resolution_notes = notes

        now_utc = datetime.now(timezone.utc)
        r.status = ReviewStatus.APPROVED
        r.reviewed_by_id = current_user.id
        r.reviewed_at = now_utc
        if request.comments:
            r.reviewer_comments = (
                f"{r.reviewer_comments}\n[Approval Notes]: {request.comments.strip()}"
                if r.reviewer_comments
                else f"[Approval Notes]: {request.comments.strip()}"
            )
        r.updated_at = now_utc

        # Advance Document status to APPROVED
        doc.status = DocumentStatus.APPROVED

        # Record in ReviewHistory
        hist = ReviewHistory(
            review_id=r.id,
            document_id=doc.id,
            action=action_type,
            actor_id=current_user.id,
            previous_status=ReviewStatus.IN_REVIEW.value if r.status == ReviewStatus.IN_REVIEW else ReviewStatus.PENDING.value,
            new_status=ReviewStatus.APPROVED.value,
            notes=r.resolution_notes or request.comments or "Review approved without exceptions.",
            details=json.dumps({
                "resolution_notes": r.resolution_notes,
                "comments": request.comments,
                "had_validation_errors": has_unresolved_errors,
            }),
        )
        db.add(hist)

        # Audit
        audit = AuditLog(
            user_id=current_user.id,
            action=audit_action,
            resource_type="review_queue",
            resource_id=str(r.id),
            details=json.dumps({
                "document_id": doc.document_id,
                "reviewer": current_user.username,
                "had_validation_errors": has_unresolved_errors,
                "resolution_notes": r.resolution_notes,
            }),
        )
        db.add(audit)
        db.commit()
        db.refresh(r)

        return ReviewQueueItemResponse(
            id=r.id,
            document_id=r.document_id,
            document_uuid=doc.document_id,
            filename=doc.original_filename,
            document_type=r.document_type or "unknown",
            priority=r.priority,
            reason=r.reason,
            status=r.status,
            trigger_type=r.trigger_type,
            confidence_score=r.confidence_score,
            assigned_to_id=r.assigned_to_id,
            assigned_to_name=r.assigned_to.full_name or r.assigned_to.username if r.assigned_to else None,
            reviewed_by_id=r.reviewed_by_id,
            reviewed_by_name=current_user.full_name or current_user.username,
            reviewer_comments=r.reviewer_comments,
            rejection_reason=r.rejection_reason,
            resolution_notes=r.resolution_notes,
            reviewed_at=r.reviewed_at,
            corrections_count=len(r.corrections),
            created_at=r.created_at,
            updated_at=r.updated_at,
        )

    @staticmethod
    def reject_review(
        db: Session,
        review_id: int,
        request: ReviewRejectRequest,
        current_user: User,
    ) -> ReviewQueueItemResponse:
        """
        Rejects a review item. Requires a detailed rejection reason.
        """
        r = db.query(ReviewQueue).filter(ReviewQueue.id == review_id).first()
        if not r:
            raise HTTPException(status_code=404, detail=f"Review queue item #{review_id} not found.")

        doc = r.document
        if not doc:
            raise HTTPException(status_code=404, detail="Associated document not found.")

        reason = request.rejection_reason.strip()
        if len(reason) < 5:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A detailed rejection reason (minimum 5 characters) is required to reject a document.",
            )

        now_utc = datetime.now(timezone.utc)
        r.status = ReviewStatus.REJECTED
        r.rejection_reason = reason
        r.reviewed_by_id = current_user.id
        r.reviewed_at = now_utc
        if request.comments:
            r.reviewer_comments = (
                f"{r.reviewer_comments}\n[Rejection Comments]: {request.comments.strip()}"
                if r.reviewer_comments
                else f"[Rejection Comments]: {request.comments.strip()}"
            )
        r.updated_at = now_utc

        # Update Document status to REJECTED
        doc.status = DocumentStatus.REJECTED

        # Record in ReviewHistory
        hist = ReviewHistory(
            review_id=r.id,
            document_id=doc.id,
            action=ReviewActionType.REJECTED,
            actor_id=current_user.id,
            previous_status=r.status.value,
            new_status=ReviewStatus.REJECTED.value,
            notes=reason,
            details=json.dumps({
                "rejection_reason": reason,
                "comments": request.comments,
            }),
        )
        db.add(hist)

        # Audit
        audit = AuditLog(
            user_id=current_user.id,
            action="REVIEW_REJECTED",
            resource_type="review_queue",
            resource_id=str(r.id),
            details=json.dumps({
                "document_id": doc.document_id,
                "rejection_reason": reason,
                "reviewer": current_user.username,
            }),
        )
        db.add(audit)
        db.commit()
        db.refresh(r)

        return ReviewQueueItemResponse(
            id=r.id,
            document_id=r.document_id,
            document_uuid=doc.document_id,
            filename=doc.original_filename,
            document_type=r.document_type or "unknown",
            priority=r.priority,
            reason=r.reason,
            status=r.status,
            trigger_type=r.trigger_type,
            confidence_score=r.confidence_score,
            assigned_to_id=r.assigned_to_id,
            assigned_to_name=r.assigned_to.full_name or r.assigned_to.username if r.assigned_to else None,
            reviewed_by_id=r.reviewed_by_id,
            reviewed_by_name=current_user.full_name or current_user.username,
            reviewer_comments=r.reviewer_comments,
            rejection_reason=r.rejection_reason,
            resolution_notes=r.resolution_notes,
            reviewed_at=r.reviewed_at,
            corrections_count=len(r.corrections),
            created_at=r.created_at,
            updated_at=r.updated_at,
        )

    @staticmethod
    def get_review_history(db: Session, review_id: int) -> List[ReviewHistoryItemResponse]:
        """
        Retrieves all historical action entries for a review item.
        """
        r = db.query(ReviewQueue).filter(ReviewQueue.id == review_id).first()
        if not r:
            raise HTTPException(status_code=404, detail=f"Review queue item #{review_id} not found.")

        history_items = (
            db.query(ReviewHistory)
            .filter(ReviewHistory.review_id == review_id)
            .order_by(desc(ReviewHistory.created_at))
            .all()
        )

        return [
            ReviewHistoryItemResponse(
                id=h.id,
                review_id=h.review_id,
                document_id=h.document_id,
                action=h.action,
                actor_id=h.actor_id,
                actor_name=h.actor.full_name or h.actor.username if h.actor else None,
                previous_status=h.previous_status,
                new_status=h.new_status,
                notes=h.notes,
                details=h.details,
                created_at=h.created_at,
            )
            for h in history_items
        ]
