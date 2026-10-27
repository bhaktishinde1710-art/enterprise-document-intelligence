import json
import uuid
from datetime import datetime, date, timezone, timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.user import User, UserRole
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.classification import Classification
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.contract import ContractDetails, ContractClause
from app.models.form import FormDetails
from app.models.review import ReviewQueue, ReviewStatus, ReviewPriority
from app.schemas.search import SearchRequest, SearchResponse, SearchFacetsResponse
from app.services.search.service import SearchService, escape_like_string
from app.core.security import get_password_hash, create_access_token


def auth_headers_for(user: User) -> dict:
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


# -----------------------------------------------------------------------------
# 1. Helper & Schema Unit Tests
# -----------------------------------------------------------------------------

def test_escape_like_string():
    """Verify LIKE wildcard characters (%, _, \\) are properly escaped."""
    assert escape_like_string("normal query") == "normal query"
    assert escape_like_string("100% matched") == r"100\% matched"
    assert escape_like_string("file_name.pdf") == r"file\_name.pdf"
    assert escape_like_string(r"C:\test\path") == r"C:\\test\\path"
    assert escape_like_string(r"50%_discount\sale") == r"50\%\_discount\\sale"


def test_search_request_schema_validation():
    """Verify validation and alias synchronization on SearchRequest."""
    req = SearchRequest(q="invoice", page=1, page_size=20)
    assert req.q == "invoice"
    assert req.query == "invoice"
    assert req.page == 1
    assert req.page_size == 20
    assert req.sort_by == "created_at"
    assert req.sort_order == "desc"

    # Test whitespace trimming
    req_trimmed = SearchRequest(q="  hello world  ")
    assert req_trimmed.q == "hello world"
    assert req_trimmed.query == "hello world"

    # Empty string should convert to None
    req_empty = SearchRequest(q="   ")
    assert req_empty.q is None
    assert req_empty.query is None


# -----------------------------------------------------------------------------
# 2. Database Fixtures and Service Layer Tests
# -----------------------------------------------------------------------------

@pytest.fixture
def test_users(db_session: Session):
    admin = User(
        id=101,
        email="admin_search@enterprise.corp",
        username="admin_search",
        hashed_password=get_password_hash("SecretPassword123!"),
        role=UserRole.ADMIN,
        is_active=True,
    )
    reviewer = User(
        id=102,
        email="reviewer_search@enterprise.corp",
        username="reviewer_search",
        hashed_password=get_password_hash("SecretPassword123!"),
        role=UserRole.REVIEWER,
        is_active=True,
    )
    emp1 = User(
        id=103,
        email="emp1_search@enterprise.corp",
        username="emp1_search",
        hashed_password=get_password_hash("SecretPassword123!"),
        role=UserRole.EMPLOYEE,
        is_active=True,
    )
    emp2 = User(
        id=104,
        email="emp2_search@enterprise.corp",
        username="emp2_search",
        hashed_password=get_password_hash("SecretPassword123!"),
        role=UserRole.EMPLOYEE,
        is_active=True,
    )
    db_session.add_all([admin, reviewer, emp1, emp2])
    db_session.commit()
    return {"admin": admin, "reviewer": reviewer, "emp1": emp1, "emp2": emp2}


