import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_user, get_db, require_roles
from app.models.ap import ApprovalStatus, POStatus
from app.models.user import User, UserRole
from app.schemas.ap import (
    APApprovalCaseListResponse,
    APApprovalCaseResponse,
    APDecisionCreate,
    BatchGRNIngestRequest,
    BatchIngestResult,
    BatchPOIngestRequest,
    GoodsReceiptCreate,
    GoodsReceiptListResponse,
    GoodsReceiptResponse,
    InvoiceLinkRequest,
    InvoiceLinkResponse,
    PurchaseOrderCreate,
    PurchaseOrderListResponse,
    PurchaseOrderResponse,
    ReconciliationFindingResponse,
    ReconciliationHistoryResponse,
    ReconciliationRunRequest,
    ReconciliationRunResponse,
    VendorCreate,
    VendorListResponse,
    VendorResponse,
)
from app.services.ap.service import APService

logger = logging.getLogger("enterprise_document_intelligence.ap_api")
router = APIRouter()


# ============================================================
# Vendor Endpoints
# ============================================================

@router.post(
    "/vendors",
    response_model=VendorResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create or Register Vendor Master Record",
)
def create_vendor(
    vendor_in: VendorCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
) -> VendorResponse:
    vendor = APService.create_vendor(db, vendor_in)
    return VendorResponse.model_validate(vendor)


