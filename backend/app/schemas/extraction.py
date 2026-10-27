from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict


class ExtractedFieldResponse(BaseModel):
    id: int
    document_id: int
    field_name: str
    field_value: Optional[str] = None
    raw_value: Optional[str] = None
    data_type: str = "string"
    confidence: float
    page_number: int = 1
    bounding_box: Optional[str] = None
    is_corrected: bool = False
    corrected_value: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InvoiceLineItemResponse(BaseModel):
    id: int
    invoice_id: int
    line_number: int
    description: str
    quantity: float
    unit_price: Optional[float] = None
    line_total: Optional[float] = None
    tax_rate: Optional[float] = None

    model_config = ConfigDict(from_attributes=True)


class InvoiceDetailsResponse(BaseModel):
    id: int
    document_id: int
    invoice_number: Optional[str] = None
    vendor_name: Optional[str] = None
    vendor_address: Optional[str] = None
    customer_name: Optional[str] = None
    customer_address: Optional[str] = None
    invoice_date: Optional[date] = None
    due_date: Optional[date] = None
    subtotal: Optional[float] = None
    tax_amount: Optional[float] = None
    total_amount: Optional[float] = None
    currency: str = "INR"
    payment_terms: Optional[str] = None
    is_overdue: bool = False
    line_items: List[InvoiceLineItemResponse] = []

    model_config = ConfigDict(from_attributes=True)


class ContractClauseResponse(BaseModel):
    id: int
    contract_id: int
    clause_type: str
    clause_text: str
    confidence: Optional[float] = None
    requires_human_attention: bool = False
    risk_level: str = "LOW"
    page_number: Optional[int] = 1
    bounding_box: Optional[str] = None
    source_method: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ContractPartyItem(BaseModel):
    name: str
    role: Optional[str] = None
    raw_text: Optional[str] = None
    confidence: float = 0.85


class ContractDetailsResponse(BaseModel):
    id: int
    document_id: int
    contract_title: Optional[str] = None
    contract_type: Optional[str] = None
    contract_number: Optional[str] = None
    parties: Optional[str] = None
    effective_date: Optional[date] = None
    expiration_date: Optional[date] = None
    renewal_date: Optional[date] = None
    notice_period: Optional[str] = None
    notice_period_days: Optional[int] = None
    governing_law: Optional[str] = None
    jurisdiction: Optional[str] = None

    # Commercial Terms
    contract_value: Optional[float] = None
    currency: Optional[str] = "USD"
    payment_terms: Optional[str] = None
    payment_frequency: Optional[str] = None

    # Core Clause Terms
    termination_terms: Optional[str] = None
    confidentiality_terms: Optional[str] = None
    liability_terms: Optional[str] = None
    indemnification_terms: Optional[str] = None
    intellectual_property_terms: Optional[str] = None
    data_protection_terms: Optional[str] = None
    dispute_resolution_terms: Optional[str] = None
    renewal_terms: Optional[str] = None

    # Operational Metadata
    signature_status: Optional[str] = "UNKNOWN"
    contract_summary: Optional[str] = None
    is_expired: bool = False
    clauses: List[ContractClauseResponse] = []

    model_config = ConfigDict(from_attributes=True)


class ContractExtractionResponse(BaseModel):
    document_id: str
    status: str
    contract_details: Optional[ContractDetailsResponse] = None
    clauses: List[ContractClauseResponse] = []
    extracted_fields: List[ExtractedFieldResponse] = []
    parties_detail: List[ContractPartyItem] = []
    field_confidence: Dict[str, float] = {}
    overall_confidence: float = 0.0
    requires_review: bool = False
    review_reasons: List[str] = []
    missing_fields: List[str] = []
    extraction_warnings: List[str] = []
    extraction_latency_ms: float = 0.0
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FormFieldItemResponse(BaseModel):
    id: Optional[int] = None
    field_label: str
    field_value: Optional[str] = None
    raw_value: Optional[str] = None
    field_type: str = "text"
    is_required: bool = False
    completion_status: str = "FILLED"
    confidence: float = 1.0
    page_number: int = 1
    bounding_box: Optional[List[float]] = None
    extraction_method: str = "spatial_proximity"

    model_config = ConfigDict(from_attributes=True)


class FormDetailsResponse(BaseModel):
    id: int
    document_id: int
    form_name: Optional[str] = None
    form_type: Optional[str] = None
    form_number: Optional[str] = None
    organization_name: Optional[str] = None
    form_date: Optional[date] = None
    submission_deadline: Optional[date] = None
    reference_number: Optional[str] = None
    person_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    department: Optional[str] = None
    designation: Optional[str] = None
    field_count: int = 0
    missing_field_count: int = 0
    completion_status: str = "COMPLETE"
    overall_confidence: float = 0.0
    dates: Optional[str] = None
    raw_form_data: Optional[str] = None
    missing_fields: List[str] = []
    unreadable_fields: List[str] = []
    unmapped_fields: List[str] = []
    extraction_warnings: List[str] = []
    fields: List[FormFieldItemResponse] = []

    model_config = ConfigDict(from_attributes=True)


class FormExtractionResponse(BaseModel):
    document_id: str
    status: str
    form_details: Optional[FormDetailsResponse] = None
    structured_fields: List[FormFieldItemResponse] = []
    extracted_fields: List[ExtractedFieldResponse] = []
    field_confidence: Dict[str, float] = {}
    overall_confidence: float = 0.0
    completion_status: str = "COMPLETE"
    requires_review: bool = False
    review_reasons: List[str] = []
    missing_fields: List[str] = []
    unreadable_fields: List[str] = []
    unmapped_fields: List[str] = []
    extraction_warnings: List[str] = []
    extraction_latency_ms: float = 0.0
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InvoiceExtractionResponse(BaseModel):
    document_id: str
    status: str
    invoice_details: Optional[InvoiceDetailsResponse] = None
    line_items: List[InvoiceLineItemResponse] = []
    extracted_fields: List[ExtractedFieldResponse] = []
    field_confidence: Dict[str, float] = {}
    overall_confidence: float = 0.0
    requires_review: bool = False
    review_reasons: List[str] = []
    extraction_latency_ms: float = 0.0
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