@pytest.fixture
def seeded_documents(db_session: Session, test_users):
    """Seed documents of various types across different uploaders."""
    emp1 = test_users["emp1"]
    emp2 = test_users["emp2"]
    now = datetime.now(timezone.utc)

    # 1. Invoice uploaded by emp1
    inv_doc = Document(
        document_id=f"doc_inv_{uuid.uuid4().hex[:8]}",
        uploader_id=emp1.id,
        filename="inv_corp.pdf",
        original_filename="Acme_Invoice_1001.pdf",
        file_path="/storage/inv_corp.pdf",
        file_type="application/pdf",
        file_size_bytes=10240,
        file_hash=f"hash_{uuid.uuid4().hex}",
        status=DocumentStatus.PROCESSED,
        ocr_raw_text="Acme Industrial Corp Invoice #INV-1001. Total Amount: $4,500.00 USD. Due Date: 2026-11-15.",
        ocr_page_count=1,
        ocr_confidence=0.97,
        created_at=now - timedelta(days=5),
    )
    db_session.add(inv_doc)
    db_session.flush()

    inv_class = Classification(
        document_id=inv_doc.id,
        predicted_type=DocumentType.INVOICE,
        confidence=0.98,
        model_name="document-classifier-tfidf-lr",
        model_version="1.0.0",
    )
    inv_details = InvoiceDetails(
        document_id=inv_doc.id,
        invoice_number="INV-1001",
        invoice_date=date(2026, 10, 1),
        due_date=date(2026, 11, 15),
        vendor_name="Acme Industrial Corp",
        customer_name="Global Enterprise Inc",
        subtotal=4000.00,
        tax_amount=500.00,
        total_amount=4500.00,
        currency="USD",
    )
    db_session.add_all([inv_class, inv_details])
    db_session.flush()

    line_item = InvoiceLineItem(
        invoice_id=inv_details.id,
        line_number=1,
        description="Industrial Widgets X-200",
        quantity=10.0,
        unit_price=400.0,
        line_total=4000.0,
    )
    db_session.add(line_item)

    # 2. Contract uploaded by emp2
    contract_doc = Document(
        document_id=f"doc_con_{uuid.uuid4().hex[:8]}",
        uploader_id=emp2.id,
        filename="contract.pdf",
        original_filename="Master_Services_Agreement_Wayne.pdf",
        file_path="/storage/contract.pdf",
        file_type="application/pdf",
        file_size_bytes=20480,
        file_hash=f"hash_{uuid.uuid4().hex}",
        status=DocumentStatus.PROCESSED,
        ocr_raw_text="Master Services Agreement between Wayne Enterprises and Wayne Tech Solutions. Effective Date: 2026-01-01, Expiration Date: 2027-12-31. Confidentiality and Indemnification clauses included.",
        ocr_page_count=3,
        ocr_confidence=0.96,
        created_at=now - timedelta(days=3),
    )
    db_session.add(contract_doc)
    db_session.flush()

    contract_class = Classification(
        document_id=contract_doc.id,
        predicted_type=DocumentType.CONTRACT,
        confidence=0.95,
        model_name="document-classifier-tfidf-lr",
        model_version="1.0.0",
    )
    contract_details = ContractDetails(
        document_id=contract_doc.id,
        contract_title="Master Services Agreement 2026",
        effective_date=date(2026, 1, 1),
        expiration_date=date(2027, 12, 31),
        contract_value=120000.00,
        currency="USD",
        parties=json.dumps(["Wayne Enterprises", "Wayne Tech Solutions"]),
    )
    db_session.add_all([contract_class, contract_details])
    db_session.flush()

    clause1 = ContractClause(
        contract_id=contract_details.id,
        clause_type="confidentiality",
        clause_text="Parties agree to strict confidentiality for 5 years.",
    )
    clause2 = ContractClause(
        contract_id=contract_details.id,
        clause_type="indemnification",
        clause_text="Indemnification against all third party claims.",
    )
    db_session.add_all([clause1, clause2])

    # 3. Form uploaded by emp1 (with a review queue entry)
    form_doc = Document(
        document_id=f"doc_form_{uuid.uuid4().hex[:8]}",
        uploader_id=emp1.id,
        filename="form.pdf",
        original_filename="Tax_Exemption_Certificate_W9.pdf",
        file_path="/storage/form.pdf",
        file_type="application/pdf",
        file_size_bytes=15360,
        file_hash=f"hash_{uuid.uuid4().hex}",
        status=DocumentStatus.REVIEW_REQUIRED,
        ocr_raw_text="Form W-9 Request for Taxpayer Identification Number. Applicant: Bruce Wayne, Organization: Wayne NonProfit Foundation. EIN: 99-8877665. Signature date: 2026-09-15.",
        ocr_page_count=1,
        ocr_confidence=0.92,
        created_at=now - timedelta(days=1),
    )
    db_session.add(form_doc)
    db_session.flush()

    form_class = Classification(
        document_id=form_doc.id,
        predicted_type=DocumentType.FORM,
        confidence=0.91,
        model_name="document-classifier-tfidf-lr",
        model_version="1.0.0",
    )
    form_details = FormDetails(
        document_id=form_doc.id,
        form_name="Tax Exemption Certificate W-9",
        form_type="W-9 Taxpayer ID Request",
        person_name="Bruce Wayne",
        organization_name="Wayne NonProfit Foundation",
        form_date=date(2026, 9, 15),
    )
    review_entry = ReviewQueue(
        document_id=form_doc.id,
        status=ReviewStatus.PENDING,
        priority=ReviewPriority.HIGH,
        reason="Missing official tax classification checkbox",
    )
    db_session.add_all([form_class, form_details, review_entry])

    db_session.commit()
    return {
        "inv_doc": inv_doc,
        "contract_doc": contract_doc,
        "form_doc": form_doc,
    }


