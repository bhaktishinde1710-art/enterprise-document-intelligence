import time
from typing import Any, Dict, List, Optional

from app.services.extraction.base import BaseExtractor
from app.services.extraction.contract.base import (
    ContractExtractionResult,
    ExtractedClause,
    ExtractedParty,
)
from app.services.extraction.contract.clause_detector import ClauseDetector
from app.services.extraction.contract.confidence import ContractConfidenceScorer
from app.services.extraction.contract.metadata_extractor import ContractMetadataExtractor
from app.services.extraction.invoice.base import ExtractedFieldValue
from app.services.layout.models import DocumentLayoutResult, KeyValuePair, LayoutElement
from app.services.ocr.models import OCRDocumentResult


class ContractExtractor(BaseExtractor):
    """
    Modular Contract Intelligence extraction engine.
    Extracts contract metadata, contracting parties, commercial terms, and key clauses
    using layout spatial analysis, section heading boundaries, and semantic context.
    """

    def extract(
        self,
        ocr_result: OCRDocumentResult,
        layout_result: Optional[DocumentLayoutResult] = None,
        **kwargs: Any,
    ) -> ContractExtractionResult:
        start_time = time.perf_counter()

        elements: List[LayoutElement] = []
        key_values: List[KeyValuePair] = []

        if layout_result and layout_result.pages:
            for page in layout_result.pages:
                elements.extend(page.elements)
                key_values.extend(page.key_values)

        # Reconstruct raw document text
        raw_text = getattr(ocr_result, "full_text", "")
        if not raw_text and getattr(ocr_result, "pages", None):
            raw_text = "\n".join(getattr(p, "page_text", getattr(p, "text", "")) for p in ocr_result.pages)

        # 1. Extract Metadata, Parties, Dates, and Commercial Terms
        meta = ContractMetadataExtractor.extract_metadata(
            elements=elements,
            key_values=key_values,
            raw_text=raw_text,
        )

        # 2. Extract Key Contract Clauses
        clauses = ClauseDetector.detect_clauses(
            elements=elements,
            raw_text=raw_text,
        )

        # 3. Compile fields dictionary for confidence evaluation
        fields_dict: Dict[str, Optional[ExtractedFieldValue]] = {
            "contract_title": meta["contract_title"],
            "contract_type": meta["contract_type"],
            "contract_number": meta["contract_number"],
            "effective_date": meta["effective_date"],
            "expiration_date": meta["expiration_date"],
            "renewal_date": meta["renewal_date"],
            "notice_period": meta["notice_period"],
            "governing_law": meta["governing_law"],
            "jurisdiction": meta["jurisdiction"],
            "contract_value": meta["contract_value"],
            "currency": meta["currency"],
            "payment_terms": meta["payment_terms"],
            "payment_frequency": meta["payment_frequency"],
            "signature_status": meta["signature_status"],
        }

        # 4. Evidence-based Confidence Scoring & Review Evaluation
        overall_conf, field_confs, req_review, rev_reasons, missing_f, warnings = (
            ContractConfidenceScorer.evaluate(
                fields=fields_dict,
                parties=meta["parties"],
                clauses=clauses,
                date_warnings=meta.get("date_warnings"),
            )
        )

        elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

        return ContractExtractionResult(
            document_id=ocr_result.document_id,
            contract_title=meta["contract_title"],
            contract_type=meta["contract_type"],
            contract_number=meta["contract_number"],
            parties=meta["parties"],
            effective_date=meta["effective_date"],
            expiration_date=meta["expiration_date"],
            renewal_date=meta["renewal_date"],
            notice_period=meta["notice_period"],
            notice_period_days=meta["notice_period_days"],
            governing_law=meta["governing_law"],
            jurisdiction=meta["jurisdiction"],
            contract_value=meta["contract_value"],
            currency=meta["currency"],
            payment_terms=meta["payment_terms"],
            payment_frequency=meta["payment_frequency"],
            clauses=clauses,
            signature_status=meta["signature_status"],
            overall_confidence=overall_conf,
            field_confidences=field_confs,
            requires_review=req_review,
            review_reasons=rev_reasons,
            missing_fields=missing_f,
            extraction_warnings=warnings,
            processing_time_ms=elapsed_ms,
        )
