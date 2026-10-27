import pytest
from datetime import datetime, date, timezone
from pydantic import ValidationError
from app.models.user import UserRole
from app.models.document import DocumentStatus, DocumentType
from app.models.review import ReviewPriority, ReviewStatus
from app.schemas import (
    UserCreate,
    UserResponse,
    DocumentResponse,
    InvoiceDetailsResponse,
    InvoiceLineItemResponse,
    ContractDetailsResponse,
    ContractClauseResponse,
    FormDetailsResponse,
    ValidationResultResponse,
    ReviewQueueResponse,
    ReviewCorrectionCreate,
    PIIDetectionResponse,
    HealthResponse,
)


def test_user_schema_validation():
    """Verify UserCreate validation rules."""
    valid_data = {
        "email": "user@enterprise.com",
        "username": "testuser",
        "password": "strongpassword123",
        "role": UserRole.EMPLOYEE,
    }
    user = UserCreate(**valid_data)
    assert user.email == "user@enterprise.com"

    # Invalid email check
    invalid_data = {**valid_data, "email": "not-an-email"}
    with pytest.raises(ValidationError):
        UserCreate(**invalid_data)


def test_health_response_schema():
    """Verify HealthResponse structure and types."""
    health = HealthResponse(
        status="healthy",
        database="connected",
        engine="postgresql",
        latency_ms=1.25,
        environment="development",
        version="1.0.0",
    )
    assert health.status == "healthy"
    assert health.latency_ms == 1.25
    assert health.error is None


def test_invoice_details_response_schema():
    """Verify InvoiceDetailsResponse schema nesting."""
    invoice_data = {
        "id": 1,
        "document_id": 10,
        "invoice_number": "INV-2026-99",
        "vendor_name": "Tech Corp",
        "total_amount": 10500.50,
        "currency": "INR",
        "is_overdue": False,
        "line_items": [
            {
                "id": 1,
                "invoice_id": 1,
                "line_number": 1,
                "description": "Cloud Hosting",
                "quantity": 1.0,
                "unit_price": 10500.50,
                "line_total": 10500.50,
            }
        ],
    }
    schema = InvoiceDetailsResponse(**invoice_data)
    assert schema.invoice_number == "INV-2026-99"
    assert len(schema.line_items) == 1
    assert schema.line_items[0].description == "Cloud Hosting"
