import pytest
from app.services.ocr.models import OCRDocumentResult, OCRPageResult, OCRTextElement
from app.services.extraction.form.base import ExtractedFormFieldItem, FormExtractionResult
from app.services.extraction.form.field_detector import FormFieldDetector
from app.services.extraction.form.metadata_extractor import FormMetadataExtractor
from app.services.extraction.form.confidence import FormConfidenceScorer
from app.services.extraction.form.extractor import FormExtractor


def make_ocr_page(text_lines, confidences=None, start_y=50.0):
    elements = []
    y = start_y
    for idx, line in enumerate(text_lines):
        conf = confidences[idx] if confidences and idx < len(confidences) else 0.95
        elements.append(
            OCRTextElement(
                text=line,
                confidence=conf,
                bbox=[y, 50.0, y + 25.0, 850.0],
                page_number=1,
            )
        )
        y += 35.0

    return OCRPageResult(
        page_number=1,
        width=1000,
        height=1000,
        elements=elements,
        page_text="\n".join(text_lines),
        average_confidence=sum(e.confidence for e in elements) / max(len(elements), 1),
    )


def make_ocr_doc(text_lines, confidences=None):
    page = make_ocr_page(text_lines, confidences)
    return OCRDocumentResult(
        document_id="doc_test_form_001",
        status="OCR_COMPLETED",
        full_text=page.page_text,
        page_count=1,
        pages=[page],
        average_confidence=page.average_confidence,
        processing_time_ms=10.0,
    )


def test_field_label_colon_mapping():
    lines = [
        "EMPLOYEE REGISTRATION FORM",
        "Full Name: Jane Doe",
        "Email Address: jane.doe@enterprise.org",
        "Phone Number: +1-555-0199",
        "Department: Cloud Engineering",
    ]
    ocr_doc = make_ocr_doc(lines)
    detector = FormFieldDetector()
    fields, unreadable, unmapped, warnings = detector.detect_fields(ocr_doc)

    labels = {f.field_label.lower(): f.field_value for f in fields}
    assert "full name" in labels
    assert labels["full name"] == "Jane Doe"
    assert "email address" in labels
    assert labels["email address"] == "jane.doe@enterprise.org"
    assert "phone number" in labels
    assert labels["phone number"] == "+1-555-0199"
    assert "department" in labels
    assert labels["department"] == "Cloud Engineering"
    assert len(unreadable) == 0


def test_adjacent_line_value_mapping():
    lines = [
        "VENDOR APPLICATION FORM",
        "Applicant Name:",
        "Johnathan Smith",
        "Company Name",
        "Acme Technologies LLC",
    ]
    ocr_doc = make_ocr_doc(lines)
    detector = FormFieldDetector()
    fields, unreadable, unmapped, warnings = detector.detect_fields(ocr_doc)

    labels = {f.field_label.lower(): (f.field_value, f.extraction_method) for f in fields}
    assert "applicant name" in labels
    val, method = labels["applicant name"]
    assert val == "Johnathan Smith"
    assert method == "adjacent_line"


def test_checkbox_and_selection_markers():
    lines = [
        "EMPLOYEE BENEFITS SELECTION",
        "[X] Full-time Employee    [ ] Part-time Employee",
        "[✓] Health Insurance Opt-in",
        "[ ] Dental Coverage",
    ]
    ocr_doc = make_ocr_doc(lines)
    detector = FormFieldDetector()
    fields, unreadable, unmapped, warnings = detector.detect_fields(ocr_doc)

    field_map = {f.field_label.lower(): (f.field_value, f.completion_status) for f in fields}
    assert "health insurance opt-in" in field_map
    val, status = field_map["health insurance opt-in"]
    assert val == "Yes"
    assert status == "FILLED"

    assert "dental coverage" in field_map
    val_dent, status_dent = field_map["dental coverage"]
    assert val_dent == "No"
    assert status_dent == "EMPTY"


def test_explicit_required_field_detection():
    lines = [
        "PATIENT INTAKE FORM",
        "Full Name*: Sarah Connor",
        "Date of Birth (Required): 1984-05-12",
        "Emergency Contact (Mandatory):",
        "________________________",
        "Middle Initial: J",
    ]
    ocr_doc = make_ocr_doc(lines)
    detector = FormFieldDetector()
    fields, unreadable, unmapped, warnings = detector.detect_fields(ocr_doc)

    req_map = {f.field_label.lower(): (f.is_required, f.completion_status) for f in fields}
    assert req_map["full name"][0] is True
    assert req_map["full name"][1] == "FILLED"

    assert req_map["date of birth"][0] is True
    assert req_map["date of birth"][1] == "FILLED"

    assert req_map["emergency contact"][0] is True
    assert req_map["emergency contact"][1] == "EMPTY"

    assert req_map["middle initial"][0] is False


def test_form_completion_status_complete():
    lines = [
        "EMPLOYEE REGISTRATION FORM",
        "Form Number: REG-2026-101",
        "Organization: State Department of Licensing",
        "Form Date: 2026-04-15",
        "Full Name*: Eleanor Vance",
        "Email*: eleanor@state.gov",
        "Phone*: 555-0144",
        "Department: Regulatory Affairs",
        "Designation: Chief Inspector",
    ]
    ocr_doc = make_ocr_doc(lines)
    extractor = FormExtractor()
    result = extractor.extract(ocr_doc, document_id="doc_complete")

    assert result.completion_status == "COMPLETE"
    assert result.requires_review is False
    assert result.overall_confidence >= 0.75
    assert len(result.missing_fields) == 0
    assert result.person_name is not None
    assert result.person_name.value == "Eleanor Vance"
    assert result.form_number is not None
    assert result.form_number.value == "REG-2026-101"


