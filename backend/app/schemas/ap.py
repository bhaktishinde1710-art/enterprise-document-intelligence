from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field
from app.models.ap import (
    POStatus,
    GRNStatus,
    MatchMode,
    ReconciliationStatus,
    FindingSeverity,
    ApprovalStatus,
)


# ============================================================
# Matching Tolerance Configuration
# ============================================================
class MatchingToleranceConfig(BaseModel):
    """
    Configurable tolerance thresholds for deterministic AP financial reconciliation.
    Uses Python Decimal for exact financial math.
    """
    price_tolerance_absolute: Decimal = Field(default=Decimal("25.00"), description="Max absolute unit price variance allowed without review")
    price_tolerance_percentage: Decimal = Field(default=Decimal("0.01"), description="Max percentage unit price variance allowed (e.g. 0.01 = 1%)")
    quantity_tolerance_units: Decimal = Field(default=Decimal("0.00"), description="Max absolute quantity difference allowed")
    quantity_tolerance_percentage: Decimal = Field(default=Decimal("0.00"), description="Max percentage quantity variance allowed")
    total_amount_tolerance_absolute: Decimal = Field(default=Decimal("1.00"), description="Max rounding tolerance on total invoice amount")
    tax_tolerance_absolute: Decimal = Field(default=Decimal("0.50"), description="Max tax rounding difference allowed")
    allow_over_delivery: bool = Field(default=False, description="Whether deliveries exceeding PO quantities are tolerated")
    over_delivery_tolerance_percentage: Decimal = Field(default=Decimal("0.00"), description="Allowed over-delivery percentage if enabled")
    require_receipt_for_goods: bool = Field(default=True, description="Enforce 3-way match for physical goods")
    allow_non_po_invoices: bool = Field(default=True, description="Allow invoices lacking PO references under non-PO policy")
    auto_stp_threshold_amount: Decimal = Field(default=Decimal("50000.00"), description="Max total amount eligible for auto straight-through approval")

    model_config = ConfigDict(from_attributes=True)


# ============================================================
# Vendor Schemas
# ============================================================
class VendorBase(BaseModel):
    vendor_code: str = Field(..., max_length=50)
    name: str = Field(..., max_length=255)
    tax_id: Optional[str] = Field(None, max_length=50)
    address: Optional[str] = None
    contact_email: Optional[str] = Field(None, max_length=255)
    contact_phone: Optional[str] = Field(None, max_length=50)
    currency: str = Field(default="INR", max_length=10)
    payment_terms: Optional[str] = Field(default="NET30", max_length=100)
    is_active: bool = True
    tenant_id: Optional[str] = Field(default="default_tenant", max_length=64)


class VendorCreate(VendorBase):
    pass


class VendorUpdate(BaseModel):
    name: Optional[str] = None
    tax_id: Optional[str] = None
    address: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    currency: Optional[str] = None
    payment_terms: Optional[str] = None
    is_active: Optional[bool] = None


class VendorResponse(VendorBase):
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class VendorListResponse(BaseModel):
    items: List[VendorResponse]
    total: int
    page: int = 1
    page_size: int = 50


# ============================================================
# Purchase Order Schemas
# ============================================================
class PurchaseOrderLineBase(BaseModel):
    line_number: int = Field(default=1, ge=1)
    item_code: Optional[str] = Field(None, max_length=100)
    description: str
    quantity: Decimal = Field(..., gt=0)
    unit_price: Decimal = Field(..., ge=0)
    uom: str = Field(default="EA", max_length=20)
    line_total: Optional[Decimal] = None
    tax_rate: Optional[Decimal] = Field(default=Decimal("0.00"), ge=0)
    discount_amount: Optional[Decimal] = Field(default=Decimal("0.00"), ge=0)


class PurchaseOrderLineCreate(PurchaseOrderLineBase):
    pass


class PurchaseOrderLineResponse(PurchaseOrderLineBase):
    id: int
    po_id: int
    line_total: Decimal
    received_quantity: Decimal
    invoiced_quantity: Decimal
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class PurchaseOrderBase(BaseModel):
    po_number: str = Field(..., max_length=100)
    vendor_id: Optional[int] = None
    vendor_name: str = Field(..., max_length=255)
    order_date: date
    expected_delivery_date: Optional[date] = None
    status: POStatus = POStatus.ISSUED
    currency: str = Field(default="INR", max_length=10)
    subtotal: Optional[Decimal] = None
    tax_amount: Optional[Decimal] = Decimal("0.00")
    freight_amount: Optional[Decimal] = Decimal("0.00")
    discount_amount: Optional[Decimal] = Decimal("0.00")
    total_amount: Optional[Decimal] = None
    payment_terms: Optional[str] = Field(None, max_length=100)
    notes: Optional[str] = None
    tenant_id: Optional[str] = Field(default="default_tenant", max_length=64)


class PurchaseOrderCreate(PurchaseOrderBase):
    lines: List[PurchaseOrderLineCreate] = Field(..., min_length=1)


class PurchaseOrderResponse(PurchaseOrderBase):
    id: int
    subtotal: Decimal
    tax_amount: Decimal
    freight_amount: Decimal
    discount_amount: Decimal
    total_amount: Decimal
    lines: List[PurchaseOrderLineResponse] = []
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class PurchaseOrderListResponse(BaseModel):
    items: List[PurchaseOrderResponse]
    total: int
    page: int = 1
    page_size: int = 50


