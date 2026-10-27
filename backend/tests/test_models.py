import uuid
from datetime import datetime, date, timezone
from sqlalchemy.orm import Session
from app.database.base_class import Base
from app.models import (
    User,
    UserRole,
    Document,
    DocumentVersion,
    DocumentStatus,
    DocumentType,
    Classification,
    ExtractedField,
    InvoiceDetails,
    InvoiceLineItem,
    ContractDetails,
    ContractClause,
    FormDetails,
    ValidationResult,
    ValidationStatus,
    ReviewQueue,
    ReviewCorrection,
    ReviewStatus,
    ReviewPriority,
    PIIDetection,
    PIIType,
    Notification,
    NotificationType,
    MLModel,
    ModelVersion,
    Experiment,
    DriftMetric,
    AuditLog,
)


def test_all_twenty_tables_registered():
    """Verify that all 20 required tables exist in SQLAlchemy metadata."""
    expected_tables = {
        "users",
        "documents",
        "document_versions",
        "classifications",
        "extracted_fields",
        "invoice_details",
        "invoice_line_items",
        "contract_details",
        "contract_clauses",
        "form_details",
        "validation_results",
        "review_queue",
        "review_corrections",
        "pii_detections",
        "notifications",
        "models",
        "model_versions",
        "experiments",
        "drift_metrics",
        "audit_logs",
    }
    actual_tables = set(Base.metadata.tables.keys())
    for table_name in expected_tables:
        assert table_name in actual_tables, f"Table '{table_name}' was not found in registered tables!"


