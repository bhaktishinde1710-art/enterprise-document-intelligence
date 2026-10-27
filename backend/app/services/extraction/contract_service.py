import json
import logging
import time
from datetime import date, datetime, timezone
from typing import Optional, List
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.audit import AuditLog
from app.models.document import Document, DocumentOCRResult, DocumentStatus, DocumentType
from app.models.extraction import ExtractedField
from app.models.contract import ContractDetails, ContractClause
from app.schemas.extraction import (
    ContractClauseResponse,
    ContractDetailsResponse,
    ContractExtractionResponse,
    ContractPartyItem,
    ExtractedFieldResponse,
)
from app.services.extraction.contract.extractor import ContractExtractor
from app.services.extraction.invoice.preprocessing import parse_date_to_iso
from app.services.layout.models import DocumentLayoutResult
from app.services.layout.service import get_layout_service
from app.services.ocr.models import OCRDocumentResult, OCRPageResult, OCRTextElement

logger = logging.getLogger("enterprise_document_intelligence.extraction.contract")


class ContractExtractionService:
    """
    High-level business service orchestrating Contract Intelligence & Information Extraction:
    1. Enforces classification gate (must be classified as CONTRACT).
    2. Enforces OCR processing prerequisite.
    3. Auto-executes or loads spatial layout analysis.
    4. Executes ContractExtractor pipeline.
    5. Persists ContractDetails, ContractClauses, and ExtractedFields with provenance.
    6. Records immutable AuditLog and updates Document status.
    """

    def __init__(self, extractor: Optional[ContractExtractor] = None):
        self.extractor = extractor or ContractExtractor()

    def extract_contract(
        self,
        db: Session,
        document_id: str,
        user_id: int,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> ContractExtractionResponse:
        start_time = time.perf_counter()

        # 1. Fetch Document
        doc = db.query(Document).filter(
            (Document.document_id == document_id)
            | (Document.id == int(document_id) if document_id.isdigit() else False)
        ).first()

        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )

        # 2. Classification Gate Defense: Must be CONTRACT
        pred_type = None
        if doc.classification and doc.classification.predicted_type:
            pred_type = doc.classification.predicted_type
        elif doc.classification and doc.classification.predicted_class:
            pred_type = doc.classification.predicted_class.lower()

        if not pred_type or pred_type.lower() != "contract":
            current_cls = pred_type.upper() if pred_type else "UNCLASSIFIED"
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Document classification prerequisite failed: Document must be classified as 'CONTRACT' "
                    f"before contract extraction can proceed. Current classification: '{current_cls}'."
                ),
            )

        # 3. OCR Prerequisite
        ocr_row_count = db.query(DocumentOCRResult).filter(DocumentOCRResult.document_id == doc.id).count()
        if not doc.ocr_raw_text and ocr_row_count == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Document '{doc.document_id}' has not undergone OCR processing. Run OCR first.",
            )

        # 4. Layout Prerequisite: Auto-run or load layout
        layout_service = get_layout_service()
        if not doc.layout or not doc.layout.layout_data:
            logger.info("Layout analysis missing for %s. Executing layout analysis now.", doc.document_id)
            layout_service.analyze_document(db=db, document_id=doc.document_id, user_id=user_id)
            db.refresh(doc)

        layout_result: Optional[DocumentLayoutResult] = None
        if doc.layout and doc.layout.layout_data:
            try:
                layout_result = DocumentLayoutResult.model_validate_json(doc.layout.layout_data)
            except Exception as e:
                logger.warning("Failed to deserialize layout_data for %s: %s", doc.document_id, e)

        # 5. Load OCR Structure
        ocr_result = self._load_ocr_result(db, doc)

        # 6. Set Document Status to EXTRACTION_PROCESSING
        doc.status = DocumentStatus.EXTRACTION_PROCESSING
        db.commit()

        try:
            # 7. Execute Contract Extraction
            result = self.extractor.extract(ocr_result=ocr_result, layout_result=layout_result)

            # 8. Persist Database Records (Idempotent: clean previous contract extractions)
            existing_con = db.query(ContractDetails).filter(ContractDetails.document_id == doc.id).first()
            if existing_con:
                db.delete(existing_con)

            db.query(ExtractedField).filter(ExtractedField.document_id == doc.id).delete()
            db.flush()

            # Date conversions
            eff_date_obj: Optional[date] = None
            if result.effective_date and result.effective_date.value:
                parsed = parse_date_to_iso(str(result.effective_date.value))
                if parsed:
                    eff_date_obj = parsed[1]

            exp_date_obj: Optional[date] = None
            if result.expiration_date and result.expiration_date.value:
                parsed = parse_date_to_iso(str(result.expiration_date.value))
                if parsed:
                    exp_date_obj = parsed[1]

            ren_date_obj: Optional[date] = None
            if result.renewal_date and result.renewal_date.value:
                parsed = parse_date_to_iso(str(result.renewal_date.value))
                if parsed:
                    ren_date_obj = parsed[1]

            # Serialize parties list to JSON
            parties_json = json.dumps([p.model_dump() for p in result.parties])

            # Map clauses into direct terms columns
            clauses_by_type = {c.clause_type: c.clause_text for c in result.clauses}

            # Create ContractDetails
            con_details = ContractDetails(
                document_id=doc.id,
                contract_title=str(result.contract_title.value) if result.contract_title else None,
                contract_type=str(result.contract_type.value) if result.contract_type else None,
                contract_number=str(result.contract_number.value) if result.contract_number else None,
                parties=parties_json,
                effective_date=eff_date_obj,
                expiration_date=exp_date_obj,
                renewal_date=ren_date_obj,
                notice_period=str(result.notice_period.value) if result.notice_period else None,
                notice_period_days=result.notice_period_days,
                governing_law=str(result.governing_law.value) if result.governing_law else None,
                jurisdiction=str(result.jurisdiction.value) if result.jurisdiction else None,
                contract_value=float(result.contract_value.value) if result.contract_value and result.contract_value.value is not None else None,
                currency=str(result.currency.value) if result.currency and result.currency.value else "USD",
                payment_terms=str(result.payment_terms.value) if result.payment_terms else None,
                payment_frequency=str(result.payment_frequency.value) if result.payment_frequency else None,
                termination_terms=clauses_by_type.get("TERMINATION"),
                confidentiality_terms=clauses_by_type.get("CONFIDENTIALITY"),
                liability_terms=clauses_by_type.get("LIABILITY"),
                indemnification_terms=clauses_by_type.get("INDEMNIFICATION"),
                intellectual_property_terms=clauses_by_type.get("INTELLECTUAL_PROPERTY"),
                data_protection_terms=clauses_by_type.get("DATA_PROTECTION"),
                dispute_resolution_terms=clauses_by_type.get("DISPUTE_RESOLUTION"),
                renewal_terms=clauses_by_type.get("RENEWAL"),
                signature_status=str(result.signature_status.value) if result.signature_status else "UNKNOWN",
                is_expired=False,
            )
            db.add(con_details)
            db.flush()

            # Create ContractClause rows
            db_clauses = []
            for c in result.clauses:
                c_entry = ContractClause(
                    contract_id=con_details.id,
                    clause_type=c.clause_type,
                    clause_text=c.clause_text,
                    confidence=c.confidence,
                    requires_human_attention=c.requires_human_attention,
                    risk_level=c.risk_level,
                    page_number=c.page_number,
                    bounding_box=json.dumps(c.bounding_box) if c.bounding_box else None,
                    source_method=c.source_method,
                )
                db.add(c_entry)
                db_clauses.append(c_entry)

            # Create ExtractedField rows for auditability & explainability
            field_mappings = [
                ("contract_title", result.contract_title),
                ("contract_type", result.contract_type),
                ("contract_number", result.contract_number),
                ("effective_date", result.effective_date),
                ("expiration_date", result.expiration_date),
                ("renewal_date", result.renewal_date),
                ("notice_period", result.notice_period),
                ("governing_law", result.governing_law),
                ("jurisdiction", result.jurisdiction),
                ("contract_value", result.contract_value),
                ("currency", result.currency),
                ("payment_terms", result.payment_terms),
                ("payment_frequency", result.payment_frequency),
                ("signature_status", result.signature_status),
            ]

            db_extracted_fields = []
            for fname, fval in field_mappings:
                if fval and fval.value is not None:
                    ef = ExtractedField(
                        document_id=doc.id,
                        field_name=fname,
                        field_value=str(fval.value),
                        raw_value=str(fval.raw_value) if fval.raw_value else str(fval.value),
                        data_type=fval.data_type,
                        confidence=round(fval.confidence, 4),
                        page_number=fval.page_number,
                        bounding_box=json.dumps(fval.bounding_box) if fval.bounding_box else None,
                    )
                    db.add(ef)
                    db_extracted_fields.append(ef)

            # Update Document state
            doc.status = (
                DocumentStatus.REVIEW_REQUIRED
                if result.requires_review
                else DocumentStatus.EXTRACTION_COMPLETED
            )
            elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
            doc.processing_latency_ms = elapsed_ms

            # 9. Audit Logging
            audit_entry = AuditLog(
                user_id=user_id,
                action="CONTRACT_EXTRACTION_SUCCESS",
                resource_type="document",
                resource_id=str(doc.id),
                details=json.dumps({
                    "document_id": doc.document_id,
                    "overall_confidence": result.overall_confidence,
                    "clauses_count": len(result.clauses),
                    "parties_count": len(result.parties),
                    "requires_review": result.requires_review,
                    "review_reasons": result.review_reasons,
                    "missing_fields": result.missing_fields,
                    "warnings": result.extraction_warnings,
                    "latency_ms": elapsed_ms,
                }),
                ip_address=client_ip,
                user_agent=user_agent,
            )
            db.add(audit_entry)
            db.commit()

            return self._build_response(
                doc=doc,
                con_details=con_details,
                clauses=db_clauses,
                extracted_fields=db_extracted_fields,
                parties=result.parties,
                overall_confidence=result.overall_confidence,
                field_confidences=result.field_confidences,
                requires_review=result.requires_review,
                review_reasons=result.review_reasons,
                missing_fields=result.missing_fields,
                extraction_warnings=result.extraction_warnings,
                latency_ms=elapsed_ms,
            )

        except HTTPException:
            db.rollback()
            raise
        except Exception as exc:
            db.rollback()
            logger.error("Contract extraction failed for %s: %s", doc.document_id, exc, exc_info=True)
            doc.status = DocumentStatus.EXTRACTION_FAILED
            db.commit()

            audit_err = AuditLog(
                user_id=user_id,
                action="CONTRACT_EXTRACTION_FAILED",
                resource_type="document",
                resource_id=doc.id,
                details=json.dumps({"document_id": doc.document_id, "error": str(exc)}),
                ip_address=client_ip,
                user_agent=user_agent,
            )
            db.add(audit_err)
            db.commit()

            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Contract information extraction failed: {str(exc)}",
            )

    def get_contract(
        self,
        db: Session,
        document_id: str,
        user_id: int,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> ContractExtractionResponse:
        """Retrieves stored contract extraction details, clauses, and field provenance."""
        doc = db.query(Document).filter(
            (Document.document_id == document_id)
            | (Document.id == int(document_id) if document_id.isdigit() else False)
        ).first()

        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )

        con_details = db.query(ContractDetails).filter(ContractDetails.document_id == doc.id).first()
        if not con_details:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No contract extraction results found for document '{document_id}'. Run extraction first.",
            )

        clauses = db.query(ContractClause).filter(ContractClause.contract_id == con_details.id).all()
        extracted_fields = db.query(ExtractedField).filter(ExtractedField.document_id == doc.id).all()

        # Parse parties from JSON
        parties_data: List[ContractPartyItem] = []
        if con_details.parties:
            try:
                raw_p = json.loads(con_details.parties)
                parties_data = [ContractPartyItem.model_validate(p) for p in raw_p]
            except Exception:
                pass

        # Compute field confidences from extracted fields
        field_confs = {ef.field_name: ef.confidence for ef in extracted_fields}
        overall_conf = (
            sum(field_confs.values()) / max(len(field_confs), 1)
            if field_confs
            else 0.85
        )
        requires_review = doc.status == DocumentStatus.REVIEW_REQUIRED

        return self._build_response(
            doc=doc,
            con_details=con_details,
            clauses=clauses,
            extracted_fields=extracted_fields,
            parties=parties_data,
            overall_confidence=round(overall_conf, 4),
            field_confidences=field_confs,
            requires_review=requires_review,
            review_reasons=["Review required status recorded on document."] if requires_review else [],
            missing_fields=[],
            extraction_warnings=[],
            latency_ms=doc.processing_latency_ms or 0.0,
        )

    def _build_response(
        self,
        doc: Document,
        con_details: ContractDetails,
        clauses: list,
        extracted_fields: list,
        parties: list,
        overall_confidence: float,
        field_confidences: dict,
        requires_review: bool,
        review_reasons: list,
        missing_fields: list,
        extraction_warnings: list,
        latency_ms: float,
    ) -> ContractExtractionResponse:
        clauses_resp = [
            ContractClauseResponse(
                id=c.id,
                contract_id=c.contract_id,
                clause_type=c.clause_type,
                clause_text=c.clause_text,
                confidence=c.confidence,
                requires_human_attention=c.requires_human_attention,
                risk_level=c.risk_level,
                page_number=getattr(c, "page_number", 1) or 1,
                bounding_box=getattr(c, "bounding_box", None),
                source_method=getattr(c, "source_method", "heuristic"),
            )
            for c in clauses
        ]

        details_resp = ContractDetailsResponse(
            id=con_details.id,
            document_id=con_details.document_id,
            contract_title=con_details.contract_title,
            contract_type=con_details.contract_type,
            contract_number=con_details.contract_number,
            parties=con_details.parties,
            effective_date=con_details.effective_date,
            expiration_date=con_details.expiration_date,
            renewal_date=con_details.renewal_date,
            notice_period=con_details.notice_period,
            notice_period_days=con_details.notice_period_days,
            governing_law=con_details.governing_law,
            jurisdiction=con_details.jurisdiction,
            contract_value=float(con_details.contract_value) if con_details.contract_value is not None else None,
            currency=con_details.currency or "USD",
            payment_terms=con_details.payment_terms,
            payment_frequency=con_details.payment_frequency,
            termination_terms=con_details.termination_terms,
            confidentiality_terms=con_details.confidentiality_terms,
            liability_terms=con_details.liability_terms,
            indemnification_terms=con_details.indemnification_terms,
            intellectual_property_terms=con_details.intellectual_property_terms,
            data_protection_terms=con_details.data_protection_terms,
            dispute_resolution_terms=con_details.dispute_resolution_terms,
            renewal_terms=con_details.renewal_terms,
            signature_status=con_details.signature_status,
            contract_summary=con_details.contract_summary,
            is_expired=con_details.is_expired,
            clauses=clauses_resp,
        )

        fields_resp = [
            ExtractedFieldResponse(
                id=ef.id,
                document_id=ef.document_id,
                field_name=ef.field_name,
                field_value=ef.field_value,
                raw_value=ef.raw_value,
                data_type=ef.data_type,
                confidence=ef.confidence,
                page_number=ef.page_number,
                bounding_box=ef.bounding_box,
                is_corrected=ef.is_corrected,
                corrected_value=ef.corrected_value,
                created_at=ef.created_at,
            )
            for ef in extracted_fields
        ]

        parties_detail_resp = [
            ContractPartyItem(
                name=p.name,
                role=p.role,
                raw_text=getattr(p, "raw_text", None),
                confidence=getattr(p, "confidence", 0.85),
            )
            for p in parties
        ]

        return ContractExtractionResponse(
            document_id=doc.document_id,
            status=doc.status.value,
            contract_details=details_resp,
            clauses=clauses_resp,
            extracted_fields=fields_resp,
            parties_detail=parties_detail_resp,
            field_confidence=field_confidences,
            overall_confidence=overall_confidence,
            requires_review=requires_review,
            review_reasons=review_reasons,
            missing_fields=missing_fields,
            extraction_warnings=extraction_warnings,
            extraction_latency_ms=latency_ms,
            created_at=datetime.now(timezone.utc),
        )

    def _load_ocr_result(self, db: Session, doc: Document) -> OCRDocumentResult:
        ocr_rows = (
            db.query(DocumentOCRResult)
            .filter(DocumentOCRResult.document_id == doc.id)
            .order_by(DocumentOCRResult.page_number)
            .all()
        )

        pages_dict = {}
        for row in ocr_rows:
            p_num = row.page_number
            if p_num not in pages_dict:
                pages_dict[p_num] = []

            try:
                box = json.loads(row.bounding_box)
            except Exception:
                box = [0.0, 0.0, 100.0, 20.0]

            elem = OCRTextElement(
                text=row.text,
                confidence=row.confidence,
                bbox=box,
                page_number=p_num,
            )
            pages_dict[p_num].append(elem)

        pages = []
        if pages_dict:
            for p_num in sorted(pages_dict.keys()):
                elems = pages_dict[p_num]
                page_text = "\n".join(e.text for e in elems)
                avg_c = sum(e.confidence for e in elems) / len(elems) if elems else 0.9
                pages.append(
                    OCRPageResult(
                        page_number=p_num,
                        width=1000,
                        height=1000,
                        elements=elems,
                        page_text=page_text,
                        average_confidence=avg_c,
                    )
                )
        else:
            raw_t = doc.ocr_raw_text or ""
            elem = OCRTextElement(
                text=raw_t,
                confidence=doc.ocr_confidence or 0.85,
                bbox=[0.0, 0.0, 1000.0, 1000.0],
                page_number=1,
            )
            pages.append(
                OCRPageResult(
                    page_number=1,
                    width=1000,
                    height=1000,
                    elements=[elem],
                    page_text=raw_t,
                    average_confidence=doc.ocr_confidence or 0.85,
                )
            )

        return OCRDocumentResult(
            document_id=doc.document_id,
            status="OCR_COMPLETED",
            full_text=doc.ocr_raw_text or "\n".join(p.page_text for p in pages),
            page_count=len(pages),
            average_confidence=doc.ocr_confidence or 0.88,
            processing_time_ms=doc.ocr_processing_time_ms or 0.0,
            ocr_engine="PaddleOCR",
            ocr_engine_version="2.7.3",
            pages=pages,
        )


_contract_extraction_service: Optional[ContractExtractionService] = None


def get_contract_extraction_service() -> ContractExtractionService:
    global _contract_extraction_service
    if _contract_extraction_service is None:
        _contract_extraction_service = ContractExtractionService()
    return _contract_extraction_service