def test_search_service_keyword_matches(db_session: Session, test_users, seeded_documents):
    """Test keyword search across filename, OCR text, vendor, parties, and clauses."""
    admin = test_users["admin"]
    service = SearchService()

    # 1. Match filename
    req1 = SearchRequest(q="Acme_Invoice")
    res1 = service.execute_search(req1, admin, db_session)
    assert res1.total == 1
    assert res1.items[0].document_id == seeded_documents["inv_doc"].document_id
    assert "original_filename" in res1.items[0].matched_fields

    # 2. Match line item inside invoice
    req2 = SearchRequest(q="Widgets")
    res2 = service.execute_search(req2, admin, db_session)
    assert res2.total == 1
    assert res2.items[0].document_id == seeded_documents["inv_doc"].document_id

    # 3. Match contract clause
    req3 = SearchRequest(q="confidentiality")
    res3 = service.execute_search(req3, admin, db_session)
    assert res3.total == 1
    assert res3.items[0].document_id == seeded_documents["contract_doc"].document_id
    assert res3.items[0].snippet is not None
    assert "confidentiality" in res3.items[0].snippet.lower()

    # 4. Match form applicant/person name
    req4 = SearchRequest(q="Bruce Wayne")
    res4 = service.execute_search(req4, admin, db_session)
    assert res4.total == 1
    assert res4.items[0].document_id == seeded_documents["form_doc"].document_id
    assert "person_name" in res4.items[0].matched_fields


def test_search_service_numeric_and_currency_filters(db_session: Session, test_users, seeded_documents):
    """Test numeric bounds (min_amount, max_amount) and currency filters."""
    admin = test_users["admin"]
    service = SearchService()

    # Range covering $4,500 invoice
    req1 = SearchRequest(min_amount=1000.0, max_amount=5000.0, currency="USD")
    res1 = service.execute_search(req1, admin, db_session)
    assert res1.total == 1
    assert res1.items[0].document_id == seeded_documents["inv_doc"].document_id
    assert res1.items[0].amount == 4500.00

    # Range covering $120,000 contract
    req2 = SearchRequest(min_amount=50000.0)
    res2 = service.execute_search(req2, admin, db_session)
    assert res2.total == 1
    assert res2.items[0].document_id == seeded_documents["contract_doc"].document_id
    assert res2.items[0].amount == 120000.00

    # Non-matching currency
    req3 = SearchRequest(currency="EUR")
    res3 = service.execute_search(req3, admin, db_session)
    assert res3.total == 0


def test_search_service_date_filters(db_session: Session, test_users, seeded_documents):
    """Test date ranges: date_from/to, due_date_from/to, expiration_from/to."""
    admin = test_users["admin"]
    service = SearchService()

    # Due date filter for invoice (2026-11-15)
    req1 = SearchRequest(due_date_from=date(2026, 11, 1), due_date_to=date(2026, 11, 30))
    res1 = service.execute_search(req1, admin, db_session)
    assert res1.total == 1
    assert res1.items[0].document_id == seeded_documents["inv_doc"].document_id

    # Expiration date filter for contract (2027-12-31)
    req2 = SearchRequest(expiration_from=date(2027, 1, 1))
    res2 = service.execute_search(req2, admin, db_session)
    assert res2.total == 1
    assert res2.items[0].document_id == seeded_documents["contract_doc"].document_id


def test_search_service_rbac_scoping(db_session: Session, test_users, seeded_documents):
    """Test that EMPLOYEE users can strictly only see their own uploaded documents."""
    emp1 = test_users["emp1"]
    emp2 = test_users["emp2"]
    admin = test_users["admin"]
    service = SearchService()

    # 1. Admin searches without query: should see all 3 documents
    res_admin = service.execute_search(SearchRequest(), admin, db_session)
    assert res_admin.total == 3

    # 2. Emp1 uploaded invoice and form (2 documents). Contract was uploaded by emp2.
    res_emp1 = service.execute_search(SearchRequest(), emp1, db_session)
    assert res_emp1.total == 2
    emp1_doc_ids = {item.document_id for item in res_emp1.items}
    assert seeded_documents["inv_doc"].document_id in emp1_doc_ids
    assert seeded_documents["form_doc"].document_id in emp1_doc_ids
    assert seeded_documents["contract_doc"].document_id not in emp1_doc_ids

    # 3. Emp2 uploaded contract (1 document).
    res_emp2 = service.execute_search(SearchRequest(), emp2, db_session)
    assert res_emp2.total == 1
    assert res_emp2.items[0].document_id == seeded_documents["contract_doc"].document_id

    # 4. Emp1 searches specifically for "Wayne".
    # Emp1 owns the form which has "Bruce Wayne" and "Wayne NonProfit", but NOT the contract!
    res_leak_check = service.execute_search(SearchRequest(q="Wayne"), emp1, db_session)
    assert res_leak_check.total == 1
    assert res_leak_check.items[0].document_id == seeded_documents["form_doc"].document_id


