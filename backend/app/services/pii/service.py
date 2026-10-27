import io
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app.models.document import Document, DocumentOCRResult, DocumentStatus
from app.models.pii import PIIDetection, PIIType, PIIStatus, PIIDetectionMethod
from app.models.invoice import InvoiceDetails
from app.models.contract import ContractDetails
from app.models.form import FormDetails
from app.models.review import ReviewQueue, ReviewStatus, ReviewPriority
from app.models.audit import AuditLog
from app.services.storage import LocalStorageService
from app.services.pii.detectors import (
    BasePIIDetector,
    EmailDetector,
    PhoneDetector,
    IdDetector,
    FinancialDetector,
    AddressDetector,
    NameDetector,
    PIICandidate,
)
from app.services.pii.redactor import (
    PIIRedactor,
    generate_mask_preview,
)

logger = logging.getLogger("enterprise_document_intelligence.pii.service")


class PIIService:
    """
    Unified PII Detection & Synthetic Redaction Orchestrator.
    Manages detection across multi-modal evidence, threshold categorization,
    immutable audit recording, and separate redacted visual artifact generation.
    """

    def __init__(self, detectors: Optional[List[BasePIIDetector]] = None):
        self.detectors = detectors or [
            EmailDetector(),
            PhoneDetector(),
            IdDetector(),
            FinancialDetector(),
            AddressDetector(),
            NameDetector(),
        ]
        self.storage = LocalStorageService()

    def detect_pii_for_document(
        self,
        db: Session,
        document_id: int,
        user_id: Optional[int] = None,
        min_confidence: float = 0.50,
        high_confidence: float = 0.75,
    ) -> List[PIIDetection]:
        """
        Runs the full modular detection suite on a document using OCR text,
        token bounding boxes, and domain extraction provenance.
        """
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail=f"Document #{document_id} not found.")

        # Gather OCR tokens
        ocr_results = (
            db.query(DocumentOCRResult)
            .filter(DocumentOCRResult.document_id == doc.id)
            .all()
        )
        tokens_by_page: Dict[int, List[Dict[str, Any]]] = {}
        for r in ocr_results:
            bbox = None
            if r.bounding_box:
                try:
                    bbox = json.loads(r.bounding_box) if isinstance(r.bounding_box, str) else r.bounding_box
                except Exception:
                    pass
            tokens_by_page.setdefault(r.page_number, []).append({
                "text": r.text,
                "confidence": r.confidence,
                "bounding_box": bbox,
            })

        # Gather Domain Provenance Fields
        extracted_fields: Dict[str, Any] = {}
        inv = db.query(InvoiceDetails).filter(InvoiceDetails.document_id == doc.id).first()
        if inv:
            if inv.vendor_name:
                extracted_fields["vendor_name"] = inv.vendor_name
            if inv.vendor_address:
                extracted_fields["vendor_address"] = inv.vendor_address

        con = db.query(ContractDetails).filter(ContractDetails.document_id == doc.id).first()
        if con and con.parties:
            try:
                parties_data = json.loads(con.parties) if isinstance(con.parties, str) else con.parties
                if isinstance(parties_data, list):
                    for p in parties_data:
                        if isinstance(p, dict) and p.get("name"):
                            extracted_fields["contact_person"] = p.get("name")
            except Exception:
                pass

        form = db.query(FormDetails).filter(FormDetails.document_id == doc.id).first()
        if form:
            if form.person_name:
                extracted_fields["person_name"] = form.person_name
            if form.email:
                extracted_fields["email"] = form.email
            if form.phone:
                extracted_fields["phone"] = form.phone
            if form.address:
                extracted_fields["address"] = form.address

        raw_text = doc.ocr_raw_text or ""
        total_pages = max(1, doc.ocr_page_count)

        # Collect candidates
        candidates: List[PIICandidate] = []
        for page_num in range(1, total_pages + 1):
            page_tokens = tokens_by_page.get(page_num, [])
            if raw_text and total_pages == 1:
                page_text = raw_text
            elif page_tokens:
                page_text = "\n".join(t["text"] for t in page_tokens)
            elif raw_text:
                page_text = raw_text
            else:
                page_text = ""

            for detector in self.detectors:
                try:
                    dets = detector.detect(
                        text=page_text,
                        page_number=page_num,
                        tokens=page_tokens,
                        extracted_fields=extracted_fields,
                    )
                    candidates.extend(dets)
                except Exception as e:
                    logger.error("Detector %s error on doc #%d: %s", detector.__class__.__name__, doc.id, e)

        # Secondary spatial alignment pass: if candidate lacks bbox, search page tokens
        for c in candidates:
            if not c.bounding_box and c.page_number in tokens_by_page:
                p_toks = tokens_by_page[c.page_number]
                clean_c = re.sub(r"[\s\-_.:/]", "", c.text).lower()
                for tok in p_toks:
                    t_text = tok.get("text", "")
                    clean_t = re.sub(r"[\s\-_.:/]", "", t_text).lower()
                    if c.text in t_text or t_text in c.text or (clean_c and (clean_c in clean_t or clean_t in clean_c)):
                        c.bounding_box = tok.get("bounding_box")
                        if c.bounding_box:
                            break

        # Filter by threshold & deduplicate overlapping / redundant candidates
        sorted_candidates = sorted(
            candidates,
            key=lambda c: (
                1 if (getattr(c, "detection_method", None) == PIIDetectionMethod.PROVENANCE or getattr(c, "detection_method", None) == "PROVENANCE") else 0,
                c.confidence,
                len(c.text),
            ),
            reverse=True,
        )

        seen_keys = set()
        deduped: List[PIICandidate] = []
        for c in sorted_candidates:
            if c.confidence < min_confidence:
                continue

            c_text_clean = c.text.lower().strip()
            c_norm = re.sub(r"[\s,\-_.:/]+", " ", c_text_clean).strip()
            k = (c.pii_type, c_norm, c.page_number)
            if k in seen_keys:
                continue

            # Check for substring overlap with already accepted candidates of the same type
            is_redundant = False
            for accepted in deduped:
                if accepted.pii_type == c.pii_type and accepted.page_number == c.page_number:
                    acc_clean = accepted.text.lower().strip()
                    acc_norm = re.sub(r"[\s,\-_.:/]+", " ", acc_clean).strip()
                    if c_norm in acc_norm or (len(c_norm) > 8 and acc_norm in c_norm):
                        is_redundant = True
                        break

            if is_redundant:
                continue

            seen_keys.add(k)
            deduped.append(c)

        # Remove existing detections for fresh scan
        db.query(PIIDetection).filter(PIIDetection.document_id == doc.id).delete()
        db.flush()

        # Persist new detections
        persisted_records: List[PIIDetection] = []
        uncertain_count = 0
        missing_bbox_count = 0

        for c in deduped:
            c_status = PIIStatus.DETECTED if c.confidence >= high_confidence else PIIStatus.UNCERTAIN
            if c_status == PIIStatus.UNCERTAIN:
                uncertain_count += 1
            if not c.bounding_box:
                missing_bbox_count += 1

            mask_prev = generate_mask_preview(c.text, c.pii_type)
            redacted_repr = f"[REDACTED_{c.pii_type.value}]"
            bbox_str = json.dumps(c.bounding_box) if c.bounding_box else None

            detection_rec = PIIDetection(
                document_id=doc.id,
                pii_type=c.pii_type,
                original_text=c.text,
                redacted_text=redacted_repr,
                start_char=c.start_char,
                end_char=c.end_char,
                page_number=c.page_number,
                confidence=round(c.confidence, 4),
                is_redacted=True,
                status=c_status,
                detection_method=c.detection_method.value if hasattr(c.detection_method, "value") else str(c.detection_method),
                bounding_box=bbox_str,
                field_name=c.field_name,
                mask_preview=mask_prev,
                notes=c.notes,
            )
            db.add(detection_rec)
            persisted_records.append(detection_rec)

        db.flush()

        # Update Document state
        doc.has_pii = len(persisted_records) > 0
        doc.pii_detected_count = len(persisted_records)

        if not doc.has_pii:
            doc.pii_status = "CLEAN"
        elif uncertain_count > 0 or missing_bbox_count > 0:
            doc.pii_status = "REVIEW_REQUIRED"
            # Route to ReviewQueue
            self._route_to_review_queue(
                db=db,
                doc=doc,
                reason=f"PII detected with {uncertain_count} uncertain candidate(s) or {missing_bbox_count} missing coordinate(s).",
                priority=ReviewPriority.HIGH,
            )
        else:
            doc.pii_status = "PII_DETECTED"

        # Record AuditLog without raw PII
        type_summary = {}
        for r in persisted_records:
            type_summary[r.pii_type.value] = type_summary.get(r.pii_type.value, 0) + 1

        audit = AuditLog(
            user_id=user_id,
            action="PII_DETECTION_RUN",
            resource_type="document",
            resource_id=doc.document_id,
            details=json.dumps({
                "total_detected": len(persisted_records),
                "by_type": type_summary,
                "uncertain_count": uncertain_count,
                "missing_bbox_count": missing_bbox_count,
            }),
        )
        db.add(audit)
        db.commit()

        logger.info(
            "PII Detection run complete on doc #%s: %d entities found (%d uncertain)",
            doc.document_id,
            len(persisted_records),
            uncertain_count,
        )
        return persisted_records

    def get_document_pii(
        self, db: Session, document_id: int
    ) -> Dict[str, Any]:
        """Retrieves all PII detections for a document with status breakdowns."""
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail=f"Document #{document_id} not found.")

        detections = (
            db.query(PIIDetection)
            .filter(PIIDetection.document_id == doc.id)
            .order_by(PIIDetection.page_number, PIIDetection.id)
            .all()
        )

        by_type: Dict[str, int] = {}
        by_status: Dict[str, int] = {}
        for d in detections:
            by_type[d.pii_type.value] = by_type.get(d.pii_type.value, 0) + 1
            by_status[d.status.value] = by_status.get(d.status.value, 0) + 1

        return {
            "document_id": doc.document_id,
            "filename": doc.filename,
            "has_pii": doc.has_pii or False,
            "pii_status": doc.pii_status or "NOT_SCANNED",
            "total_detections": len(detections),
            "by_type": by_type,
            "by_status": by_status,
            "redacted_file_available": bool(doc.redacted_file_path),
            "redaction_verified": doc.redaction_verified or False,
            "items": detections,
        }

    def generate_redacted_artifact(
        self,
        db: Session,
        document_id: int,
        user_id: Optional[int] = None,
        custom_mask: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Generates a separate redacted visual output artifact without touching the original file.
        Verifies bounding box coverage and routes to ReviewQueue if unverified.
        """
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail=f"Document #{document_id} not found.")

        # Ensure detections exist
        detections = db.query(PIIDetection).filter(PIIDetection.document_id == doc.id).all()
        if not detections and (doc.pii_status is None or doc.pii_status == "NOT_SCANNED"):
            # Run detection first if not yet scanned
            detections = self.detect_pii_for_document(db=db, document_id=doc.id, user_id=user_id)

        # Locate original document
        orig_file_path = self.storage.get_file_path(doc.filename, subfolder="documents")
        if not orig_file_path.exists():
            raise HTTPException(
                status_code=404,
                detail=f"Original document file '{doc.filename}' not found in storage.",
            )

        # Determine target redacted filename and path
        stem = Path(doc.filename).stem
        ext = Path(doc.filename).suffix
        redacted_filename = f"redacted_{stem}{ext}"
        output_path = self.storage._resolve_safe_path(redacted_filename, subfolder="redacted")

        # Execute visual redaction
        is_fully_redacted, warnings = PIIRedactor.redact_visual_artifact(
            original_file_path=orig_file_path,
            output_file_path=output_path,
            detections=detections,
            file_type=doc.file_type,
        )

        # Update Document state
        doc.redacted_file_path = f"redacted/{redacted_filename}"
        doc.redaction_verified = is_fully_redacted

        if is_fully_redacted:
            doc.pii_status = "REDACTED"
        else:
            doc.pii_status = "REVIEW_REQUIRED"
            self._route_to_review_queue(
                db=db,
                doc=doc,
                reason=f"Redacted artifact generated with warnings: {'; '.join(warnings[:2])}",
                priority=ReviewPriority.HIGH,
            )

        # Audit recording without raw PII
        audit = AuditLog(
            user_id=user_id,
            action="PII_REDACTION_GENERATED",
            resource_type="document",
            resource_id=doc.document_id,
            details=json.dumps({
                "redacted_filename": redacted_filename,
                "is_fully_redacted": is_fully_redacted,
                "warnings_count": len(warnings),
                "total_redactions": len([d for d in detections if d.is_redacted]),
            }),
        )
        db.add(audit)
        db.commit()

        # Generate text preview
        text_preview = PIIRedactor.sanitize_text(doc.ocr_raw_text or "", detections)

        return {
            "document_id": doc.document_id,
            "original_filename": doc.original_filename,
            "redacted_filename": redacted_filename,
            "is_fully_redacted": is_fully_redacted,
            "total_redactions": len([d for d in detections if d.is_redacted]),
            "redacted_text_preview": text_preview[:2000] if text_preview else "",
            "warnings": warnings,
        }

    def get_sanitized_preview(
        self, db: Session, document_id: int
    ) -> Dict[str, Any]:
        """Provides a safe sanitized preview of OCR raw text and extraction fields."""
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail=f"Document #{document_id} not found.")

        detections = db.query(PIIDetection).filter(PIIDetection.document_id == doc.id).all()
        sanitized_text = PIIRedactor.sanitize_text(doc.ocr_raw_text or "", detections)

        return {
            "document_id": doc.document_id,
            "original_filename": doc.original_filename,
            "has_pii": doc.has_pii or False,
            "pii_status": doc.pii_status or "NOT_SCANNED",
            "is_fully_redacted": doc.redaction_verified or False,
            "total_detections": len(detections),
            "sanitized_text": sanitized_text,
            "redacted_file_available": bool(doc.redacted_file_path),
        }

    def update_detection(
        self,
        db: Session,
        detection_id: int,
        status: Optional[PIIStatus] = None,
        pii_type: Optional[PIIType] = None,
        notes: Optional[str] = None,
        reviewer_id: Optional[int] = None,
    ) -> PIIDetection:
        """Allows authorized reviewer to confirm, discard, or re-categorize a detection."""
        det = db.query(PIIDetection).filter(PIIDetection.id == detection_id).first()
        if not det:
            raise HTTPException(status_code=404, detail=f"PII detection #{detection_id} not found.")

        if status:
            det.status = status
            if status == PIIStatus.FALSE_POSITIVE:
                det.is_redacted = False
            elif status in (PIIStatus.CONFIRMED, PIIStatus.REVIEWED):
                det.is_redacted = True

        if pii_type:
            det.pii_type = pii_type
            det.redacted_text = f"[REDACTED_{pii_type.value}]"
            det.mask_preview = generate_mask_preview(det.original_text, pii_type)

        if notes:
            det.notes = notes

        det.reviewed_by_id = reviewer_id
        det.reviewed_at = datetime.now(timezone.utc)
        det.updated_at = datetime.now(timezone.utc)

        # Recalculate document status
        doc = det.document
        active_dets = (
            db.query(PIIDetection)
            .filter(
                PIIDetection.document_id == doc.id,
                PIIDetection.status != PIIStatus.FALSE_POSITIVE,
            )
            .all()
        )
        doc.pii_detected_count = len(active_dets)
        doc.has_pii = len(active_dets) > 0

        # Audit event without raw PII
        audit = AuditLog(
            user_id=reviewer_id,
            action="PII_DETECTION_REVIEWED",
            resource_type="pii_detection",
            resource_id=str(det.id),
            details=json.dumps({
                "document_id": doc.document_id,
                "new_status": det.status.value,
                "pii_type": det.pii_type.value,
                "is_redacted": det.is_redacted,
            }),
        )
        db.add(audit)
        db.commit()
        db.refresh(det)
        return det

    def _route_to_review_queue(
        self, db: Session, doc: Document, reason: str, priority: ReviewPriority
    ) -> None:
        """Helper to safely route or update ReviewQueue item for PII attention."""
        existing = db.query(ReviewQueue).filter(ReviewQueue.document_id == doc.id).first()
        if existing:
            if existing.status in (ReviewStatus.PENDING, ReviewStatus.IN_REVIEW):
                existing.reason = f"{existing.reason}; {reason}"
                if priority == ReviewPriority.CRITICAL or existing.priority != ReviewPriority.CRITICAL:
                    existing.priority = priority
            else:
                existing.status = ReviewStatus.PENDING
                existing.reason = reason
                existing.priority = priority
                existing.trigger_type = "MANUAL_FLAG"
        else:
            item = ReviewQueue(
                document_id=doc.id,
                priority=priority,
                reason=reason,
                status=ReviewStatus.PENDING,
                trigger_type="MANUAL_FLAG",
                document_type=doc.classification.predicted_type.value if doc.classification else "unknown",
                confidence_score=doc.ocr_confidence,
            )
            db.add(item)
            doc.status = DocumentStatus.REVIEW_REQUIRED