@router.get(
    "/vendors",
    response_model=VendorListResponse,
    summary="List Registered Vendors with Pagination",
)
def list_vendors(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    tenant_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> VendorListResponse:
    items, total = APService.list_vendors(db, skip=skip, limit=limit, tenant_id=tenant_id)
    return VendorListResponse(
        items=[VendorResponse.model_validate(v) for v in items],
        total=total,
        page=(skip // limit) + 1,
        page_size=limit,
    )


@router.get(
    "/vendors/{id}",
    response_model=VendorResponse,
    summary="Get Vendor Details by ID",
)
def get_vendor(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> VendorResponse:
    vendor = APService.get_vendor(db, id)
    if not vendor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Vendor ID {id} not found.")
    return VendorResponse.model_validate(vendor)


# ============================================================
# Purchase Order Endpoints
# ============================================================

@router.post(
    "/purchase-orders",
    response_model=PurchaseOrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Purchase Order with Line Items",
)
def create_purchase_order(
    po_in: PurchaseOrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
) -> PurchaseOrderResponse:
    po = APService.create_purchase_order(db, po_in)
    return PurchaseOrderResponse.model_validate(po)


@router.get(
    "/purchase-orders",
    response_model=PurchaseOrderListResponse,
    summary="List Purchase Orders with Pagination",
)
def list_purchase_orders(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    vendor_id: Optional[int] = Query(None),
    tenant_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> PurchaseOrderListResponse:
    items, total = APService.list_purchase_orders(
        db, skip=skip, limit=limit, vendor_id=vendor_id, tenant_id=tenant_id
    )
    return PurchaseOrderListResponse(
        items=[PurchaseOrderResponse.model_validate(p) for p in items],
        total=total,
        page=(skip // limit) + 1,
        page_size=limit,
    )


@router.get(
    "/purchase-orders/{id}",
    response_model=PurchaseOrderResponse,
    summary="Get Purchase Order Details with Line Items",
)
def get_purchase_order(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> PurchaseOrderResponse:
    po = APService.get_purchase_order(db, id)
    if not po:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Purchase Order ID {id} not found.")
    return PurchaseOrderResponse.model_validate(po)


# ============================================================
# Goods Receipt (GRN) Endpoints
# ============================================================

@router.post(
    "/goods-receipts",
    response_model=GoodsReceiptResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Goods Receipt Note (GRN) with Delivery Lines",
)
def create_goods_receipt(
    grn_in: GoodsReceiptCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
) -> GoodsReceiptResponse:
    grn = APService.create_goods_receipt(db, grn_in, received_by_user_id=current_user.id)
    return GoodsReceiptResponse.model_validate(grn)


@router.get(
    "/goods-receipts",
    response_model=GoodsReceiptListResponse,
    summary="List Goods Receipts with Pagination",
)
def list_goods_receipts(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    po_id: Optional[int] = Query(None),
    tenant_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> GoodsReceiptListResponse:
    items, total = APService.list_goods_receipts(
        db, skip=skip, limit=limit, po_id=po_id, tenant_id=tenant_id
    )
    return GoodsReceiptListResponse(
        items=[GoodsReceiptResponse.model_validate(g) for g in items],
        total=total,
        page=(skip // limit) + 1,
        page_size=limit,
    )


@router.get(
    "/goods-receipts/{id}",
    response_model=GoodsReceiptResponse,
    summary="Get Goods Receipt Details",
)
def get_goods_receipt(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> GoodsReceiptResponse:
    grn = APService.get_goods_receipt(db, id)
    if not grn:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Goods Receipt ID {id} not found.")
    return GoodsReceiptResponse.model_validate(grn)


# ============================================================
# Invoice Linkage & Multi-Way Reconciliation
# ============================================================

@router.post(
    "/reconciliation/link",
    response_model=InvoiceLinkResponse,
    summary="Link Extracted Invoice to Purchase Order and Goods Receipt",
)
def link_invoice(
    link_in: InvoiceLinkRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
) -> InvoiceLinkResponse:
    success, msg, po, grn = APService.link_invoice_to_po_grn(
        db=db,
        invoice_id=link_in.invoice_id,
        po_id=link_in.po_id,
        grn_id=link_in.grn_id,
        po_reference=link_in.po_reference,
    )
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)

    return InvoiceLinkResponse(
        invoice_id=link_in.invoice_id,
        po_id=po.id if po else None,
        po_number=po.po_number if po else None,
        grn_id=grn.id if grn else None,
        grn_number=grn.grn_number if grn else None,
        linked=True,
        message=msg,
    )


@router.post(
    "/reconciliation/run",
    response_model=ReconciliationRunResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute Deterministic Multi-Way Financial Reconciliation",
)
def run_reconciliation(
    run_in: ReconciliationRunRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
) -> ReconciliationRunResponse:
    try:
        rec_run = APService.run_reconciliation(
            db=db,
            invoice_id=run_in.invoice_id,
            po_id=run_in.po_id,
            grn_id=run_in.grn_id,
            match_mode=run_in.match_mode,
            custom_tolerances=run_in.custom_tolerances,
            executed_by_user_id=current_user.id,
        )
        return ReconciliationRunResponse.model_validate(rec_run)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except Exception as exc:
        logger.error(f"Reconciliation error: {exc}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Reconciliation failed: {exc}")


@router.get(
    "/reconciliation/history",
    response_model=ReconciliationHistoryResponse,
    summary="List Historical Reconciliation Runs with Pagination",
)
def list_reconciliation_history(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    invoice_id: Optional[int] = Query(None),
    tenant_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ReconciliationHistoryResponse:
    items, total = APService.list_reconciliation_history(
        db, skip=skip, limit=limit, invoice_id=invoice_id, tenant_id=tenant_id
    )
    return ReconciliationHistoryResponse(
        items=[ReconciliationRunResponse.model_validate(r) for r in items],
        total=total,
        page=(skip // limit) + 1,
        page_size=limit,
    )


@router.get(
    "/reconciliation/{id}",
    response_model=ReconciliationRunResponse,
    summary="Get Reconciliation Run Details with Explainable Findings",
)
def get_reconciliation_run(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ReconciliationRunResponse:
    run = APService.get_reconciliation_run(db, id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Reconciliation run ID {id} not found.")
    return ReconciliationRunResponse.model_validate(run)


@router.get(
    "/reconciliation/{id}/findings",
    response_model=List[ReconciliationFindingResponse],
    summary="List Discrepancy Findings for a Specific Reconciliation Run",
)
def get_reconciliation_findings(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> List[ReconciliationFindingResponse]:
    run = APService.get_reconciliation_run(db, id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Reconciliation run ID {id} not found.")
    return [ReconciliationFindingResponse.model_validate(f) for f in run.findings]


# ============================================================
# AP Approval Cases & Decisions
# ============================================================

@router.get(
    "/approval-cases",
    response_model=APApprovalCaseListResponse,
    summary="List AP Approval Cases with Pagination",
)
def list_approval_cases(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    case_status: Optional[ApprovalStatus] = Query(None, alias="status"),
    tenant_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
) -> APApprovalCaseListResponse:
    items, total = APService.list_approval_cases(
        db, skip=skip, limit=limit, status=case_status, tenant_id=tenant_id
    )
    return APApprovalCaseListResponse(
        items=[APApprovalCaseResponse.model_validate(c) for c in items],
        total=total,
        page=(skip // limit) + 1,
        page_size=limit,
    )


@router.get(
    "/approval-cases/{id}",
    response_model=APApprovalCaseResponse,
    summary="Get AP Approval Case Details and Decision History",
)
def get_approval_case(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
) -> APApprovalCaseResponse:
    case = APService.get_approval_case(db, id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Approval case ID {id} not found.")
    return APApprovalCaseResponse.model_validate(case)


@router.post(
    "/approval-cases/{id}/decision",
    response_model=APApprovalCaseResponse,
    summary="Record Human Sign-Off, Rejection, or Override Decision",
)
def record_decision(
    id: int,
    decision_in: APDecisionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
) -> APApprovalCaseResponse:
    try:
        case = APService.record_decision(
            db=db,
            case_id=id,
            decision_in=decision_in,
            current_user=current_user,
        )
        return APApprovalCaseResponse.model_validate(case)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


# ============================================================
# Batch Ingestion Endpoints (JSON / CSV bulk import)
# ============================================================

@router.post(
    "/batch-ingest/purchase-orders",
    response_model=BatchIngestResult,
    summary="Batch Ingest Purchase Orders",
)
def batch_ingest_purchase_orders(
    batch_in: BatchPOIngestRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
) -> BatchIngestResult:
    created = 0
    errors: List[str] = []
    for po_in in batch_in.purchase_orders:
        try:
            APService.create_purchase_order(db, po_in)
            created += 1
        except Exception as exc:
            errors.append(f"Failed to ingest PO #{po_in.po_number}: {exc}")

    return BatchIngestResult(
        total_submitted=len(batch_in.purchase_orders),
        successfully_created=created,
        errors=errors,
    )


@router.post(
    "/batch-ingest/goods-receipts",
    response_model=BatchIngestResult,
    summary="Batch Ingest Goods Receipt Notes",
)
def batch_ingest_goods_receipts(
    batch_in: BatchGRNIngestRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
) -> BatchIngestResult:
    created = 0
    errors: List[str] = []
    for grn_in in batch_in.goods_receipts:
        try:
            APService.create_goods_receipt(db, grn_in, received_by_user_id=current_user.id)
            created += 1
        except Exception as exc:
            errors.append(f"Failed to ingest GRN #{grn_in.grn_number}: {exc}")

    return BatchIngestResult(
        total_submitted=len(batch_in.goods_receipts),
        successfully_created=created,
        errors=errors,
    )
