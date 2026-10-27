import json
from datetime import date
from decimal import Decimal
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base_class import Base
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.contract import ContractDetails, ContractClause
from app.models.form import FormDetails, FormField
from app.services.validation.invoice_validator import InvoiceValidator
from app.services.validation.contract_validator import ContractValidator
from app.services.validation.form_validator import FormValidator
from app.services.validation.service import ValidationService


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()


def create_test_doc(db, doc_id="doc_test_1", filename="test.pdf", **kwargs):
    doc = Document(
        document_id=doc_id,
        filename=filename,
        original_filename=filename,
        file_path=f"/storage/{filename}",
        file_size_bytes=4096,
        file_type="application/pdf",
        file_hash=f"hash_{doc_id}",
        status=kwargs.get("status", DocumentStatus.EXTRACTION_COMPLETED),
        ocr_raw_text=kwargs.get("ocr_raw_text", ""),
        ocr_page_count=1,
        ocr_confidence=0.95,
    )
    db.add(doc)
    db.flush()
    return doc


# ----------------------------------------------------------------------
# 1. INVOICE VALIDATION TESTS
# ----------------------------------------------------------------------

def test_invoice_arithmetic_pass(db_session):
    doc = create_test_doc(db_session, "doc_inv_pass", "invoice.pdf")

    inv = InvoiceDetails(
        document_id=doc.id,
        invoice_number="INV-2026-001",
        vendor_name="Acme Corp",
        invoice_date=date(2026, 4, 1),
        due_date=date(2026, 4, 30),
        subtotal=1000.00,
        tax_amount=100.00,
        total_amount=1100.00,
        currency="USD",
    )
    db_session.add(inv)
    db_session.commit()

    validator = InvoiceValidator()
    res = validator.validate(doc, db_session)

    assert res.overall_status == "PASS"
    assert res.error_rules == 0
    assert res.requires_review is False
    arith_rule = next(r for r in res.results if r.rule_id == "INV_ARITH_TOTAL")
    assert arith_rule.status == "PASS"


def test_invoice_arithmetic_mismatch(db_session):
    doc = create_test_doc(db_session, "doc_inv_err", "invoice_err.pdf")

    inv = InvoiceDetails(
        document_id=doc.id,
        invoice_number="INV-2026-002",
        vendor_name="Acme Corp",
        invoice_date=date(2026, 4, 1),
        subtotal=1000.00,
        tax_amount=100.00,
        total_amount=1350.00,  # 1000 + 100 != 1350
        currency="USD",
    )
    db_session.add(inv)
    db_session.commit()

    validator = InvoiceValidator()
    res = validator.validate(doc, db_session)

    assert res.overall_status == "ERROR"
    assert res.error_rules >= 1
    assert res.requires_review is True
    arith_rule = next(r for r in res.results if r.rule_id == "INV_ARITH_TOTAL")
    assert arith_rule.status == "ERROR"
    assert "subtotal" in arith_rule.affected_fields
    assert "total_amount" in arith_rule.affected_fields


def test_invoice_rounding_tolerance(db_session):
    doc = create_test_doc(db_session, "doc_inv_tol", "invoice_tol.pdf")

    # Diff is 0.02 (within default 0.05 tolerance)
    inv = InvoiceDetails(
        document_id=doc.id,
        invoice_number="INV-2026-003",
        vendor_name="Acme Corp",
        invoice_date=date(2026, 4, 1),
        subtotal=100.00,
        tax_amount=10.02,
        total_amount=110.04,
        currency="USD",
    )
    db_session.add(inv)
    db_session.commit()

    validator = InvoiceValidator(tolerance=Decimal("0.05"))
    res = validator.validate(doc, db_session)

    arith_rule = next(r for r in res.results if r.rule_id == "INV_ARITH_TOTAL")
    assert arith_rule.status == "PASS"


def test_invoice_line_item_math_mismatch(db_session):
    doc = create_test_doc(db_session, "doc_inv_line_err", "inv_line.pdf")

    inv = InvoiceDetails(
        document_id=doc.id,
        invoice_number="INV-2026-004",
        vendor_name="Acme Corp",
        invoice_date=date(2026, 4, 1),
        total_amount=200.00,
    )
    db_session.add(inv)
    db_session.flush()

    li = InvoiceLineItem(
        invoice_id=inv.id,
        description="Widget A",
        quantity=2.0,
        unit_price=50.0,
        line_total=140.0,  # 2 * 50 = 100 != 140
    )
    db_session.add(li)
    db_session.commit()

    validator = InvoiceValidator()
    res = validator.validate(doc, db_session)

    assert res.overall_status == "ERROR"
    line_rule = next(r for r in res.results if r.rule_id == "INV_ARITH_LINES")
    assert line_rule.status == "ERROR"


