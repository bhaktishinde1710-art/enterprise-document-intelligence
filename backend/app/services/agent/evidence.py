import json
import logging
from typing import Any, Dict, List, Optional
from app.schemas.agent import CitationType, DocumentCitation

logger = logging.getLogger("enterprise_document_intelligence.agent.evidence")


class EvidenceCollector:
    """
    Tracks, verifies, and formats factual evidence and source citations during agent turns.
    Enforces distinct epistemological tiers (Verified Source Facts vs Deterministic Results vs Recommendations).
    """

    def __init__(self):
        self._citations: List[DocumentCitation] = []
        self._warnings: List[str] = []

    @property
    def citations(self) -> List[DocumentCitation]:
        return list(self._citations)

    @property
    def warnings(self) -> List[str]:
        return list(self._warnings)

    def record_verified_fact(
        self,
        document_id: str,
        filename: Optional[str] = None,
        field_name: Optional[str] = None,
        snippet: Optional[str] = None,
        page_number: Optional[int] = None,
        bounding_box: Optional[List[float]] = None,
        confidence: Optional[float] = None,
    ) -> DocumentCitation:
        citation = DocumentCitation(
            citation_type=CitationType.VERIFIED_SOURCE_FACT,
            document_id=str(document_id),
            filename=filename,
            page_number=page_number,
            field_name=field_name,
            bounding_box=bounding_box,
            snippet=snippet,
            confidence=confidence,
        )
        self._citations.append(citation)
        return citation

    def record_validation_result(
        self,
        document_id: str,
        rule_id: str,
        status: str,
        details: Optional[str] = None,
        field_name: Optional[str] = None,
    ) -> DocumentCitation:
        snippet_text = f"Rule: {rule_id} -> {status}. {details or ''}".strip()
        citation = DocumentCitation(
            citation_type=CitationType.DETERMINISTIC_VALIDATION_RESULT,
            document_id=str(document_id),
            field_name=field_name or rule_id,
            snippet=snippet_text,
            confidence=1.0,
        )
        self._citations.append(citation)
        return citation

    def record_recommendation(
        self,
        document_id: str,
        recommendation: str,
        field_name: Optional[str] = None,
    ) -> DocumentCitation:
        citation = DocumentCitation(
            citation_type=CitationType.RECOMMENDATION_AWAITING_REVIEW,
            document_id=str(document_id),
            field_name=field_name,
            snippet=recommendation,
        )
        self._citations.append(citation)
        return citation

    def record_conflict_warning(self, field_name: str, val_a: Any, val_b: Any, doc_id: Optional[str] = None) -> None:
        warning = f"Conflicting source values detected for '{field_name}' in doc {doc_id or 'unknown'}: '{val_a}' vs '{val_b}'."
        logger.warning(warning)
        self._warnings.append(warning)

    def record_missing_evidence_warning(self, field_name: str, doc_id: Optional[str] = None) -> None:
        warning = f"Missing verifiable evidence for required field '{field_name}' in document {doc_id or 'unknown'}."
        logger.info(warning)
        self._warnings.append(warning)

    def format_citation_summary_markdown(self) -> str:
        """Renders evidence grounding and epistemic status in clear GitHub-flavored markdown."""
        if not self._citations and not self._warnings:
            return ""

        parts = ["\n\n### 📑 Source Evidence & Grounding"]

        if self._warnings:
            parts.append("\n> [!WARNING] **Evidence Conflicts & Missing Data**")
            for w in self._warnings:
                parts.append(f"> - {w}")

        facts = [c for c in self._citations if c.citation_type == CitationType.VERIFIED_SOURCE_FACT]
        if facts:
            parts.append("\n**Verified Source Facts:**")
            for f in facts:
                page_str = f"Page {f.page_number}" if f.page_number else "Page 1"
                conf_str = f" ({f.confidence * 100:.1f}% conf)" if f.confidence else ""
                snippet_str = f': *"{f.snippet}"*' if f.snippet else ""
                parts.append(f"- **Doc `{f.document_id}`** ({page_str}){conf_str}: Field `{f.field_name or 'Source'}`{snippet_str}")

        validations = [c for c in self._citations if c.citation_type == CitationType.DETERMINISTIC_VALIDATION_RESULT]
        if validations:
            parts.append("\n**Deterministic Validation & Reconciliation Rules:**")
            for v in validations:
                parts.append(f"- **Doc `{v.document_id}`**: {v.snippet}")

        recs = [c for c in self._citations if c.citation_type == CitationType.RECOMMENDATION_AWAITING_REVIEW]
        if recs:
            parts.append("\n**Recommendations Awaiting Human Sign-Off:**")
            for r in recs:
                parts.append(f"- **Doc `{r.document_id}`**: {r.snippet}")

        return "\n".join(parts)
