import logging
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ap import FindingSeverity, ReconciliationRun, Vendor
from app.models.invoice import InvoiceDetails
from app.models.user import UserRole
from app.models.workflow import APApprovalPolicy, WorkflowState

logger = logging.getLogger("enterprise_document_intelligence.workflow.policy_engine")


class PolicyEvaluationResult:
    """Encapsulates the decision outcome of evaluating dynamic approval policies."""

    def __init__(
        self,
        policy: Optional[APApprovalPolicy],
        target_state: WorkflowState,
        severity: FindingSeverity,
        priority: str,
        required_role: UserRole,
        required_approvals_count: int,
        prevent_self_approval: bool,
        risk_reasons: List[str],
        total_variance: Decimal = Decimal("0.00"),
    ):
        self.policy = policy
        self.target_state = target_state
        self.severity = severity
        self.priority = priority
        self.required_role = required_role
        self.required_approvals_count = required_approvals_count
        self.prevent_self_approval = prevent_self_approval
        self.risk_reasons = risk_reasons
        self.total_variance = total_variance

    @property
    def requires_review(self) -> bool:
        return self.target_state != WorkflowState.READY_FOR_APPROVAL


class ApprovalPolicyEngine:
    """
    Evaluates configurable financial approval policies, discrepancy thresholds,
    vendor verification rules, duplicate invoice risks, and role-based sign-off limits.
    """

    @classmethod
    def evaluate(
        cls,
        db: Session,
        invoice: InvoiceDetails,
        reconciliation: Optional[ReconciliationRun] = None,
        tenant_id: str = "default_tenant",
    ) -> PolicyEvaluationResult:
        """
        Dynamically selects the matching policy and determines the target workflow state,
        approval requirements, and governance barriers.
        """
        invoice_total = Decimal(str(invoice.total_amount or 0.00))

        # 1. Fetch active policies matching tenant and amount tier
        stmt = (
            select(APApprovalPolicy)
            .where(
                APApprovalPolicy.tenant_id == tenant_id,
                APApprovalPolicy.is_active == True,
                APApprovalPolicy.min_amount <= invoice_total,
            )
            .order_by(APApprovalPolicy.min_amount.desc())
        )
        policies = db.execute(stmt).scalars().all()

        # Find best matching policy by max_amount
        matched_policy: Optional[APApprovalPolicy] = None
        for pol in policies:
            if pol.max_amount is None or invoice_total <= Decimal(str(pol.max_amount)):
                matched_policy = pol
                break

        # Fallback to general policy if no amount-bounded policy matches
        if not matched_policy and policies:
            matched_policy = policies[0]

        # Defaults if no policy exists in DB yet
        if not matched_policy:
            req_role = UserRole.REVIEWER if invoice_total <= Decimal("50000.00") else UserRole.ADMIN
            req_approvals = 1 if invoice_total <= Decimal("100000.00") else 2
            prevent_self = True
            allow_non_po = False
            require_grn = True
            require_vendor_verif = True
            max_price_var = Decimal("0.00")
            max_qty_var = Decimal("0.00")
        else:
            req_role = matched_policy.required_approver_role
            req_approvals = matched_policy.required_approvals_count
            prevent_self = matched_policy.prevent_self_approval
            allow_non_po = matched_policy.allow_non_po
            require_grn = matched_policy.require_grn_for_goods
            require_vendor_verif = matched_policy.require_vendor_verification
            max_price_var = Decimal(str(matched_policy.max_price_variance_percentage))
            max_qty_var = Decimal(str(matched_policy.max_quantity_variance_percentage))

        risk_reasons: List[str] = []
        target_state = WorkflowState.READY_FOR_APPROVAL
        severity = FindingSeverity.INFO
        priority = "LOW"
        total_variance = Decimal("0.00")

        # 2. Duplicate Invoice Detection
        if invoice.invoice_number and invoice.vendor_id:
            dup_stmt = select(InvoiceDetails).where(
                InvoiceDetails.vendor_id == invoice.vendor_id,
                InvoiceDetails.invoice_number == invoice.invoice_number,
                InvoiceDetails.id != invoice.id,
            )
            duplicate = db.execute(dup_stmt).scalars().first()
            if duplicate:
                risk_reasons.append(
                    f"Duplicate invoice detected: Invoice number '{invoice.invoice_number}' was previously recorded (Invoice ID {duplicate.id})."
                )
                target_state = WorkflowState.DUPLICATE_SUSPECTED
                severity = FindingSeverity.CRITICAL
                priority = "CRITICAL"

        # 3. Missing Purchase Order Reference
        if not invoice.po_reference and not allow_non_po:
            risk_reasons.append("Missing Purchase Order: Policy requires a linked PO for processing.")
            if target_state != WorkflowState.DUPLICATE_SUSPECTED:
                target_state = WorkflowState.MISSING_INFO
                severity = FindingSeverity.ERROR
                priority = "HIGH"

        # 4. Vendor Master Verification Check
        if require_vendor_verif:
            vendor: Optional[Vendor] = None
            if invoice.vendor_id:
                vendor = db.get(Vendor, invoice.vendor_id)
            if not vendor or not vendor.is_active:
                risk_reasons.append("Vendor Verification: Vendor is unverified or inactive in master catalog.")
                if target_state not in (WorkflowState.DUPLICATE_SUSPECTED, WorkflowState.MISSING_INFO):
                    target_state = WorkflowState.REVIEW_REQUIRED
                    severity = FindingSeverity.ERROR
                    priority = "HIGH"

        # 5. Reconciliation Variances & Missing Goods Receipts
        if reconciliation and reconciliation.findings:
            for finding in reconciliation.findings:
                if finding.variance_amount:
                    total_variance += Decimal(str(finding.variance_amount))

                if finding.severity in (FindingSeverity.ERROR, FindingSeverity.CRITICAL):
                    risk_reasons.append(f"Reconciliation Finding [{finding.rule_id}]: {finding.title}")
                    if target_state not in (WorkflowState.DUPLICATE_SUSPECTED, WorkflowState.MISSING_INFO):
                        target_state = WorkflowState.REVIEW_REQUIRED
                        severity = finding.severity
                        priority = "HIGH" if finding.severity == FindingSeverity.ERROR else "CRITICAL"

                # Check specific variance threshold breaches
                if finding.variance_percentage:
                    var_pct = Decimal(str(finding.variance_percentage))
                    if var_pct > max_price_var and max_price_var >= Decimal("0.00"):
                        risk_reasons.append(
                            f"Price variance {var_pct}% exceeds policy threshold of {max_price_var}%."
                        )
                        if target_state not in (WorkflowState.DUPLICATE_SUSPECTED, WorkflowState.MISSING_INFO):
                            target_state = WorkflowState.REVIEW_REQUIRED
                            severity = FindingSeverity.ERROR
                            priority = "HIGH"

        # Check missing GRN requirement
        if require_grn and reconciliation and not reconciliation.grn_id and reconciliation.match_mode.value == "THREE_WAY":
            risk_reasons.append("Missing Goods Receipt: Three-way matching requires an accepted delivery record.")
            if target_state not in (WorkflowState.DUPLICATE_SUSPECTED, WorkflowState.MISSING_INFO):
                target_state = WorkflowState.MISSING_INFO
                severity = FindingSeverity.WARNING
                priority = "MEDIUM"

        # Adjust priority based on invoice total
        if invoice_total >= Decimal("100000.00"):
            priority = "CRITICAL" if priority == "HIGH" else "HIGH"
        elif invoice_total >= Decimal("25000.00") and priority == "LOW":
            priority = "MEDIUM"

        return PolicyEvaluationResult(
            policy=matched_policy,
            target_state=target_state,
            severity=severity,
            priority=priority,
            required_role=req_role,
            required_approvals_count=req_approvals,
            prevent_self_approval=prevent_self,
            risk_reasons=risk_reasons,
            total_variance=total_variance,
        )