def test_search_facets_rbac_scoping(db_session: Session, test_users, seeded_documents):
    """Verify facet aggregation accurately scopes counts according to user role."""
    emp1 = test_users["emp1"]
    emp2 = test_users["emp2"]
    admin = test_users["admin"]
    service = SearchService()

    # Admin facets: across all 3 docs (1 invoice, 1 contract, 1 form)
    facets_admin = service.get_search_facets(admin, db_session)
    assert facets_admin.document_types.get("invoice") == 1
    assert facets_admin.document_types.get("contract") == 1
    assert facets_admin.document_types.get("form") == 1
    assert facets_admin.amount_range.get("min") == 4500.00
    assert facets_admin.amount_range.get("max") == 120000.00
    assert "USD" in facets_admin.currencies

    # Emp1 facets: only sees invoice and form
    facets_emp1 = service.get_search_facets(emp1, db_session)
    assert facets_emp1.document_types.get("invoice") == 1
    assert facets_emp1.document_types.get("form") == 1
    assert facets_emp1.document_types.get("contract") is None
    assert facets_emp1.amount_range.get("min") == 4500.00
    assert facets_emp1.amount_range.get("max") == 4500.00

    # Emp2 facets: only sees contract
    facets_emp2 = service.get_search_facets(emp2, db_session)
    assert facets_emp2.document_types.get("contract") == 1
    assert facets_emp2.document_types.get("invoice") is None
    assert facets_emp2.amount_range.get("min") == 120000.00
    assert facets_emp2.amount_range.get("max") == 120000.00


# -----------------------------------------------------------------------------
# 3. HTTP Endpoints Tests
# -----------------------------------------------------------------------------

def test_search_api_post_and_get(client: TestClient, db_session: Session, test_users, seeded_documents):
    """Test POST and GET endpoints under /api/v1/search and /api/search."""
    admin = test_users["admin"]
    headers = auth_headers_for(admin)

    # 1. POST /api/v1/search
    post_payload = {
        "q": "Acme",
        "document_type": "invoice",
        "page": 1,
        "page_size": 10,
        "sort_by": "amount",
        "sort_order": "desc",
    }
    resp = client.post("/api/v1/search", json=post_payload, headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert data["items"][0]["vendor_name"] == "Acme Industrial Corp"
    assert data["items"][0]["amount"] == 4500.00

    # 2. GET /api/v1/search with query params
    resp_get = client.get("/api/v1/search?q=Acme&document_type=invoice", headers=headers)
    assert resp_get.status_code == 200
    data_get = resp_get.json()
    assert data_get["total"] == 1

    # 3. POST /api/search alias endpoint
    resp_alias = client.post("/api/search", json={"q": "Wayne"}, headers=headers)
    assert resp_alias.status_code == 200
    data_alias = resp_alias.json()
    assert data_alias["total"] == 2  # contract + form

    # 4. GET /api/v1/search/facets and /api/search/facets
    resp_facets = client.get("/api/v1/search/facets", headers=headers)
    assert resp_facets.status_code == 200
    data_facets = resp_facets.json()
    assert "invoice" in data_facets["document_types"]
    assert "USD" in data_facets["currencies"]

    resp_alias_facets = client.get("/api/search/facets", headers=headers)
    assert resp_alias_facets.status_code == 200


def test_search_api_empty_and_special_characters(client: TestClient, test_users, seeded_documents):
    """Verify search gracefully handles wildcards, special chars, and no results."""
    emp1 = test_users["emp1"]
    headers = auth_headers_for(emp1)

    # Query with wildcard characters % and _ that shouldn't match everything
    resp = client.post("/api/v1/search", json={"q": "%%__%"}, headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 0
    assert data["items"] == []

    # Query with non-existent term
    resp2 = client.post("/api/v1/search", json={"q": "NonExistentCompanyXYZ"}, headers=headers)
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert data2["total"] == 0
    assert data2["items"] == []
