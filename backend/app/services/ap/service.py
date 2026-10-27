import json
import logging
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, joinedload

from app.models.ap import (
    APApprovalCase,
    APDecisionHistory,
    ApprovalStatus,
    FindingSeverity,
    GoodsReceipt,
    GoodsReceiptLine,
    GRNStatus,
    InvoiceLineAllocation,
    InvoicePOAllocation,
    MatchMode,
    POStatus,
    PurchaseOrder,
    PurchaseOrderLine,
    ReconciliationFinding,
    ReconciliationRun,
    ReconciliationStatus,
    Vendor,
)
from app.models.audit import AuditLog
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.user import User, UserRole
from app.schemas.ap import (
    APDecisionCreate,
    GoodsReceiptCreate,
    MatchingToleranceConfig,
    PurchaseOrderCreate,
    VendorCreate,
    VendorUpdate,
)
from app.services.ap.matcher import (
    ReconciliationResult,
    ThreeWayMatchingEngine,
    to_decimal,
)

logger = logging.getLogger("enterprise_document_intelligence.ap_service")


class APService:
    """
    Accounts Payable Domain & Reconciliation Management Service.
    Coordinates Master Data, Purchase Orders, Goods Receipts, Allocations,
    Reconciliation Execution, Discrepancies, and Approval Workflows.
    """

    # ============================================================
    # Vendor Operations
    # ============================================================

    @staticmethod
    def create_vendor(db: Session, vendor_in: VendorCreate) -> Vendor:
        existing = db.execute(
            select(Vendor).where(
                (Vendor.vendor_code == vendor_in.vendor_code)
                | (func.lower(Vendor.name) == vendor_in.name.lower().strip())
            )
        ).scalars().first()
        if existing:
            return existing

        vendor = Vendor(
            vendor_code=vendor_in.vendor_code.strip().upper(),
            name=vendor_in.name.strip(),
            tax_id=vendor_in.tax_id.strip() if vendor_in.tax_id else None,
            address=vendor_in.address,
            contact_email=vendor_in.contact_email,
            contact_phone=vendor_in.contact_phone,
            currency=vendor_in.currency.upper(),
            payment_terms=vendor_in.payment_terms,
            is_active=vendor_in.is_active,
            tenant_id=vendor_in.tenant_id or "default_tenant",
        )
        db.add(vendor)
        db.commit()
        db.refresh(vendor)
        return vendor

    @staticmethod
    def get_vendor(db: Session, vendor_id: int) -> Optional[Vendor]:
        return db.get(Vendor, vendor_id)

    @staticmethod
    def list_vendors(
        db: Session,
        skip: int = 0,
        limit: int = 50,
        tenant_id: Optional[str] = None,
    ) -> Tuple[List[Vendor], int]:
        query = select(Vendor)
        if tenant_id:
            query = query.where(Vendor.tenant_id == tenant_id)
        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
        items = db.execute(query.order_by(Vendor.name).offset(skip).limit(limit)).scalars().all()
        return list(items), total

    # ============================================================
    # Purchase Order Operations
    # ============================================================

    @staticmethod
    def create_purchase_order(db: Session, po_in: PurchaseOrderCreate) -> PurchaseOrder:
        # Check if PO already exists
        existing = db.execute(
            select(PurchaseOrder).where(PurchaseOrder.po_number == po_in.po_number.strip())
        ).scalars().first()
        if existing:
            return existing

        # Ensure or resolve vendor
        vendor_id = po_in.vendor_id
        if not vendor_id and po_in.vendor_name:
            v = db.execute(
                select(Vendor).where(func.lower(Vendor.name) == po_in.vendor_name.lower().strip())
            ).scalars().first()
            if v:
                vendor_id = v.id

        # Calculate line totals & subtotal using Decimal
        computed_subtotal = Decimal("0.00")
        for line in po_in.lines:
            line_tot = (line.quantity * line.unit_price) - (line.discount_amount or Decimal("0.00"))
            line.line_total = line_tot
            computed_subtotal += line_tot

        subtotal = po_in.subtotal or computed_subtotal
        tax_amount = po_in.tax_amount or Decimal("0.00")
        freight_amount = po_in.freight_amount or Decimal("0.00")
        discount_amount = po_in.discount_amount or Decimal("0.00")
        total_amount = po_in.total_amount or (subtotal + tax_amount + freight_amount - discount_amount)

        po = PurchaseOrder(
            po_number=po_in.po_number.strip().upper(),
            vendor_id=vendor_id,
            vendor_name=po_in.vendor_name.strip(),
            order_date=po_in.order_date,
            expected_delivery_date=po_in.expected_delivery_date,
            status=po_in.status,
            currency=po_in.currency.upper(),
            subtotal=subtotal,
            tax_amount=tax_amount,
            freight_amount=freight_amount,
            discount_amount=discount_amount,
            total_amount=total_amount,
            payment_terms=po_in.payment_terms,
            notes=po_in.notes,
            tenant_id=po_in.tenant_id or "default_tenant",
        )
        db.add(po)
        db.flush()

        # Add lines
        for l_in in po_in.lines:
            po_line = PurchaseOrderLine(
                po_id=po.id,
                line_number=l_in.line_number,
                item_code=l_in.item_code.strip() if l_in.item_code else None,
                description=l_in.description.strip(),
                quantity=l_in.quantity,
                unit_price=l_in.unit_price,
                uom=l_in.uom,
                line_total=l_in.line_total or (l_in.quantity * l_in.unit_price),
                tax_rate=l_in.tax_rate or Decimal("0.00"),
                discount_amount=l_in.discount_amount or Decimal("0.00"),
                received_quantity=Decimal("0.00"),
                invoiced_quantity=Decimal("0.00"),
            )
            db.add(po_line)

        db.commit()
        db.refresh(po)
        return po

    @staticmethod
    def get_purchase_order(db: Session, po_id: int) -> Optional[PurchaseOrder]:
        return db.execute(
            select(PurchaseOrder)
            .options(joinedload(PurchaseOrder.lines))
            .where(PurchaseOrder.id == po_id)
        ).scalars().first()

    @staticmethod
    def get_purchase_order_by_number(db: Session, po_number: str) -> Optional[PurchaseOrder]:
        return db.execute(
            select(PurchaseOrder)
            .options(joinedload(PurchaseOrder.lines))
            .where(PurchaseOrder.po_number == po_number.strip().upper())
        ).scalars().first()

    @staticmethod
    def list_purchase_orders(
        db: Session,
        skip: int = 0,
        limit: int = 50,
        vendor_id: Optional[int] = None,
        tenant_id: Optional[str] = None,
    ) -> Tuple[List[PurchaseOrder], int]:
        query = select(PurchaseOrder).options(joinedload(PurchaseOrder.lines))
        if vendor_id:
            query = query.where(PurchaseOrder.vendor_id == vendor_id)
        if tenant_id:
            query = query.where(PurchaseOrder.tenant_id == tenant_id)
        total = db.scalar(select(func.count()).select_from(PurchaseOrder)) or 0
        items = db.execute(query.order_by(desc(PurchaseOrder.order_date)).offset(skip).limit(limit)).unique().scalars().all()
        return list(items), total

    # ============================================================
    # Goods Receipt (GRN) Operations
    # ============================================================

    @staticmethod
    def create_goods_receipt(
        db: Session,
        grn_in: GoodsReceiptCreate,
        received_by_user_id: Optional[int] = None,
    ) -> GoodsReceipt:
        existing = db.execute(
            select(GoodsReceipt).where(GoodsReceipt.grn_number == grn_in.grn_number.strip().upper())
        ).scalars().first()
        if existing:
            return existing

        po_id = grn_in.po_id
        if not po_id and grn_in.po_number:
            po = db.execute(
                select(PurchaseOrder).where(PurchaseOrder.po_number == grn_in.po_number.strip().upper())
            ).scalars().first()
            if po:
                po_id = po.id

        grn = GoodsReceipt(
            grn_number=grn_in.grn_number.strip().upper(),
            po_id=po_id,
            po_number=grn_in.po_number.strip().upper() if grn_in.po_number else None,
            vendor_id=grn_in.vendor_id,
            vendor_name=grn_in.vendor_name,
            receipt_date=grn_in.receipt_date,
            carrier_tracking_number=grn_in.carrier_tracking_number,
            delivery_note_ref=grn_in.delivery_note_ref,
            status=grn_in.status,
            received_by_user_id=received_by_user_id,
            notes=grn_in.notes,
            tenant_id=grn_in.tenant_id or "default_tenant",
        )
        db.add(grn)
        db.flush()

        for line_in in grn_in.lines:
            grn_line = GoodsReceiptLine(
                grn_id=grn.id,
                po_line_id=line_in.po_line_id,
                line_number=line_in.line_number,
                item_code=line_in.item_code.strip() if line_in.item_code else None,
                description=line_in.description.strip(),
                received_quantity=line_in.received_quantity,
                accepted_quantity=line_in.accepted_quantity,
                rejected_quantity=line_in.rejected_quantity or Decimal("0.00"),
                uom=line_in.uom,
                rejection_reason=line_in.rejection_reason,
            )
            db.add(grn_line)

            # Update PO line received quantity if po_line_id provided
            if line_in.po_line_id:
                po_line = db.get(PurchaseOrderLine, line_in.po_line_id)
                if po_line:
                    po_line.received_quantity = (to_decimal(po_line.received_quantity) + line_in.accepted_quantity)

        db.commit()
        db.refresh(grn)
        return grn

    @staticmethod
    def get_goods_receipt(db: Session, grn_id: int) -> Optional[GoodsReceipt]:
        return db.execute(
            select(GoodsReceipt)
            .options(joinedload(GoodsReceipt.lines))
            .where(GoodsReceipt.id == grn_id)
        ).scalars().first()

    @staticmethod
    def list_goods_receipts(
        db: Session,
        skip: int = 0,
        limit: int = 50,
        po_id: Optional[int] = None,
        tenant_id: Optional[str] = None,
    ) -> Tuple[List[GoodsReceipt], int]:
        query = select(GoodsReceipt).options(joinedload(GoodsReceipt.lines))
        if po_id:
            query = query.where(GoodsReceipt.po_id == po_id)
        if tenant_id:
            query = query.where(GoodsReceipt.tenant_id == tenant_id)
        total = db.scalar(select(func.count()).select_from(GoodsReceipt)) or 0
        items = db.execute(query.order_by(desc(GoodsReceipt.receipt_date)).offset(skip).limit(limit)).unique().scalars().all()
        return list(items), total

    # ============================================================
    # Invoice Linkage Operations
    # ============================================================

    @staticmethod
    def link_invoice_to_po_grn(
        db: Session,
        invoice_id: int,
        po_id: Optional[int] = None,
        grn_id: Optional[int] = None,
        po_reference: Optional[str] = None,
    ) -> Tuple[bool, str, Optional[PurchaseOrder], Optional[GoodsReceipt]]:
        invoice = db.get(InvoiceDetails, invoice_id)
        if not invoice:
            return False, f"Invoice ID {invoice_id} not found.", None, None

        target_po = None
        if po_id:
            target_po = db.get(PurchaseOrder, po_id)
        elif po_reference:
            target_po = APService.get_purchase_order_by_number(db, po_reference)
        elif invoice.po_reference:
            target_po = APService.get_purchase_order_by_number(db, invoice.po_reference)

        target_grn = None
        if grn_id:
            target_grn = db.get(GoodsReceipt, grn_id)
        elif target_po:
            target_grn = db.execute(
                select(GoodsReceipt)
                .options(joinedload(GoodsReceipt.lines))
                .where(GoodsReceipt.po_id == target_po.id)
                .order_by(desc(GoodsReceipt.receipt_date))
            ).scalars().first()

        if target_po:
            invoice.po_reference = target_po.po_number
            if target_po.vendor_id and not invoice.vendor_id:
                invoice.vendor_id = target_po.vendor_id

        db.commit()
        db.refresh(invoice)
        return True, "Invoice successfully linked.", target_po, target_grn

    # ============================================================
    # Deterministic Reconciliation Execution
    # ============================================================

    @staticmethod
    def run_reconciliation(
        db: Session,
        invoice_id: int,
        po_id: Optional[int] = None,
        grn_id: Optional[int] = None,
        match_mode: Optional[MatchMode] = None,
        custom_tolerances: Optional[MatchingToleranceConfig] = None,
        executed_by_user_id: Optional[int] = None,
    ) -> ReconciliationRun:
        """
        Executes idempotent, deterministic multi-way reconciliation.
        Saves findings, updates allocations, records approval case, and updates invoice status.
        """
        start_time = time.time()

        # 1. Fetch Invoice
        invoice = db.execute(
            select(InvoiceDetails)
            .options(joinedload(InvoiceDetails.line_items), joinedload(InvoiceDetails.document))
            .where(InvoiceDetails.id == invoice_id)
        ).unique().scalars().first()

        if not invoice:
            raise ValueError(f"InvoiceDetails with ID {invoice_id} not found.")

        # 2. Resolve PO
        po = None
        if po_id:
            po = db.execute(
                select(PurchaseOrder)
                .options(joinedload(PurchaseOrder.lines))
                .where(PurchaseOrder.id == po_id)
            ).unique().scalars().first()
        elif invoice.po_reference:
            po = APService.get_purchase_order_by_number(db, invoice.po_reference)

        # 3. Resolve GRN
        grn = None
        if grn_id:
            grn = db.execute(
                select(GoodsReceipt)
                .options(joinedload(GoodsReceipt.lines))
                .where(GoodsReceipt.id == grn_id)
            ).unique().scalars().first()
        elif po:
            grn = db.execute(
                select(GoodsReceipt)
                .options(joinedload(GoodsReceipt.lines))
                .where(GoodsReceipt.po_id == po.id)
                .order_by(desc(GoodsReceipt.receipt_date))
            ).unique().scalars().first()

        # 4. Check Duplicate Invoices
        duplicates = []
        if invoice.invoice_number and invoice.vendor_name:
            duplicates = db.execute(
                select(InvoiceDetails).where(
                    InvoiceDetails.id != invoice.id,
                    InvoiceDetails.invoice_number == invoice.invoice_number,
                    func.lower(InvoiceDetails.vendor_name) == invoice.vendor_name.lower().strip(),
                )
            ).scalars().all()

        # 5. Execute Deterministic Matching Engine
        engine = ThreeWayMatchingEngine(tolerances=custom_tolerances)
        result: ReconciliationResult = engine.reconcile(
            invoice=invoice,
            purchase_order=po,
            goods_receipt=grn,
            duplicate_candidates=list(duplicates),
            match_mode=match_mode,
        )

        duration_ms = (time.time() - start_time) * 1000.0

        # 6. Idempotently create or update ReconciliationRun
        # Check if run exists for this invoice and match target
        existing_run = db.execute(
            select(ReconciliationRun).where(
                ReconciliationRun.invoice_id == invoice.id,
                ReconciliationRun.po_id == (po.id if po else None),
            ).order_by(desc(ReconciliationRun.created_at))
        ).scalars().first()

        run_number = existing_run.run_number if existing_run else f"REC-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"

        if existing_run:
            rec_run = existing_run
            rec_run.status = result.status
            rec_run.match_mode = result.match_mode
            rec_run.ruleset_version = result.ruleset_version
            rec_run.rules_applied_snapshot = result.rules_applied_snapshot
            rec_run.input_summary_snapshot = result.input_summary_snapshot
            rec_run.execution_duration_ms = duration_ms
            rec_run.summary = result.summary
            rec_run.executed_by_user_id = executed_by_user_id

            # Clear old findings and allocations to prevent duplicates on rerun
            db.execute(
                select(ReconciliationFinding).where(ReconciliationFinding.reconciliation_run_id == rec_run.id)
            )
            for f in rec_run.findings:
                db.delete(f)
            rec_run.findings.clear()
        else:
            rec_run = ReconciliationRun(
                run_number=run_number,
                invoice_id=invoice.id,
                po_id=po.id if po else None,
                grn_id=grn.id if grn else None,
                match_mode=result.match_mode,
                status=result.status,
                ruleset_version=result.ruleset_version,
                rules_applied_snapshot=result.rules_applied_snapshot,
                input_summary_snapshot=result.input_summary_snapshot,
                executed_by_user_id=executed_by_user_id,
                execution_duration_ms=duration_ms,
                summary=result.summary,
                tenant_id=getattr(invoice, "tenant_id", "default_tenant"),
            )
            db.add(rec_run)
            db.flush()

        # 7. Persist Findings
        for f in result.findings:
            db_finding = ReconciliationFinding(
                reconciliation_run_id=rec_run.id,
                finding_code=f.finding_code,
                rule_id=f.rule_id,
                rule_version=f.rule_version,
                severity=f.severity,
                title=f.title,
                description=f.description,
                invoice_id=f.invoice_id,
                invoice_line_id=f.invoice_line_id,
                po_id=f.po_id,
                po_line_id=f.po_line_id,
                grn_id=f.grn_id,
                grn_line_id=f.grn_line_id,
                expected_value=str(f.expected_value) if f.expected_value is not None else None,
                actual_value=str(f.actual_value) if f.actual_value is not None else None,
                variance_amount=f.variance_amount,
                variance_percentage=f.variance_percentage,
                tolerance_threshold=f.tolerance_threshold,
                is_review_required=f.is_review_required,
                source_evidence=f.source_evidence,
                recommended_action=f.recommended_action,
            )
            db.add(db_finding)

        # 8. Persist Allocations
        if po:
            # Header allocation
            alloc = db.execute(
                select(InvoicePOAllocation).where(
                    InvoicePOAllocation.invoice_id == invoice.id,
                    InvoicePOAllocation.po_id == po.id,
                )
            ).scalars().first()
            if not alloc:
                alloc = InvoicePOAllocation(
                    invoice_id=invoice.id,
                    po_id=po.id,
                    allocated_amount=to_decimal(invoice.total_amount),
                )
                db.add(alloc)

            # Line allocations
            for l_alloc in result.line_allocations:
                db_l_alloc = InvoiceLineAllocation(
                    invoice_line_id=l_alloc.invoice_line_id,
                    po_line_id=l_alloc.po_line_id,
                    grn_line_id=l_alloc.grn_line_id,
                    allocated_quantity=l_alloc.allocated_quantity,
                    allocated_amount=l_alloc.allocated_amount,
                    match_type=l_alloc.match_type,
                    confidence_score=l_alloc.confidence_score,
                )
                db.add(db_l_alloc)

        # 9. Update Invoice Details Status
        invoice.reconciliation_status = result.status.value

        # 10. Create or Update Approval Case
        APService._sync_approval_case(db, invoice, rec_run, result, executed_by_user_id)

        # 11. Audit Logging
        import json
        audit_entry = AuditLog(
            user_id=executed_by_user_id,
            action=f"AP_RECONCILIATION_{result.status.value}",
            resource_type="reconciliation_run",
            resource_id=str(rec_run.id),
            details=json.dumps({
                "run_number": rec_run.run_number,
                "invoice_id": invoice.id,
                "invoice_number": invoice.invoice_number,
                "status": result.status.value,
                "match_mode": result.match_mode.value,
                "findings_count": len(result.findings),
                "total_variance": str(result.total_variance_amount),
            }),
        )
        db.add(audit_entry)

        # 12. Record Prometheus Reconciliation & Discrepancy Observability Telemetry
        try:
            from app.core.metrics import record_reconciliation, record_discrepancy
            m_type = result.match_mode.value.lower() if hasattr(result.match_mode, "value") else str(result.match_mode).lower()
            st_val = result.status.value.lower() if hasattr(result.status, "value") else str(result.status).lower()
            record_reconciliation(match_type=m_type, status=st_val, duration=duration_ms / 1000.0)
            for f in result.findings:
                cat_val = f.rule_category.value.lower() if hasattr(f.rule_category, "value") else str(f.rule_category).lower()
                sev_val = f.severity.value.lower() if hasattr(f.severity, "value") else str(f.severity).lower()
                record_discrepancy(rule_category=cat_val, severity=sev_val)
        except Exception:
            pass

        db.commit()
        db.refresh(rec_run)
        return rec_run

    @staticmethod
    def _sync_approval_case(
        db: Session,
        invoice: InvoiceDetails,
        rec_run: ReconciliationRun,
        result: ReconciliationResult,
        user_id: Optional[int],
    ) -> Optional[APApprovalCase]:
        """Creates or updates the human review / approval case based on reconciliation findings."""
        case = db.execute(
            select(APApprovalCase).where(APApprovalCase.reconciliation_run_id == rec_run.id)
        ).scalars().first()

        variance = result.total_variance_amount
        tier = "TIER_1_AP_CLERK"
        role = UserRole.REVIEWER
        priority = "MEDIUM"

        if result.status == ReconciliationStatus.BLOCKED:
            priority = "URGENT"
            role = UserRole.ADMIN
            tier = "TIER_3_CFO"
        elif variance > Decimal("10000.00"):
            priority = "HIGH"
            role = UserRole.ADMIN
            tier = "TIER_2_FINANCE_MANAGER"
        elif variance > Decimal("0.00"):
            priority = "MEDIUM"
            role = UserRole.REVIEWER
            tier = "TIER_1_AP_CLERK"

        # Auto-STP for exact or within tolerance matches below threshold
        if result.status in (ReconciliationStatus.MATCHED, ReconciliationStatus.MATCHED_WITHIN_TOLERANCE):
            inv_total = to_decimal(invoice.total_amount)
            if inv_total <= Decimal("50000.00"):
                if not case:
                    case = APApprovalCase(
                        case_number=f"APP-STP-{uuid.uuid4().hex[:8].upper()}",
                        invoice_id=invoice.id,
                        reconciliation_run_id=rec_run.id,
                        status=ApprovalStatus.APPROVED,
                        approval_tier="AUTO_STP",
                        required_approver_role=UserRole.EMPLOYEE,
                        total_variance_amount=variance,
                        priority="LOW",
                        final_decision="AUTO_APPROVED",
                        final_decision_at=datetime.now(timezone.utc),
                        tenant_id=getattr(invoice, "tenant_id", "default_tenant"),
                    )
                    db.add(case)
                    db.flush()

                    hist = APDecisionHistory(
                        approval_case_id=case.id,
                        user_id=None,
                        action="APPROVED",
                        comment="Straight-Through Processing (STP): 100% matched within configured tolerances.",
                        previous_status=ApprovalStatus.PENDING_APPROVAL.value,
                        new_status=ApprovalStatus.APPROVED.value,
                    )
                    db.add(hist)
                return case

        # Review Required or Blocked Cases
        if result.status in (ReconciliationStatus.REVIEW_REQUIRED, ReconciliationStatus.BLOCKED):
            if not case:
                case = APApprovalCase(
                    case_number=f"APP-REV-{uuid.uuid4().hex[:8].upper()}",
                    invoice_id=invoice.id,
                    reconciliation_run_id=rec_run.id,
                    status=ApprovalStatus.PENDING_APPROVAL,
                    approval_tier=tier,
                    required_approver_role=role,
                    total_variance_amount=variance,
                    priority=priority,
                    tenant_id=getattr(invoice, "tenant_id", "default_tenant"),
                )
                db.add(case)
                db.flush()

                hist = APDecisionHistory(
                    approval_case_id=case.id,
                    user_id=user_id,
                    action="SUBMITTED",
                    comment=f"Case opened: {result.summary}",
                    previous_status="NEW",
                    new_status=ApprovalStatus.PENDING_APPROVAL.value,
                )
                db.add(hist)
            else:
                case.total_variance_amount = variance
                case.approval_tier = tier
                case.priority = priority

        return case

    # ============================================================
    # Approval Decisions & History
    # ============================================================

    @staticmethod
    def record_decision(
        db: Session,
        case_id: int,
        decision_in: APDecisionCreate,
        current_user: User,
    ) -> APApprovalCase:
        case = db.get(APApprovalCase, case_id)
        if not case:
            raise ValueError(f"Approval case ID {case_id} not found.")

        old_status = case.status.value
        action_upper = decision_in.action.strip().upper()

        if action_upper in ("APPROVE", "APPROVED"):
            case.status = ApprovalStatus.APPROVED
            case.final_decision = "APPROVED"
            case.final_decision_at = datetime.now(timezone.utc)
            case.final_decided_by_id = current_user.id
            new_status = ApprovalStatus.APPROVED.value
        elif action_upper in ("REJECT", "REJECTED"):
            case.status = ApprovalStatus.REJECTED
            case.final_decision = "REJECTED"
            case.final_decision_at = datetime.now(timezone.utc)
            case.final_decided_by_id = current_user.id
            new_status = ApprovalStatus.REJECTED.value
        elif action_upper in ("ESCALATE", "ESCALATED"):
            case.status = ApprovalStatus.ESCALATED
            new_status = ApprovalStatus.ESCALATED.value
        else:
            new_status = old_status

        history_item = APDecisionHistory(
            approval_case_id=case.id,
            user_id=current_user.id,
            action=action_upper,
            comment=decision_in.comment,
            justification_category=decision_in.justification_category,
            previous_status=old_status,
            new_status=new_status,
        )
        db.add(history_item)

        audit_log = AuditLog(
            user_id=current_user.id,
            action=f"AP_APPROVAL_{action_upper}",
            resource_type="ap_approval_case",
            resource_id=str(case.id),
            details=json.dumps({
                "case_number": case.case_number,
                "action": action_upper,
                "comment": decision_in.comment,
                "justification_category": decision_in.justification_category,
            }),
        )
        db.add(audit_log)

        db.commit()
        db.refresh(case)
        return case

    @staticmethod
    def get_approval_case(db: Session, case_id: int) -> Optional[APApprovalCase]:
        return db.execute(
            select(APApprovalCase)
            .options(joinedload(APApprovalCase.decision_history))
            .where(APApprovalCase.id == case_id)
        ).scalars().first()

    @staticmethod
    def list_approval_cases(
        db: Session,
        skip: int = 0,
        limit: int = 50,
        status: Optional[ApprovalStatus] = None,
        tenant_id: Optional[str] = None,
    ) -> Tuple[List[APApprovalCase], int]:
        query = select(APApprovalCase).options(joinedload(APApprovalCase.decision_history))
        if status:
            query = query.where(APApprovalCase.status == status)
        if tenant_id:
            query = query.where(APApprovalCase.tenant_id == tenant_id)
        total = db.scalar(select(func.count()).select_from(APApprovalCase)) or 0
        items = db.execute(query.order_by(desc(APApprovalCase.created_at)).offset(skip).limit(limit)).unique().scalars().all()
        return list(items), total

    @staticmethod
    def get_reconciliation_run(db: Session, run_id: int) -> Optional[ReconciliationRun]:
        return db.execute(
            select(ReconciliationRun)
            .options(joinedload(ReconciliationRun.findings))
            .where(ReconciliationRun.id == run_id)
        ).scalars().first()

    @staticmethod
    def list_reconciliation_history(
        db: Session,
        skip: int = 0,
        limit: int = 50,
        invoice_id: Optional[int] = None,
        tenant_id: Optional[str] = None,
    ) -> Tuple[List[ReconciliationRun], int]:
        query = select(ReconciliationRun).options(joinedload(ReconciliationRun.findings))
        if invoice_id:
            query = query.where(ReconciliationRun.invoice_id == invoice_id)
        if tenant_id:
            query = query.where(ReconciliationRun.tenant_id == tenant_id)
        total = db.scalar(select(func.count()).select_from(ReconciliationRun)) or 0
        items = db.execute(query.order_by(desc(ReconciliationRun.created_at)).offset(skip).limit(limit)).unique().scalars().all()
        return list(items), total