def test_form_completion_status_incomplete():
    lines = [
        "EMPLOYEE REGISTRATION FORM",
        "Form Number: REG-2026-102",
        "Full Name*: Thomas Anderson",
        "Email*: ",
        "Phone (Required): ________________",
    ]
    ocr_doc = make_ocr_doc(lines)
    extractor = FormExtractor()
    result = extractor.extract(ocr_doc, document_id="doc_incomplete")

    assert result.completion_status == "INCOMPLETE"
    assert result.requires_review is True
    assert any("Required form field(s)" in r for r in result.review_reasons)
    assert "email" in [m.lower() for m in result.missing_fields]
    assert "phone" in [m.lower() for m in result.missing_fields]


def test_unreadable_degraded_ocr_handling():
    lines = [
        "SECURITY CLEARANCE FORM",
        "Applicant Name: Bruce Wayne",
        "National ID Number: [unreadable]",
        "Security Question Answer: ???",
    ]
    confs = [0.95, 0.95, 0.35, 0.30]
    ocr_doc = make_ocr_doc(lines, confidences=confs)
    extractor = FormExtractor()
    result = extractor.extract(ocr_doc, document_id="doc_unreadable")

    assert result.completion_status == "UNREADABLE"
    assert result.requires_review is True
    assert len(result.unreadable_fields) > 0


def test_date_normalization_unambiguous():
    lines = [
        "APPLICATION FORM",
        "Form Date: 2026-04-15",
        "Submission Deadline: April 30, 2026",
    ]
    ocr_doc = make_ocr_doc(lines)
    extractor = FormExtractor()
    result = extractor.extract(ocr_doc)

    assert result.form_date is not None
    assert result.form_date.value == "2026-04-15"
    assert result.submission_deadline is not None
    assert result.submission_deadline.value == "2026-04-30"


def test_date_ambiguity_warning():
    lines = [
        "FEEDBACK FORM",
        "Form Date: 05/06/2026",
    ]
    ocr_doc = make_ocr_doc(lines)
    extractor = FormExtractor()
    result = extractor.extract(ocr_doc)

    # Both 5 and 6 are <= 12, so month vs day is ambiguous
    assert any("Ambiguous date format" in w for w in result.extraction_warnings)
    assert result.form_date is not None
    assert result.form_date.value == "05/06/2026"  # Preserved original OCR string


def test_multi_line_address_extraction():
    lines = [
        "CLIENT INTAKE FORM",
        "Full Name: Bruce Banner",
        "Address: 700 Culvert Street",
        "Suite 400",
        "Austin, TX 78701",
        "Phone: 555-0188",
    ]
    ocr_doc = make_ocr_doc(lines)
    extractor = FormExtractor()
    result = extractor.extract(ocr_doc)

    assert result.address is not None
    addr_val = result.address.value
    assert "700 Culvert Street" in addr_val
    assert "Suite 400" in addr_val
    assert "Austin, TX 78701" in addr_val


def test_form_metadata_extraction():
    lines = [
        "STATE LICENSING APPLICATION FORM",
        "Form No: LIC-APP-8840",
        "Organization: Department of Commerce",
        "Reference Number: REF-99214",
        "Submission Deadline: 2026-12-31",
    ]
    ocr_doc = make_ocr_doc(lines)
    extractor = FormExtractor()
    result = extractor.extract(ocr_doc)

    assert result.form_type is not None
    assert result.form_type.value == "APPLICATION_FORM"
    assert result.form_number is not None
    assert result.form_number.value == "LIC-APP-8840"
    assert result.organization_name is not None
    assert "Department of Commerce" in result.organization_name.value
    assert result.reference_number is not None
    assert result.reference_number.value == "REF-99214"
    assert result.submission_deadline is not None
    assert result.submission_deadline.value == "2026-12-31"


def test_form_extractor_end_to_end_pipeline():
    lines = [
        "CORPORATE ONBOARDING REGISTRATION FORM",
        "Form #: ONB-2026-55",
        "Organization: Global Logistics Enterprise Corp",
        "Full Name*: Diana Prince",
        "Email*: diana@amazon.org",
        "Phone*: +1-555-8822",
        "Department: Legal & Compliance",
        "Designation: Counsel",
        "Address: 100 Embassy Row, Washington, DC 20008",
        "[X] Background Check Acknowledged",
        "[X] Policy Agreement Signed",
    ]
    ocr_doc = make_ocr_doc(lines)
    extractor = FormExtractor()
    res = extractor.extract(ocr_doc, document_id="doc_onb_001")

    assert isinstance(res, FormExtractionResult)
    assert res.document_id == "doc_onb_001"
    assert res.completion_status == "COMPLETE"
    assert res.requires_review is False
    assert res.overall_confidence > 0.80
    assert len(res.structured_fields) >= 7
    assert res.person_name.value == "Diana Prince"
    assert res.email.value == "diana@amazon.org"
    assert res.phone.value == "+1-555-8822"
    assert res.department.value == "Legal & Compliance"
    assert res.designation.value == "Counsel"