def test_invoice_date_order_error(db_session):
    doc = create_test_doc(db_session, "doc_inv_date_err", "inv_date.pdf")

    inv = InvoiceDetails(
        document_id=doc.id,
        invoice_number="INV-2026-005",
        vendor_name="Acme Corp",
        invoice_date=date(2026, 5, 15),
        due_date=date(2026, 4, 15),  # Due date precedes invoice date!
        total_amount=500.00,
    )
    db_session.add(inv)
    db_session.commit()

    validator = InvoiceValidator()
    res = validator.validate(doc, db_session)

    assert res.overall_status == "ERROR"
    date_rule = next(r for r in res.results if r.rule_id == "INV_DATE_ORDER")
    assert date_rule.status == "ERROR"
    assert "precedes" in date_rule.message


def test_invoice_credit_note_negative(db_session):
    doc = create_test_doc(
        db_session,
        "doc_inv_credit",
        "credit_memo_99.pdf",
        ocr_raw_text="CREDIT NOTE # CN-9021\nRefund for returned goods",
    )

    inv = InvoiceDetails(
        document_id=doc.id,
        invoice_number="CN-9021",
        vendor_name="Supplier LLC",
        invoice_date=date(2026, 4, 1),
        total_amount=-250.00,
    )
    db_session.add(inv)
    db_session.commit()

    validator = InvoiceValidator()
    res = validator.validate(doc, db_session)

    neg_rule = next(r for r in res.results if r.rule_id == "INV_NON_NEGATIVE")
    assert neg_rule.status == "REVIEW_REQUIRED"
    assert "credit note" in neg_rule.message


# ----------------------------------------------------------------------
# 2. CONTRACT VALIDATION TESTS
# ----------------------------------------------------------------------

def test_contract_timeline_order_error(db_session):
    doc = create_test_doc(db_session, "doc_con_timeline_err", "contract_err.pdf")

    con = ContractDetails(
        document_id=doc.id,
        contract_title="Master Services Agreement",
        parties=json.dumps([{"name": "Alpha Corp", "role": "Client"}, {"name": "Beta LLC", "role": "Provider"}]),
        effective_date=date(2026, 6, 1),
        expiration_date=date(2025, 6, 1),  # Expiration precedes effective date!
    )
    db_session.add(con)
    db_session.commit()

    validator = ContractValidator()
    res = validator.validate(doc, db_session)

    assert res.overall_status == "ERROR"
    timeline_rule = next(r for r in res.results if r.rule_id == "CON_TIMELINE_ORDER")
    assert timeline_rule.status == "ERROR"
    assert "Expiration date" in timeline_rule.message


def test_contract_missing_counterparties(db_session):
    doc = create_test_doc(db_session, "doc_con_party_err", "contract_parties.pdf")

    con = ContractDetails(
        document_id=doc.id,
        contract_title="Consulting Agreement",
        parties=json.dumps([{"name": "Solo Operator", "role": "Contractor"}]),  # Only 1 party
        effective_date=date(2026, 1, 1),
    )
    db_session.add(con)
    db_session.commit()

    validator = ContractValidator()
    res = validator.validate(doc, db_session)

    meta_rule = next(r for r in res.results if r.rule_id == "CON_ESSENTIAL_METADATA")
    assert meta_rule.status == "REVIEW_REQUIRED"
    assert "minimum 2 counterparties" in meta_rule.message


def test_contract_missing_critical_clauses(db_session):
    doc = create_test_doc(db_session, "doc_con_clause_missing", "nda.pdf")

    con = ContractDetails(
        document_id=doc.id,
        contract_title="Non-Disclosure Agreement",
        parties=json.dumps([{"name": "Party A", "role": "Disclosing"}, {"name": "Party B", "role": "Receiving"}]),
        effective_date=date(2026, 1, 1),
        expiration_date=date(2028, 1, 1),
    )
    db_session.add(con)
    db_session.flush()

    # Only CONFIDENTIALITY, missing TERMINATION
    cl = ContractClause(
        contract_id=con.id,
        clause_type="CONFIDENTIALITY",
        clause_text="Parties agree to protect confidential information.",
        risk_level="LOW",
        confidence=0.92,
    )
    db_session.add(cl)
    db_session.commit()

    validator = ContractValidator()
    res = validator.validate(doc, db_session)

    clause_rule = next(r for r in res.results if r.rule_id == "CON_CRITICAL_CLAUSES")
    assert clause_rule.status == "REVIEW_REQUIRED"
    assert "TERMINATION" in clause_rule.message


