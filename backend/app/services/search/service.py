import json
import logging
import math
import re
import time
from datetime import datetime, date, timezone
from typing import List, Dict, Any, Optional, Tuple

from sqlalchemy import or_, and_, func, cast, String, Float, distinct, select
from sqlalchemy.orm import Session, aliased
from sqlalchemy.sql.functions import coalesce

from app.models.document import Document, DocumentStatus, DocumentType
from app.models.classification import Classification
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.contract import ContractDetails, ContractClause
from app.models.form import FormDetails
from app.models.review import ReviewQueue, ReviewStatus
from app.models.user import User, UserRole
from app.schemas.search import (
    SearchRequest,
    SearchResponse,
    SearchResultItem,
    SearchFacetsResponse,
)

logger = logging.getLogger("enterprise_document_intelligence.search")


def escape_like_string(val: str) -> str:
    """Escapes SQL LIKE wildcard characters to ensure literal matching."""
    return val.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def extract_contextual_snippet(
    text: str, query_term: str, max_chars: int = 160
) -> Tuple[str, List[str]]:
    """
    Extracts a snippet centered around the matching query term with surrounding context.
    Returns (snippet, matched_terms).
    """
    if not text or not query_term:
        return (text[:max_chars] + "..." if len(text) > max_chars else text, [])

    lower_text = text.lower()
    lower_query = query_term.lower().strip()
    idx = lower_text.find(lower_query)

    if idx == -1:
        # No exact match, return head
        return (text[:max_chars] + ("..." if len(text) > max_chars else ""), [])

    start = max(0, idx - 40)
    end = min(len(text), idx + len(lower_query) + 80)

    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(text) else ""

    raw_snippet = text[start:end].strip()
    snippet = f"{prefix}{raw_snippet}{suffix}"

    return (snippet, [query_term])