# ============================================================
# Goods Receipt Schemas
# ============================================================
class GoodsReceiptLineBase(BaseModel):
    line_number: int = Field(default=1, ge=1)
    po_line_id: Optional[int] = None
    item_code: Optional[str] = Field(None, max_length=100)
    description: str
    received_quantity: Decimal = Field(..., ge=0)
    accepted_quantity: Decimal = Field(..., ge=0)
    rejected_quantity: Decimal = Field(default=Decimal("0.00"), ge=0)
    uom: str = Field(default="EA", max_length=20)
    rejection_reason: Optional[str] = None


class GoodsReceiptLineCreate(GoodsReceiptLineBase):
    pass


class GoodsReceiptLineResponse(GoodsReceiptLineBase):
    id: int
    grn_id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class GoodsReceiptBase(BaseModel):
    grn_number: str = Field(..., max_length=100)
    po_id: Optional[int] = None
    po_number: Optional[str] = Field(None, max_length=100)
    vendor_id: Optional[int] = None
    vendor_name: Optional[str] = Field(None, max_length=255)
    receipt_date: date
    carrier_tracking_number: Optional[str] = Field(None, max_length=100)
    delivery_note_ref: Optional[str] = Field(None, max_length=100)
    status: GRNStatus = GRNStatus.RECEIVED
    notes: Optional[str] = None
    tenant_id: Optional[str] = Field(default="default_tenant", max_length=64)


class GoodsReceiptCreate(GoodsReceiptBase):
    lines: List[GoodsReceiptLineCreate] = Field(..., min_length=1)


class GoodsReceiptResponse(GoodsReceiptBase):
    id: int
    received_by_user_id: Optional[int] = None
    lines: List[GoodsReceiptLineResponse] = []
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class GoodsReceiptListResponse(BaseModel):
    items: List[GoodsReceiptResponse]
    total: int
    page: int = 1
    page_size: int = 50


# ============================================================
# Invoice Link & Allocation Schemas
# ============================================================
class InvoiceLinkRequest(BaseModel):
    invoice_id: int
    po_id: Optional[int] = None
    grn_id: Optional[int] = None
    po_reference: Optional[str] = None


class InvoiceLinkResponse(BaseModel):
    invoice_id: int
    po_id: Optional[int] = None
    po_number: Optional[str] = None
    grn_id: Optional[int] = None
    grn_number: Optional[str] = None
    linked: bool
    message: str


# ============================================================
# Reconciliation Run & Findings Schemas
# ============================================================
class ReconciliationRunRequest(BaseModel):
    invoice_id: int
    po_id: Optional[int] = None
    grn_id: Optional[int] = None
    match_mode: Optional[MatchMode] = None
    custom_tolerances: Optional[MatchingToleranceConfig] = None


class ReconciliationFindingResponse(BaseModel):
    id: int
    reconciliation_run_id: int
    finding_code: str
    rule_id: str
    rule_version: str
    severity: FindingSeverity
    title: str
    description: str
    invoice_id: Optional[int] = None
    invoice_line_id: Optional[int] = None
    po_id: Optional[int] = None
    po_line_id: Optional[int] = None
    grn_id: Optional[int] = None
    grn_line_id: Optional[int] = None
    expected_value: Optional[str] = None
    actual_value: Optional[str] = None
    variance_amount: Optional[Decimal] = None
    variance_percentage: Optional[Decimal] = None
    tolerance_threshold: Optional[str] = None
    is_review_required: bool
    source_evidence: Optional[Dict[str, Any]] = None
    recommended_action: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReconciliationRunResponse(BaseModel):
    id: int
    run_number: str
    invoice_id: int
    po_id: Optional[int] = None
    grn_id: Optional[int] = None
    match_mode: MatchMode
    status: ReconciliationStatus
    ruleset_version: str
    rules_applied_snapshot: Optional[Dict[str, Any]] = None
    input_summary_snapshot: Optional[Dict[str, Any]] = None
    execution_duration_ms: Optional[float] = None
    summary: Optional[str] = None
    findings: List[ReconciliationFindingResponse] = []
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReconciliationHistoryResponse(BaseModel):
    items: List[ReconciliationRunResponse]
    total: int
    page: int = 1
    page_size: int = 50


# ============================================================
# Approval Case & Decision Schemas
# ============================================================
class APDecisionCreate(BaseModel):
    action: str = Field(..., description="APPROVED, REJECTED, ESCALATED, PRICE_TOLERANCE_OVERRIDDEN, COMMENT_ADDED")
    comment: str = Field(..., min_length=2)
    justification_category: Optional[str] = None


class APDecisionHistoryResponse(BaseModel):
    id: int
    approval_case_id: int
    user_id: Optional[int] = None
    action: str
    comment: str
    justification_category: Optional[str] = None
    previous_status: str
    new_status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class APApprovalCaseResponse(BaseModel):
    id: int
    case_number: str
    invoice_id: int
    reconciliation_run_id: int
    status: ApprovalStatus
    approval_tier: str
    required_approver_role: str
    total_variance_amount: Decimal
    priority: str
    assigned_to_user_id: Optional[int] = None
    final_decision: Optional[str] = None
    final_decision_at: Optional[datetime] = None
    decision_history: List[APDecisionHistoryResponse] = []
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class APApprovalCaseListResponse(BaseModel):
    items: List[APApprovalCaseResponse]
    total: int
    page: int = 1
    page_size: int = 50


# ============================================================
# Batch Ingestion Schemas
# ============================================================
class BatchPOIngestRequest(BaseModel):
    purchase_orders: List[PurchaseOrderCreate]


class BatchGRNIngestRequest(BaseModel):
    goods_receipts: List[GoodsReceiptCreate]


class BatchIngestResult(BaseModel):
    total_submitted: int
    successfully_created: int
    errors: List[str] = []