def test_contract_high_risk_clause_indicator(db_session):
    doc = create_test_doc(db_session, "doc_con_risk", "risky_terms.pdf")

    con = ContractDetails(
        document_id=doc.id,
        contract_title="Software License Agreement",
        parties=json.dumps([{"name": "Buyer Inc", "role": "Licensee"}, {"name": "Seller Corp", "role": "Licensor"}]),
        effective_date=date(2026, 1, 1),
        expiration_date=date(2027, 1, 1),
    )
    db_session.add(con)
    db_session.flush()

    cl1 = ContractClause(
        contract_id=con.id,
        clause_type="TERMINATION",
        clause_text="Immediate termination without cause or notice.",
        risk_level="HIGH",
        requires_human_attention=True,
        confidence=0.90,
    )
    cl2 = ContractClause(
        contract_id=con.id,
        clause_type="CONFIDENTIALITY",
        clause_text="Perpetual non-disclosure obligation.",
        risk_level="LOW",
        confidence=0.95,
    )
    db_session.add_all([cl1, cl2])
    db_session.commit()

    validator = ContractValidator()
    res = validator.validate(doc, db_session)

    risk_rule = next(r for r in res.results if r.rule_id == "CON_HIGH_RISK_CLAUSES")
    assert risk_rule.status == "REVIEW_REQUIRED"
    assert "TERMINATION" in risk_rule.message
    # Critical clauses rule passes
    crit_rule = next(r for r in res.results if r.rule_id == "CON_CRITICAL_CLAUSES")
    assert crit_rule.status == "PASS"


# ----------------------------------------------------------------------
# 3. FORM VALIDATION TESTS
# ----------------------------------------------------------------------

def test_form_missing_explicitly_required_fields(db_session):
    doc = create_test_doc(db_session, "doc_form_missing", "reg_form.pdf")

    form = FormDetails(
        document_id=doc.id,
        form_name="Employee Registration Form",
        form_type="REGISTRATION_FORM",
        completion_status="INCOMPLETE",
    )
    db_session.add(form)
    db_session.flush()

    f1 = FormField(
        form_id=form.id,
        field_label="Full Name",
        field_value="Arthur Dent",
        is_required=True,
        completion_status="FILLED",
    )
    f2 = FormField(
        form_id=form.id,
        field_label="Email Address",
        field_value=None,  # Required but empty
        is_required=True,
        completion_status="EMPTY",
    )
    db_session.add_all([f1, f2])
    db_session.commit()

    validator = FormValidator()
    res = validator.validate(doc, db_session)

    assert res.overall_status == "ERROR"
    req_rule = next(r for r in res.results if r.rule_id == "FORM_REQ_FIELDS")
    assert req_rule.status == "ERROR"
    assert "Email Address" in req_rule.affected_fields


def test_form_invalid_email_format(db_session):
    doc = create_test_doc(db_session, "doc_form_email_err", "contact.pdf")

    form = FormDetails(
        document_id=doc.id,
        form_name="Contact Intake",
        email="invalid_email_at_nowhere",  # Missing @ and domain
        completion_status="COMPLETE",
    )
    db_session.add(form)
    db_session.commit()

    validator = FormValidator()
    res = validator.validate(doc, db_session)

    assert res.overall_status == "ERROR"
    email_rule = next(r for r in res.results if r.rule_id == "FORM_EMAIL_FORMAT")
    assert email_rule.status == "ERROR"


def test_form_phone_structural_check(db_session):
    doc = create_test_doc(db_session, "doc_form_phone", "phone_form.pdf")

    # Valid international phone
    form_ok = FormDetails(
        document_id=doc.id,
        phone="+44 20 7946 0991",
        completion_status="COMPLETE",
    )
    db_session.add(form_ok)
    db_session.commit()

    validator = FormValidator()
    res_ok = validator.validate(doc, db_session)
    phone_rule = next(r for r in res_ok.results if r.rule_id == "FORM_PHONE_STRUCT")
    assert phone_rule.status == "PASS"

    # Invalid phone (letters and too short)
    form_ok.phone = "Call 123"
    db_session.commit()
    res_err = validator.validate(doc, db_session)
    phone_err_rule = next(r for r in res_err.results if r.rule_id == "FORM_PHONE_STRUCT")
    assert phone_err_rule.status == "WARNING"


def test_form_completion_status_inconsistency(db_session):
    doc = create_test_doc(db_session, "doc_form_inconsistent", "inconsistent.pdf")

    form = FormDetails(
        document_id=doc.id,
        form_name="Survey Form",
        completion_status="COMPLETE",  # Labeled COMPLETE but has missing required field
    )
    db_session.add(form)
    db_session.flush()

    f = FormField(
        form_id=form.id,
        field_label="Consent Signature",
        field_value=None,
        is_required=True,
        completion_status="EMPTY",
    )
    db_session.add(f)
    db_session.commit()

    validator = FormValidator()
    res = validator.validate(doc, db_session)

    assert res.overall_status == "ERROR"
    coherence_rule = next(r for r in res.results if r.rule_id == "FORM_COMPLETION_CONSISTENCY")
    assert coherence_rule.status == "ERROR"


def test_validator_factory_and_routing():
    service = ValidationService()
    assert isinstance(service.get_validator_for_type("invoice"), InvoiceValidator)
    assert isinstance(service.get_validator_for_type("CONTRACT"), ContractValidator)
    assert isinstance(service.get_validator_for_type("Form"), FormValidator)

    with pytest.raises(HTTPException) as exc_info:
        service.get_validator_for_type("unknown_type")
    assert exc_info.value.status_code == 400
