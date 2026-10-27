from typing import Any, Dict, List, Optional, Tuple

from app.core.config import settings
from app.services.extraction.contract.base import ExtractedClause, ExtractedParty
from app.services.extraction.invoice.base import ExtractedFieldValue

CRITICAL_CLAUSE_TYPES = {"TERMINATION", "CONFIDENTIALITY"}
ESSENTIAL_FIELDS = ["contract_title", "parties", "effective_date"]


class ContractConfidenceScorer:
    """
    Evaluates evidence-based confidence metrics, detects missing clauses and fields,
    evaluates chronological dates, and determines human-in-the-loop review routing.
    """

    @classmethod
    def evaluate(
        cls,
        fields: Dict[str, Optional[ExtractedFieldValue]],
        parties: List[ExtractedParty],
        clauses: List[ExtractedClause],
        date_warnings: Optional[List[str]] = None,
    ) -> Tuple[float, Dict[str, float], bool, List[str], List[str], List[str]]:
        """
        Returns:
            overall_confidence: float (0.0 to 1.0)
            field_confidences: Dict[str, float]
            requires_review: bool
            review_reasons: List[str]
            missing_fields: List[str]
            extraction_warnings: List[str]
        """
        field_confs: Dict[str, float] = {}
        missing_fields: List[str] = []
        review_reasons: List[str] = []
        extraction_warnings: List[str] = date_warnings.copy() if date_warnings else []

        # 1. Field-level confidences
        for f_name, f_obj in fields.items():
            if f_obj and f_obj.value is not None:
                field_confs[f_name] = round(f_obj.confidence, 4)
            else:
                field_confs[f_name] = 0.0
                missing_fields.append(f_name)

        # 2. Parties confidence
        if parties:
            avg_party_conf = sum(p.confidence for p in parties) / len(parties)
            field_confs["parties"] = round(avg_party_conf, 4)
            if len(parties) < 2:
                extraction_warnings.append(f"Only 1 contracting party identified ({parties[0].name}); minimum 2 counterparties expected.")
        else:
            field_confs["parties"] = 0.0
            missing_fields.append("parties")

        # 3. Clauses confidence
        if clauses:
            avg_clause_conf = sum(c.confidence for c in clauses) / len(clauses)
            field_confs["clauses"] = round(avg_clause_conf, 4)
        else:
            field_confs["clauses"] = 0.0
            missing_fields.append("clauses")

        # 4. Weighted Overall Confidence
        weights = {
            "contract_title": 0.15,
            "parties": 0.20,
            "effective_date": 0.15,
            "governing_law": 0.10,
            "clauses": 0.25,
            "commercial_terms": 0.15,
        }

        comm_terms_conf = max(
            field_confs.get("contract_value", 0.0),
            field_confs.get("payment_terms", 0.0),
        )

        overall_conf = (
            weights["contract_title"] * field_confs.get("contract_title", 0.0)
            + weights["parties"] * field_confs.get("parties", 0.0)
            + weights["effective_date"] * field_confs.get("effective_date", 0.0)
            + weights["governing_law"] * field_confs.get("governing_law", 0.0)
            + weights["clauses"] * field_confs.get("clauses", 0.0)
            + weights["commercial_terms"] * comm_terms_conf
        )

        overall_conf = round(min(1.0, max(0.0, overall_conf)), 4)

        # 5. Check Review Flags

        # Flag A: Overall Confidence below threshold (0.75)
        conf_threshold = getattr(settings, "CONFIDENCE_THRESHOLD", 0.75)
        if overall_conf < conf_threshold:
            review_reasons.append(
                f"Overall contract extraction confidence ({overall_conf:.1%}) is below enterprise threshold ({conf_threshold:.1%})."
            )

        # Flag B: Essential fields missing
        for ef in ESSENTIAL_FIELDS:
            if ef in missing_fields or field_confs.get(ef, 0.0) < 0.65:
                review_reasons.append(f"Essential contract field '{ef}' has insufficient or missing evidence.")

        # Flag C: Critical clauses missing
        detected_types = {c.clause_type for c in clauses}
        missing_critical_clauses = CRITICAL_CLAUSE_TYPES - detected_types
        if missing_critical_clauses:
            for mc in missing_critical_clauses:
                review_reasons.append(f"Critical clause '{mc}' could not be located in document.")

        # Flag D: Date warnings (e.g. chronological conflict)
        for dw in extraction_warnings:
            if "conflict" in dw.lower() or "precedes" in dw.lower():
                review_reasons.append(dw)

        # Flag E: Unclear or unexecuted signature status
        sig_obj = fields.get("signature_status")
        if sig_obj:
            if sig_obj.value == "UNKNOWN":
                review_reasons.append("Contract signature status is unclear or unverified.")
            elif sig_obj.value == "UNSIGNED":
                review_reasons.append("Contract appears unexecuted with blank signature blocks.")

        # Flag F: High risk clauses requiring human attention
        high_risk_clauses = [c for c in clauses if c.requires_human_attention or c.risk_level == "HIGH"]
        if high_risk_clauses:
            types_str = ", ".join(c.clause_type for c in high_risk_clauses)
            review_reasons.append(f"High-risk clause clauses detected requiring legal attention: {types_str}.")

        requires_review = len(review_reasons) > 0

        return overall_conf, field_confs, requires_review, review_reasons, missing_fields, extraction_warnings