class SearchService:
    """
    Database-backed enterprise search engine providing structured multi-faceted
    querying and full-text matching across OCR streams, classifications,
    invoice details, commercial contracts, structured forms, and review states.
    Strictly enforces document access permissions per role.
    """

    def execute_search(
        self,
        *args,
        **kwargs,
    ) -> SearchResponse:
        db: Optional[Session] = kwargs.get("db")
        params: Optional[SearchRequest] = kwargs.get("params")
        current_user: Optional[User] = kwargs.get("current_user")

        positional = []
        if not isinstance(self, SearchService):
            positional.append(self)
        positional.extend(args)

        for arg in positional:
            if isinstance(arg, Session):
                db = arg
            elif isinstance(arg, SearchRequest):
                params = arg
            elif isinstance(arg, User):
                current_user = arg

        if not db or not current_user:
            raise ValueError("Database session and current user must be provided to execute search")
        if not params:
            params = SearchRequest()

        start_time = time.perf_counter()

        # 1. Base query with left outer joins for all domain extensions
        query = (
            db.query(
                Document,
                Classification,
                InvoiceDetails,
                ContractDetails,
                FormDetails,
                ReviewQueue,
            )
            .outerjoin(Classification, Document.id == Classification.document_id)
            .outerjoin(InvoiceDetails, Document.id == InvoiceDetails.document_id)
            .outerjoin(ContractDetails, Document.id == ContractDetails.document_id)
            .outerjoin(FormDetails, Document.id == FormDetails.document_id)
            .outerjoin(ReviewQueue, Document.id == ReviewQueue.document_id)
        )

        # 2. Strict Role-Based Access Scoping (Requirement 7)
        tenant_id = kwargs.get("tenant_id")
        if not tenant_id and hasattr(current_user, "tenant_memberships") and current_user.tenant_memberships:
            default_mem = next((m for m in current_user.tenant_memberships if m.is_default and m.is_active), None)
            if default_mem:
                tenant_id = default_mem.tenant_id
        if tenant_id:
            query = query.filter(Document.tenant_id == tenant_id)

        if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
            query = query.filter(Document.uploader_id == current_user.id)

        applied_filters: Dict[str, Any] = {}

        # 3. Full-Text Search Keywords (Multi-table text scan)
        if params.query and params.query.strip():
            raw_q = params.query.strip()
            applied_filters["query"] = raw_q
            escaped_q = escape_like_string(raw_q)
            pattern = f"%{escaped_q}%"

            # Line items description subquery
            line_item_doc_ids = (
                db.query(InvoiceDetails.document_id)
                .join(InvoiceLineItem, InvoiceDetails.id == InvoiceLineItem.invoice_id)
                .filter(InvoiceLineItem.description.ilike(pattern, escape="\\"))
                .subquery()
            )

            # Contract clauses text subquery
            clause_doc_ids = (
                db.query(ContractDetails.document_id)
                .join(ContractClause, ContractDetails.id == ContractClause.contract_id)
                .filter(ContractClause.clause_text.ilike(pattern, escape="\\"))
                .subquery()
            )

            text_conditions = [
                Document.original_filename.ilike(pattern, escape="\\"),
                Document.document_id.ilike(pattern, escape="\\"),
                Document.ocr_raw_text.ilike(pattern, escape="\\"),
                InvoiceDetails.vendor_name.ilike(pattern, escape="\\"),
                InvoiceDetails.customer_name.ilike(pattern, escape="\\"),
                InvoiceDetails.invoice_number.ilike(pattern, escape="\\"),
                InvoiceDetails.vendor_address.ilike(pattern, escape="\\"),
                ContractDetails.contract_title.ilike(pattern, escape="\\"),
                ContractDetails.contract_number.ilike(pattern, escape="\\"),
                ContractDetails.parties.ilike(pattern, escape="\\"),
                ContractDetails.contract_summary.ilike(pattern, escape="\\"),
                FormDetails.form_name.ilike(pattern, escape="\\"),
                FormDetails.organization_name.ilike(pattern, escape="\\"),
                FormDetails.person_name.ilike(pattern, escape="\\"),
                FormDetails.email.ilike(pattern, escape="\\"),
                FormDetails.address.ilike(pattern, escape="\\"),
                Document.id.in_(select(line_item_doc_ids.c.document_id)),
                Document.id.in_(select(clause_doc_ids.c.document_id)),
            ]
            query = query.filter(or_(*text_conditions))

        # 4. Document Type Filter
        if params.document_type and params.document_type.lower() != "all":
            dt_clean = params.document_type.lower().strip()
            applied_filters["document_type"] = dt_clean
            # Match either classification predicted_type or presence of domain table
            type_conditions = []
            if dt_clean == "invoice":
                type_conditions.extend([
                    Classification.predicted_type == DocumentType.INVOICE,
                    InvoiceDetails.id.isnot(None),
                ])
            elif dt_clean == "contract":
                type_conditions.extend([
                    Classification.predicted_type == DocumentType.CONTRACT,
                    ContractDetails.id.isnot(None),
                ])
            elif dt_clean == "form":
                type_conditions.extend([
                    Classification.predicted_type == DocumentType.FORM,
                    FormDetails.id.isnot(None),
                ])
            else:
                try:
                    enum_val = DocumentType(dt_clean)
                    type_conditions.append(Classification.predicted_type == enum_val)
                except Exception:
                    pass
            if type_conditions:
                query = query.filter(or_(*type_conditions))

        # 5. Document Processing Status Filter
        if params.status:
            st_clean = params.status.strip()
            applied_filters["status"] = st_clean
            try:
                enum_st = DocumentStatus(st_clean)
                query = query.filter(Document.status == enum_st)
            except Exception:
                pass

        # 6. Review Queue Status Filter
        if params.review_status:
            rst_clean = params.review_status.strip().upper()
            applied_filters["review_status"] = rst_clean
            try:
                rev_enum = ReviewStatus(rst_clean)
                query = query.filter(ReviewQueue.status == rev_enum)
            except Exception:
                pass

        # 7. Vendor / Counterparty / Person Filters
        if params.vendor_name and params.vendor_name.strip():
            v_clean = params.vendor_name.strip()
            applied_filters["vendor_name"] = v_clean
            v_pat = f"%{escape_like_string(v_clean)}%"
            query = query.filter(InvoiceDetails.vendor_name.ilike(v_pat, escape="\\"))

        if params.counterparty and params.counterparty.strip():
            cp_clean = params.counterparty.strip()
            applied_filters["counterparty"] = cp_clean
            cp_pat = f"%{escape_like_string(cp_clean)}%"
            query = query.filter(
                or_(
                    ContractDetails.parties.ilike(cp_pat, escape="\\"),
                    InvoiceDetails.customer_name.ilike(cp_pat, escape="\\"),
                    FormDetails.organization_name.ilike(cp_pat, escape="\\"),
                )
            )

        if params.person_name and params.person_name.strip():
            pn_clean = params.person_name.strip()
            applied_filters["person_name"] = pn_clean
            pn_pat = f"%{escape_like_string(pn_clean)}%"
            query = query.filter(
                or_(
                    FormDetails.person_name.ilike(pn_pat, escape="\\"),
                    ContractDetails.parties.ilike(pn_pat, escape="\\"),
                )
            )

        # 8. PII Flags
        if params.has_pii is not None:
            applied_filters["has_pii"] = params.has_pii
            query = query.filter(Document.has_pii == params.has_pii)

        if params.pii_status:
            applied_filters["pii_status"] = params.pii_status
            query = query.filter(Document.pii_status == params.pii_status)

        # 9. Overdue & Expiration Flags
        if params.is_overdue is not None:
            applied_filters["is_overdue"] = params.is_overdue
            query = query.filter(InvoiceDetails.is_overdue == params.is_overdue)

        if params.is_expired is not None:
            applied_filters["is_expired"] = params.is_expired
            query = query.filter(ContractDetails.is_expired == params.is_expired)

        # 10. Numeric Amount Range (Currency Aware)
        if params.min_amount is not None:
            applied_filters["min_amount"] = params.min_amount
            query = query.filter(
                or_(
                    InvoiceDetails.total_amount >= params.min_amount,
                    ContractDetails.contract_value >= params.min_amount,
                )
            )

        if params.max_amount is not None:
            applied_filters["max_amount"] = params.max_amount
            query = query.filter(
                or_(
                    InvoiceDetails.total_amount <= params.max_amount,
                    ContractDetails.contract_value <= params.max_amount,
                )
            )

        if params.currency and params.currency.strip():
            curr_clean = params.currency.strip().upper()
            applied_filters["currency"] = curr_clean
            curr_pat = f"%{escape_like_string(curr_clean)}%"
            query = query.filter(
                or_(
                    InvoiceDetails.currency.ilike(curr_pat, escape="\\"),
                    ContractDetails.currency.ilike(curr_pat, escape="\\"),
                )
            )

        # 11. Confidence Range
        if params.min_confidence is not None:
            applied_filters["min_confidence"] = params.min_confidence
            query = query.filter(
                or_(
                    Classification.confidence >= params.min_confidence,
                    Document.ocr_confidence >= params.min_confidence,
                )
            )

        if params.max_confidence is not None:
            applied_filters["max_confidence"] = params.max_confidence
            query = query.filter(
                or_(
                    Classification.confidence <= params.max_confidence,
                    Document.ocr_confidence <= params.max_confidence,
                )
            )

        # 12. Date Range Filters
        if params.created_from:
            applied_filters["created_from"] = params.created_from.isoformat()
            query = query.filter(Document.created_at >= params.created_from)

        if params.created_to:
            applied_filters["created_to"] = params.created_to.isoformat()
            query = query.filter(Document.created_at <= params.created_to)

        if params.date_from:
            applied_filters["date_from"] = params.date_from.isoformat()
            query = query.filter(
                or_(
                    InvoiceDetails.invoice_date >= params.date_from,
                    ContractDetails.effective_date >= params.date_from,
                    FormDetails.form_date >= params.date_from,
                )
            )

        if params.date_to:
            applied_filters["date_to"] = params.date_to.isoformat()
            query = query.filter(
                or_(
                    InvoiceDetails.invoice_date <= params.date_to,
                    ContractDetails.effective_date <= params.date_to,
                    FormDetails.form_date <= params.date_to,
                )
            )

        if params.due_date_from:
            applied_filters["due_date_from"] = params.due_date_from.isoformat()
            query = query.filter(InvoiceDetails.due_date >= params.due_date_from)

        if params.due_date_to:
            applied_filters["due_date_to"] = params.due_date_to.isoformat()
            query = query.filter(InvoiceDetails.due_date <= params.due_date_to)

        if params.expiration_from:
            applied_filters["expiration_from"] = params.expiration_from.isoformat()
            query = query.filter(
                or_(
                    ContractDetails.expiration_date >= params.expiration_from,
                    FormDetails.submission_deadline >= params.expiration_from,
                )
            )

        if params.expiration_to:
            applied_filters["expiration_to"] = params.expiration_to.isoformat()
            query = query.filter(
                or_(
                    ContractDetails.expiration_date <= params.expiration_to,
                    FormDetails.submission_deadline <= params.expiration_to,
                )
            )

        # 13. Count Total Matching Documents
        total = query.count()
        page_size = max(1, min(params.page_size, 100))
        page = max(1, params.page)
        total_pages = math.ceil(total / page_size) if total > 0 else 1

        # 14. Sorting
        order_col = Document.created_at
        if params.sort_by == "original_filename":
            order_col = Document.original_filename
        elif params.sort_by == "amount":
            order_col = coalesce(InvoiceDetails.total_amount, ContractDetails.contract_value, 0.0)
        elif params.sort_by == "date":
            order_col = coalesce(InvoiceDetails.invoice_date, ContractDetails.effective_date, FormDetails.form_date, Document.created_at)
        elif params.sort_by == "confidence":
            order_col = coalesce(Classification.confidence, Document.ocr_confidence, 0.0)

        if params.sort_order == "asc":
            query = query.order_by(order_col.asc(), Document.id.asc())
        else:
            query = query.order_by(order_col.desc(), Document.id.desc())

        # 15. Pagination Offset & Fetch
        records = query.offset((page - 1) * page_size).limit(page_size).all()

        # 16. Build Results with Matched Fields & Contextual Snippets
        items: List[SearchResultItem] = []
        raw_query = params.query.strip() if params.query else None

        for doc, cls, inv, con, form, rev in records:
            matched_fields: List[str] = []
            snippet: Optional[str] = None

            # Resolve document type
            doc_type_val = "unknown"
            if cls and cls.predicted_type:
                doc_type_val = cls.predicted_type.value
            elif inv:
                doc_type_val = "invoice"
            elif con:
                doc_type_val = "contract"
            elif form:
                doc_type_val = "form"

            # Domain data packaging
            domain_data: Dict[str, Any] = {}
            if inv:
                domain_data = {
                    "vendor_name": inv.vendor_name,
                    "customer_name": inv.customer_name,
                    "invoice_number": inv.invoice_number,
                    "total_amount": float(inv.total_amount) if inv.total_amount is not None else None,
                    "currency": inv.currency,
                    "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
                    "due_date": inv.due_date.isoformat() if inv.due_date else None,
                    "is_overdue": inv.is_overdue,
                }
            elif con:
                domain_data = {
                    "contract_title": con.contract_title,
                    "contract_type": con.contract_type,
                    "contract_number": con.contract_number,
                    "parties": con.parties,
                    "contract_value": con.contract_value,
                    "currency": con.currency,
                    "effective_date": con.effective_date.isoformat() if con.effective_date else None,
                    "expiration_date": con.expiration_date.isoformat() if con.expiration_date else None,
                    "is_expired": con.is_expired,
                    "signature_status": con.signature_status,
                }
            elif form:
                domain_data = {
                    "form_name": form.form_name,
                    "form_type": form.form_type,
                    "organization_name": form.organization_name,
                    "person_name": form.person_name,
                    "email": form.email,
                    "form_date": form.form_date.isoformat() if form.form_date else None,
                    "submission_deadline": form.submission_deadline.isoformat() if form.submission_deadline else None,
                    "completion_status": form.completion_status,
                }

            if rev:
                domain_data["review_status"] = rev.status.value
                domain_data["review_priority"] = rev.priority.value

            # Determine matched fields & snippet when query is present
            if raw_query:
                lq = raw_query.lower()
                # 1. Check filename
                if lq in doc.original_filename.lower():
                    matched_fields.append("original_filename")
                    if not snippet:
                        snippet = f"Matched filename: {doc.original_filename}"

                # 2. Check vendor / customer
                if inv:
                    if inv.vendor_name and lq in inv.vendor_name.lower():
                        matched_fields.append("vendor_name")
                        if not snippet:
                            snippet = f"Vendor: {inv.vendor_name}"
                    if inv.customer_name and lq in inv.customer_name.lower():
                        matched_fields.append("customer_name")
                        if not snippet:
                            snippet = f"Customer: {inv.customer_name}"
                    if inv.invoice_number and lq in inv.invoice_number.lower():
                        matched_fields.append("invoice_number")
                        if not snippet:
                            snippet = f"Invoice #: {inv.invoice_number}"

                # 3. Check contract parties / title
                if con:
                    if con.contract_title and lq in con.contract_title.lower():
                        matched_fields.append("contract_title")
                        if not snippet:
                            snippet = f"Contract Title: {con.contract_title}"
                    if con.parties and lq in con.parties.lower():
                        matched_fields.append("parties")
                        if not snippet:
                            snippet = f"Parties: {con.parties}"

                # 4. Check form person / org
                if form:
                    if form.person_name and lq in form.person_name.lower():
                        matched_fields.append("person_name")
                        if not snippet:
                            snippet = f"Applicant/Person: {form.person_name}"
                    if form.organization_name and lq in form.organization_name.lower():
                        matched_fields.append("organization_name")
                        if not snippet:
                            snippet = f"Organization: {form.organization_name}"
                    if form.form_name and lq in form.form_name.lower():
                        matched_fields.append("form_name")
                        if not snippet:
                            snippet = f"Form Name: {form.form_name}"

                # 5. Check OCR text
                if doc.ocr_raw_text and lq in doc.ocr_raw_text.lower():
                    matched_fields.append("ocr_raw_text")
                    if not snippet:
                        s_text, _ = extract_contextual_snippet(doc.ocr_raw_text, raw_query)
                        snippet = s_text

                # 6. Check invoice line items
                if inv and getattr(inv, "line_items", None):
                    for li in inv.line_items:
                        if li.description and lq in li.description.lower():
                            matched_fields.append("line_items")
                            if not snippet:
                                s_text, _ = extract_contextual_snippet(li.description, raw_query)
                                snippet = f"Line Item: {s_text}"
                            break

                # 7. Check contract clauses
                if con and getattr(con, "clauses", None):
                    for cl in con.clauses:
                        if cl.clause_text and lq in cl.clause_text.lower():
                            matched_fields.append(f"clause:{cl.clause_type}")
                            if not snippet:
                                s_text, _ = extract_contextual_snippet(cl.clause_text, raw_query)
                                snippet = f"Clause ({cl.clause_type}): {s_text}"
                            break

                # Fallback snippet if none yet
                if not snippet:
                    if doc.ocr_raw_text:
                        snippet = doc.ocr_raw_text[:140].strip() + ("..." if len(doc.ocr_raw_text) > 140 else "")
                    else:
                        snippet = f"Document '{doc.original_filename}' ({doc_type_val})"
            else:
                # No query provided: default descriptive snippet
                if inv and inv.vendor_name:
                    amt_str = f"{inv.currency} {float(inv.total_amount):,.2f}" if inv.total_amount is not None else ""
                    snippet = f"Invoice from {inv.vendor_name} ({inv.invoice_number or 'N/A'}) {amt_str}".strip()
                elif con and con.contract_title:
                    snippet = f"Contract: {con.contract_title} ({con.contract_type or 'General'})"
                elif form and form.form_name:
                    snippet = f"Form: {form.form_name} - {form.organization_name or form.person_name or ''}".strip()
                elif doc.ocr_raw_text:
                    snippet = doc.ocr_raw_text[:140].strip() + ("..." if len(doc.ocr_raw_text) > 140 else "")
                else:
                    snippet = f"{doc.original_filename} (Status: {doc.status.value})"

            # Calculate confidence
            conf = None
            if cls and cls.confidence is not None:
                conf = float(cls.confidence)
            elif doc.ocr_confidence is not None:
                conf = float(doc.ocr_confidence)

            # Direct business attributes
            item_vendor = inv.vendor_name if inv else None
            item_customer = inv.customer_name if inv else None
            item_contract_title = con.contract_title if con else None
            item_parties = con.parties if con else None
            item_person = form.person_name if form else None
            item_org = form.organization_name if form else None
            item_amount = float(inv.total_amount) if (inv and inv.total_amount is not None) else (con.contract_value if con else None)
            item_currency = inv.currency if inv else (con.currency if con else None)
            item_business_date = inv.invoice_date if inv else (con.effective_date if con else (form.form_date if form else None))
            item_due_date = inv.due_date if inv else None
            item_exp_date = con.expiration_date if con else None
            item_review_status = rev.status.value if rev else None

            items.append(
                SearchResultItem(
                    id=doc.id,
                    document_id=doc.document_id,
                    original_filename=doc.original_filename,
                    filename=doc.filename,
                    file_type=doc.file_type,
                    file_size_bytes=doc.file_size_bytes,
                    status=doc.status.value,
                    document_type=doc_type_val,
                    confidence=conf,
                    created_at=doc.created_at,
                    uploader_id=doc.uploader_id,
                    has_pii=bool(doc.has_pii),
                    pii_status=doc.pii_status,
                    matched_fields=matched_fields,
                    snippet=snippet,
                    link_url=f"/documents/{doc.document_id}",
                    vendor_name=item_vendor,
                    customer_name=item_customer,
                    contract_title=item_contract_title,
                    parties=item_parties,
                    person_name=item_person,
                    organization_name=item_org,
                    amount=item_amount,
                    currency=item_currency,
                    business_date=item_business_date,
                    due_date=item_due_date,
                    expiration_date=item_exp_date,
                    review_status=item_review_status,
                    domain_data=domain_data,
                )
            )

        latency = round((time.perf_counter() - start_time) * 1000, 2)

        if "has_pii" in applied_filters or "person_name" in applied_filters:
            from app.services.audit import audit_service, AuditEvent
            try:
                audit_service.log_event(
                    db=db,
                    action=AuditEvent.SEARCH_QUERY_EXECUTED,
                    resource_type="search",
                    actor=current_user,
                    outcome="SUCCESS",
                    details={
                        "filters": applied_filters,
                        "total_results": total,
                        "latency_ms": latency,
                    },
                    commit=True,
                )
            except Exception:
                pass

        return SearchResponse(
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            items=items,
            query=raw_query,
            applied_filters=applied_filters,
            search_latency_ms=latency,
        )

    def get_search_facets(
        self,
        *args,
        **kwargs,
    ) -> SearchFacetsResponse:
        """
        Calculates aggregated facet counts and statistics restricted strictly
        to documents accessible by current_user.
        """
        db: Optional[Session] = kwargs.get("db")
        current_user: Optional[User] = kwargs.get("current_user")

        positional = []
        if not isinstance(self, SearchService):
            positional.append(self)
        positional.extend(args)

        for arg in positional:
            if isinstance(arg, Session):
                db = arg
            elif isinstance(arg, User):
                current_user = arg

        if not db or not current_user:
            raise ValueError("Database session and current user must be provided to get search facets")

        doc_query = db.query(Document)
        tenant_id = kwargs.get("tenant_id")
        if not tenant_id and hasattr(current_user, "tenant_memberships") and current_user.tenant_memberships:
            default_mem = next((m for m in current_user.tenant_memberships if m.is_default and m.is_active), None)
            if default_mem:
                tenant_id = default_mem.tenant_id
        if tenant_id:
            doc_query = doc_query.filter(Document.tenant_id == tenant_id)
        if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
            doc_query = doc_query.filter(Document.uploader_id == current_user.id)

        total_docs = doc_query.count()

        # Document types aggregation
        type_query = (
            db.query(
                coalesce(Classification.predicted_type, DocumentType.UNKNOWN),
                func.count(distinct(Document.id)),
            )
            .select_from(Document)
            .outerjoin(Classification, Document.id == Classification.document_id)
        )
        if tenant_id:
            type_query = type_query.filter(Document.tenant_id == tenant_id)
        if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
            type_query = type_query.filter(Document.uploader_id == current_user.id)
        type_rows = type_query.group_by(Classification.predicted_type).all()

        document_types: Dict[str, int] = {}
        for dt, count in type_rows:
            key = dt.value if hasattr(dt, "value") else str(dt).lower()
            document_types[key] = count

        # Status aggregation
        status_query = db.query(Document.status, func.count(Document.id))
        if tenant_id:
            status_query = status_query.filter(Document.tenant_id == tenant_id)
        if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
            status_query = status_query.filter(Document.uploader_id == current_user.id)
        status_rows = status_query.group_by(Document.status).all()

        statuses: Dict[str, int] = {}
        for st, count in status_rows:
            key = st.value if hasattr(st, "value") else str(st)
            statuses[key] = count

        # Currencies list
        inv_curr_q = db.query(distinct(InvoiceDetails.currency)).select_from(Document).join(InvoiceDetails, Document.id == InvoiceDetails.document_id)
        con_curr_q = db.query(distinct(ContractDetails.currency)).select_from(Document).join(ContractDetails, Document.id == ContractDetails.document_id)

        if tenant_id:
            inv_curr_q = inv_curr_q.filter(Document.tenant_id == tenant_id)
            con_curr_q = con_curr_q.filter(Document.tenant_id == tenant_id)
        if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
            inv_curr_q = inv_curr_q.filter(Document.uploader_id == current_user.id)
            con_curr_q = con_curr_q.filter(Document.uploader_id == current_user.id)

        currencies = set()
        for r in inv_curr_q.all():
            if r[0]:
                currencies.add(str(r[0]).upper())
        for r in con_curr_q.all():
            if r[0]:
                currencies.add(str(r[0]).upper())

        # Min and Max Amount
        inv_amt_q = db.query(func.min(InvoiceDetails.total_amount), func.max(InvoiceDetails.total_amount)).select_from(Document).join(InvoiceDetails, Document.id == InvoiceDetails.document_id)
        con_amt_q = db.query(func.min(ContractDetails.contract_value), func.max(ContractDetails.contract_value)).select_from(Document).join(ContractDetails, Document.id == ContractDetails.document_id)

        if tenant_id:
            inv_amt_q = inv_amt_q.filter(Document.tenant_id == tenant_id)
            con_amt_q = con_amt_q.filter(Document.tenant_id == tenant_id)
        if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
            inv_amt_q = inv_amt_q.filter(Document.uploader_id == current_user.id)
            con_amt_q = con_amt_q.filter(Document.uploader_id == current_user.id)

        inv_min, inv_max = inv_amt_q.first() or (None, None)
        con_min, con_max = con_amt_q.first() or (None, None)

        all_mins = [float(v) for v in (inv_min, con_min) if v is not None]
        all_maxs = [float(v) for v in (inv_max, con_max) if v is not None]

        min_amt = min(all_mins) if all_mins else None
        max_amt = max(all_maxs) if all_maxs else None

        return SearchFacetsResponse(
            total_documents=total_docs,
            document_types=document_types,
            statuses=statuses,
            currencies=sorted(list(currencies)),
            min_amount=min_amt,
            max_amount=max_amt,
        )
