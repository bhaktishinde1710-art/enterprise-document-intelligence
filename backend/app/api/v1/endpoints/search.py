from datetime import datetime, date
from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.core.rbac import Permission
from app.api.deps import require_permissions
from app.core.tenant import get_tenant_context, TenantContext
from app.models.user import User
from app.schemas.search import (
    SearchRequest,
    SearchResponse,
    SearchFacetsResponse,
)
from app.services.search.service import SearchService

router = APIRouter()
search_service = SearchService()


@router.post(
    "",
    response_model=SearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Enterprise Document Search (Structured Body)",
    description="Full-text keywords and multi-attribute filters across invoices, contracts, forms, and OCR text with role scoping.",
)
def search_documents_post(
    request: SearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.SEARCH_DOCUMENTS)),
    tenant_context: TenantContext = Depends(get_tenant_context),
) -> SearchResponse:
    return search_service.execute_search(request, current_user, db, tenant_id=tenant_context.tenant_id)


@router.get(
    "",
    response_model=SearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Enterprise Document Search (Query Parameters)",
    description="GET endpoint supporting URL query parameters for full-text search, type filtering, numeric bounds, and dates.",
)
def search_documents_get(
    q: Optional[str] = Query(None, description="Full-text keyword query"),
    document_type: Optional[str] = Query(None, description="Filter by document type ('invoice', 'contract', 'form', 'all')"),
    status: Optional[str] = Query(None, description="Filter by document processing status"),
    review_status: Optional[str] = Query(None, description="Filter by review status ('PENDING', 'IN_REVIEW', 'APPROVED', 'REJECTED')"),
    vendor_name: Optional[str] = Query(None, description="Filter by invoice vendor name"),
    counterparty: Optional[str] = Query(None, description="Filter by contract counterparty/party"),
    person_name: Optional[str] = Query(None, description="Filter by individual applicant/person name"),
    has_pii: Optional[bool] = Query(None, description="Filter by detected PII presence"),
    pii_status: Optional[str] = Query(None, description="Filter by PII detection status"),
    is_overdue: Optional[bool] = Query(None, description="Filter overdue invoices"),
    is_expired: Optional[bool] = Query(None, description="Filter expired contracts"),
    min_amount: Optional[float] = Query(None, ge=0, description="Minimum monetary amount"),
    max_amount: Optional[float] = Query(None, ge=0, description="Maximum monetary amount"),
    currency: Optional[str] = Query(None, description="Currency filter (e.g. INR, USD, EUR)"),
    min_confidence: Optional[float] = Query(None, ge=0.0, le=1.0, description="Minimum confidence score"),
    max_confidence: Optional[float] = Query(None, ge=0.0, le=1.0, description="Maximum confidence score"),
    created_from: Optional[datetime] = Query(None, description="Earliest upload timestamp"),
    created_to: Optional[datetime] = Query(None, description="Latest upload timestamp"),
    date_from: Optional[date] = Query(None, description="Earliest business date (invoice_date, effective_date, form_date)"),
    date_to: Optional[date] = Query(None, description="Latest business date"),
    due_date_from: Optional[date] = Query(None, description="Earliest invoice due date"),
    due_date_to: Optional[date] = Query(None, description="Latest invoice due date"),
    expiration_from: Optional[date] = Query(None, description="Earliest contract expiration date"),
    expiration_to: Optional[date] = Query(None, description="Latest contract expiration date"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Page size"),
    sort_by: str = Query("created_at", description="Sort field ('created_at', 'original_filename', 'amount', 'date', 'confidence')"),
    sort_order: str = Query("desc", description="Sort order ('asc' or 'desc')"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.SEARCH_DOCUMENTS)),
    tenant_context: TenantContext = Depends(get_tenant_context),
) -> SearchResponse:
    req = SearchRequest(
        query=q,
        document_type=document_type,
        status=status,
        review_status=review_status,
        vendor_name=vendor_name,
        counterparty=counterparty,
        person_name=person_name,
        has_pii=has_pii,
        pii_status=pii_status,
        is_overdue=is_overdue,
        is_expired=is_expired,
        min_amount=min_amount,
        max_amount=max_amount,
        currency=currency,
        min_confidence=min_confidence,
        max_confidence=max_confidence,
        created_from=created_from,
        created_to=created_to,
        date_from=date_from,
        date_to=date_to,
        due_date_from=due_date_from,
        due_date_to=due_date_to,
        expiration_from=expiration_from,
        expiration_to=expiration_to,
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return search_service.execute_search(req, current_user, db, tenant_id=tenant_context.tenant_id)


@router.get(
    "/facets",
    response_model=SearchFacetsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Search Aggregation Facets",
    description="Returns aggregated document types, processing statuses, currencies, and amount ranges for authorized documents.",
)
def get_search_facets(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.SEARCH_DOCUMENTS)),
    tenant_context: TenantContext = Depends(get_tenant_context),
) -> SearchFacetsResponse:
    return search_service.get_search_facets(current_user, db, tenant_id=tenant_context.tenant_id)
