from datetime import date
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.services.extraction.invoice.base import ExtractedFieldValue


class ExtractedParty(BaseModel):
    """Represents an identified contracting party with their designated role."""
    name: str
    role: Optional[str] = None  # e.g., "First Party / Provider", "Second Party / Client", "Customer", "Supplier"
    raw_text: Optional[str] = None
    confidence: float = 0.85
    page_number: int = 1
    bounding_box: Optional[List[float]] = None
    source_method: str = "preamble_entity_match"


class ExtractedClause(BaseModel):
    """
    Encapsulates an extracted contract clause, retaining full verbatim source text,
    risk categorization, and reviewer-attention flags.
    """
    clause_type: str  # TERMINATION, CONFIDENTIALITY, LIABILITY, INDEMNIFICATION, IP, DATA_PROTECTION, DISPUTE, RENEWAL
    clause_text: str  # Verbatim source context
    heading: Optional[str] = None
    confidence: float = 0.85
    risk_level: str = "LOW"  # LOW, MEDIUM, HIGH
    requires_human_attention: bool = False
    page_number: int = 1
    bounding_box: Optional[List[float]] = None
    source_method: str = "section_heading_bounded"
    summary: Optional[str] = None


class ContractExtractionResult(BaseModel):
    """
    Comprehensive structured contract intelligence extraction outcome.
    Stores metadata, commercial terms, critical clauses, and evidence metrics.
    """
    document_id: str

    # Contract Metadata
    contract_title: Optional[ExtractedFieldValue] = None
    contract_type: Optional[ExtractedFieldValue] = None
    contract_number: Optional[ExtractedFieldValue] = None
    parties: List[ExtractedParty] = Field(default_factory=list)
    effective_date: Optional[ExtractedFieldValue] = None
    expiration_date: Optional[ExtractedFieldValue] = None
    renewal_date: Optional[ExtractedFieldValue] = None
    notice_period: Optional[ExtractedFieldValue] = None
    notice_period_days: Optional[int] = None
    governing_law: Optional[ExtractedFieldValue] = None
    jurisdiction: Optional[ExtractedFieldValue] = None

    # Commercial Terms
    contract_value: Optional[ExtractedFieldValue] = None
    currency: Optional[ExtractedFieldValue] = None
    payment_terms: Optional[ExtractedFieldValue] = None
    payment_frequency: Optional[ExtractedFieldValue] = None

    # Important Clauses
    clauses: List[ExtractedClause] = Field(default_factory=list)

    # Operational Metadata
    signature_status: Optional[ExtractedFieldValue] = None  # SIGNED, UNSIGNED, UNKNOWN

    # Quality & Explainability Metrics
    overall_confidence: float = 0.0
    field_confidences: Dict[str, float] = Field(default_factory=dict)
    requires_review: bool = False
    review_reasons: List[str] = Field(default_factory=list)
    missing_fields: List[str] = Field(default_factory=list)
    extraction_warnings: List[str] = Field(default_factory=list)
    processing_time_ms: float = 0.0