def test_user_creation_and_query(db_session: Session):
    """Test User model insertion, retrieval, and role defaults."""
    user = User(
        email="test_admin@enterprise.com",
        username="admin_user",
        hashed_password="secure_hashed_password",
        full_name="Admin Test",
        role=UserRole.ADMIN,
        is_superuser=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    assert user.id is not None
    assert user.role == UserRole.ADMIN
    assert user.is_active is True
    assert user.is_superuser is True


def test_document_and_related_entities(db_session: Session):
    """Test Document model and child relationships (classification, invoice, line items, validation)."""
    doc_uuid = str(uuid.uuid4())
    doc = Document(
        document_id=doc_uuid,
        filename="INV-2026-001.pdf",
        original_filename="invoice_acme.pdf",
        file_path="/storage/uploads/inv-2026-001.pdf",
        file_size_bytes=102400,
        file_type="application/pdf",
        file_hash="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        status=DocumentStatus.UPLOADED,
        ocr_raw_text="Invoice #INV-2026-001 Acme Corp Total: 50000",
        ocr_confidence=0.96,
    )
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(doc)

    assert doc.id is not None
    assert doc.document_id == doc_uuid

    # Add Classification
    classification = Classification(
        document_id=doc.id,
        predicted_type=DocumentType.INVOICE,
        confidence=0.98,
        model_version="classifier-v1.0",
        inference_time_ms=45.2,
    )
    db_session.add(classification)

    # Add InvoiceDetails
    invoice = InvoiceDetails(
        document_id=doc.id,
        invoice_number="INV-2026-001",
        vendor_name="Acme Corporation",
        subtotal=45000.00,
        tax_amount=5000.00,
        total_amount=50000.00,
        currency="INR",
        invoice_date=date(2026, 9, 1),
        due_date=date(2026, 10, 1),
        is_overdue=False,
    )
    db_session.add(invoice)
    db_session.commit()
    db_session.refresh(invoice)

    # Add Line Item
    item = InvoiceLineItem(
        invoice_id=invoice.id,
        line_number=1,
        description="Enterprise Software License",
        quantity=1.0,
        unit_price=45000.00,
        line_total=45000.00,
        tax_rate=18.0,
    )
    db_session.add(item)

    # Add Validation Result
    val_res = ValidationResult(
        document_id=doc.id,
        status=ValidationStatus.PASS,
        validation_type="MATH_CONSISTENCY",
        field_name="total_amount",
        message="Subtotal + Tax matches Total Amount perfectly.",
        severity="INFO",
    )
    db_session.add(val_res)
    db_session.commit()

    # Query back via document relationships
    retrieved_doc = db_session.query(Document).filter_by(id=doc.id).first()
    assert retrieved_doc is not None
    assert retrieved_doc.classification.predicted_type == DocumentType.INVOICE
    assert retrieved_doc.invoice_details.total_amount == 50000.00
    assert len(retrieved_doc.invoice_details.line_items) == 1
    assert retrieved_doc.invoice_details.line_items[0].description == "Enterprise Software License"
    assert len(retrieved_doc.validation_results) == 1


def test_contract_and_clauses(db_session: Session):
    """Test ContractDetails and ContractClause relationship."""
    doc = Document(
        document_id=str(uuid.uuid4()),
        filename="contract_nda.pdf",
        original_filename="nda.pdf",
        file_path="/storage/uploads/nda.pdf",
        file_size_bytes=204800,
        file_type="application/pdf",
        file_hash="hash_12345",
        status=DocumentStatus.PROCESSED,
    )
    db_session.add(doc)
    db_session.commit()

    contract = ContractDetails(
        document_id=doc.id,
        contract_title="Mutual Non-Disclosure Agreement",
        parties='["Alpha Corp", "Beta LLC"]',
        effective_date=date(2026, 1, 1),
        expiration_date=date(2027, 1, 1),
        notice_period_days=30,
        governing_law="State of California",
        contract_summary="Standard mutual NDA protecting proprietary business data.",
    )
    db_session.add(contract)
    db_session.commit()
    db_session.refresh(contract)

    clause = ContractClause(
        contract_id=contract.id,
        clause_type="termination",
        clause_text="Either party may terminate upon 30 days written notice.",
        confidence=0.92,
        requires_human_attention=False,
        risk_level="LOW",
    )
    db_session.add(clause)
    db_session.commit()

    assert len(contract.clauses) == 1
    assert contract.clauses[0].clause_type == "termination"


def test_review_queue_and_corrections(db_session: Session):
    """Test ReviewQueue and human reviewer correction workflow."""
    reviewer = User(
        email="reviewer@enterprise.com",
        username="reviewer1",
        hashed_password="pw",
        role=UserRole.REVIEWER,
    )
    db_session.add(reviewer)

    doc = Document(
        document_id=str(uuid.uuid4()),
        filename="uncertain_doc.pdf",
        original_filename="scan.pdf",
        file_path="/storage/uploads/scan.pdf",
        file_size_bytes=50000,
        file_type="application/pdf",
        file_hash="hash_uncertain",
        status=DocumentStatus.REVIEW_REQUIRED,
    )
    db_session.add(doc)
    db_session.commit()

    review_item = ReviewQueue(
        document_id=doc.id,
        priority=ReviewPriority.HIGH,
        reason="Low OCR confidence on vendor name (0.54)",
        status=ReviewStatus.PENDING,
        assigned_to_id=reviewer.id,
    )
    db_session.add(review_item)
    db_session.commit()
    db_session.refresh(review_item)

    # Reviewer submits a correction
    correction = ReviewCorrection(
        review_id=review_item.id,
        document_id=doc.id,
        field_name="vendor_name",
        original_value="Acne Corp",
        corrected_value="Acme Corp",
        reviewer_id=reviewer.id,
        is_training_candidate=True,
    )
    db_session.add(correction)
    db_session.commit()

    assert len(review_item.corrections) == 1
    assert review_item.corrections[0].corrected_value == "Acme Corp"


def test_pii_detection(db_session: Session):
    """Test PIIDetection model."""
    doc = Document(
        document_id=str(uuid.uuid4()),
        filename="form_sample.pdf",
        original_filename="form.pdf",
        file_path="/storage/uploads/form.pdf",
        file_size_bytes=60000,
        file_type="application/pdf",
        file_hash="hash_form",
        status=DocumentStatus.PROCESSED,
    )
    db_session.add(doc)
    db_session.commit()

    pii = PIIDetection(
        document_id=doc.id,
        pii_type=PIIType.EMAIL,
        original_text="rahul@example.com",
        redacted_text="r***l@example.com",
        start_char=10,
        end_char=27,
        confidence=0.99,
        is_redacted=True,
    )
    db_session.add(pii)
    db_session.commit()

    assert pii.id is not None
    assert pii.pii_type == PIIType.EMAIL


def test_ml_models_and_drift(db_session: Session):
    """Test MLModel, ModelVersion, Experiment, and DriftMetric entities."""
    ml_model = MLModel(
        name="document_classifier",
        task_type="CLASSIFICATION",
        description="Multiclass document classifier for invoices, contracts, forms",
    )
    db_session.add(ml_model)
    db_session.commit()
    db_session.refresh(ml_model)

    version = ModelVersion(
        model_id=ml_model.id,
        version_tag="v1.0.0",
        artifact_uri="models/registry/classifier/v1.0.0.tar.gz",
        framework="pytorch",
        is_production=True,
        approval_status="APPROVED",
    )
    db_session.add(version)

    experiment = Experiment(
        experiment_name="classifier_baseline",
        run_id="mlflow_run_789456",
        model_id=ml_model.id,
        dataset_version="dvc_dataset_v1",
        status="FINISHED",
        duration_seconds=124.5,
    )
    db_session.add(experiment)

    drift = DriftMetric(
        metric_name="document_type_distribution",
        metric_type="PSI",
        calculated_value=0.12,
        threshold=0.25,
        status="NORMAL",
        sample_count=500,
    )
    db_session.add(drift)
    db_session.commit()

    assert ml_model.id is not None
    assert len(ml_model.versions) == 1
    assert drift.status == "NORMAL"


def test_audit_log(db_session: Session):
    """Test AuditLog creation."""
    log = AuditLog(
        action="DOCUMENT_UPLOAD",
        resource_type="DOCUMENT",
        resource_id="doc_123",
        details='{"filename": "test.pdf"}',
        ip_address="127.0.0.1",
    )
    db_session.add(log)
    db_session.commit()

    assert log.id is not None
    assert log.action == "DOCUMENT_UPLOAD"
