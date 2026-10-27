from datetime import datetime, date
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator, model_validator


class SearchRequest(BaseModel):
    """Structured request body for enterprise document search."""
    query: Optional[str] = Field(None, max_length=500, description="Full-text search keywords across OCR text, filenames, metadata, and extracted fields")
    q: Optional[str] = Field(None, max_length=500, description="Shorthand alias for query")
    document_type: Optional[str] = Field(None, description="Filter by document type ('invoice', 'contract', 'form', 'unknown', 'all')")
    status: Optional[str] = Field(None, description="Filter by document processing status")
    review_status: Optional[str] = Field(None, description="Filter by human-in-the-loop review status ('PENDING', 'IN_REVIEW', 'APPROVED', 'REJECTED')")
    vendor_name: Optional[str] = Field(None, max_length=255, description="Filter invoices by vendor name")
    counterparty: Optional[str] = Field(None, max_length=255, description="Filter contracts by party/counterparty name")
    person_name: Optional[str] = Field(None, max_length=255, description="Filter forms or contracts by individual person name")
    has_pii: Optional[bool] = Field(None, description="Filter by presence of detected PII")
    pii_status: Optional[str] = Field(None, description="Filter by PII detection status")
    is_overdue: Optional[bool] = Field(None, description="Filter overdue invoices")
    is_expired: Optional[bool] = Field(None, description="Filter expired contracts")
    min_amount: Optional[float] = Field(None, ge=0, description="Minimum monetary amount (invoice total_amount or contract contract_value)")
    max_amount: Optional[float] = Field(None, ge=0, description="Maximum monetary amount")
    currency: Optional[str] = Field(None, max_length=10, description="Currency filter (e.g., INR, USD, EUR, GBP)")
    min_confidence: Optional[float] = Field(None, ge=0.0, le=1.0, description="Minimum confidence score threshold")
    max_confidence: Optional[float] = Field(None, ge=0.0, le=1.0, description="Maximum confidence score threshold")
    created_from: Optional[datetime] = Field(None, description="Earliest document upload timestamp")
    created_to: Optional[datetime] = Field(None, description="Latest document upload timestamp")
    date_from: Optional[date] = Field(None, description="Earliest business date (invoice_date, effective_date, form_date)")
    date_to: Optional[date] = Field(None, description="Latest business date")
    due_date_from: Optional[date] = Field(None, description="Earliest invoice due date")
    due_date_to: Optional[date] = Field(None, description="Latest invoice due date")
    expiration_from: Optional[date] = Field(None, description="Earliest contract expiration date")
    expiration_to: Optional[date] = Field(None, description="Latest contract expiration date")
    page: int = Field(1, ge=1, description="Page number starting at 1")
    page_size: int = Field(20, ge=1, le=100, description="Number of results per page (max 100)")
    sort_by: str = Field("created_at", description="Sort field ('created_at', 'original_filename', 'amount', 'date', 'confidence')")
    sort_order: str = Field("desc", description="Sort order ('asc' or 'desc')")

    @model_validator(mode="before")
    @classmethod
    def sync_query_and_q(cls, values: Any) -> Any:
        if isinstance(values, dict):
            q_val = values.get("q")
            query_val = values.get("query")
            
            # Normalize strings (strip whitespace, empty string to None)
            if isinstance(q_val, str):
                q_val = q_val.strip() or None
            if isinstance(query_val, str):
                query_val = query_val.strip() or None

            final_q = query_val or q_val
            values["query"] = final_q
            values["q"] = final_q
        return values

    @field_validator("sort_by")
    @classmethod
    def validate_sort_by(cls, v: str) -> str:
        allowed = {"created_at", "original_filename", "amount", "date", "confidence"}
        cleaned = v.lower().strip()
        if cleaned not in allowed:
            return "created_at"
        return cleaned

    @field_validator("sort_order")
    @classmethod
    def validate_sort_order(cls, v: str) -> str:
        cleaned = v.lower().strip()
        return "asc" if cleaned == "asc" else "desc"


class SearchResultItem(BaseModel):
    """Represents a single matching document in search results."""
    id: int
    document_id: str
    original_filename: str
    filename: str
    file_type: str
    file_size_bytes: int
    status: str
    document_type: str
    confidence: Optional[float] = None
    created_at: datetime
    uploader_id: Optional[int] = None
    has_pii: bool = False
    pii_status: Optional[str] = None
    matched_fields: List[str] = []
    snippet: Optional[str] = None
    link_url: str
    
    # Direct business fields
    vendor_name: Optional[str] = None
    customer_name: Optional[str] = None
    contract_title: Optional[str] = None
    parties: Optional[str] = None
    person_name: Optional[str] = None
    organization_name: Optional[str] = None
    amount: Optional[float] = None
    currency: Optional[str] = None
    business_date: Optional[date] = None
    due_date: Optional[date] = None
    expiration_date: Optional[date] = None
    review_status: Optional[str] = None

    domain_data: Dict[str, Any] = {}

    model_config = {"from_attributes": True}


class SearchResponse(BaseModel):
    """Paginated search response containing matching documents and metadata."""
    total: int
    page: int
    page_size: int
    total_pages: int
    items: List[SearchResultItem]
    query: Optional[str] = None
    applied_filters: Dict[str, Any] = {}
    search_latency_ms: float = 0.0


class SearchFacetsResponse(BaseModel):
    """Aggregated facet metrics for search filtering."""
    total_documents: int
    document_types: Dict[str, int] = {}
    statuses: Dict[str, int] = {}
    currencies: List[str] = []
    min_amount: Optional[float] = None
    max_amount: Optional[float] = None

    @property
    def amount_range(self) -> Dict[str, Optional[float]]:
        return {"min": self.min_amount, "max": self.max_amount}
