import json
import logging
import time
from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Any, Dict, List, Optional, Type
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import or_, and_, desc, select
from sqlalchemy.orm import Session

from app.models.user import User, UserRole
from app.models.document import Document, DocumentOCRResult, DocumentLayoutElement
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.review import ReviewQueue, ReviewPriority, ReviewStatus
from app.models.ap import (
    PurchaseOrder,
    GoodsReceipt,
    ReconciliationRun,
    ReconciliationFinding,
    APApprovalCase,
    ApprovalStatus,
    MatchMode,
)
from app.services.agent.security import (
    check_document_access,
    check_tool_authorization,
    sanitize_untrusted_text,
    SecurityViolationError,
)
from app.services.agent.evidence import EvidenceCollector
from app.services.validation.service import ValidationService
from app.services.ap.service import APService
from app.services.review.service import ReviewQueueService

logger = logging.getLogger("enterprise_document_intelligence.agent.tools")


class ToolResult(BaseModel):
    success: bool
    data: Optional[Any] = None
    error: Optional[str] = None
    execution_time_ms: float = 0.0


# ============================================================
# Tool Input Schemas
# ============================================================

class SearchDocumentsInput(BaseModel):
    query: Optional[str] = Field(None, description="Keywords to match against filename, extracted text, or vendor name")
    document_type: Optional[str] = Field(None, description="Optional document type filter: invoice, contract, form")
    status: Optional[str] = Field(None, description="Optional document processing status")
    limit: int = Field(10, ge=1, le=50, description="Maximum documents to return (1-50)")


class GetDocumentMetadataInput(BaseModel):
    document_id: str = Field(..., description="Document identifier (e.g. 'doc_fc591f0b2bd2' or numeric ID)")


class GetExtractedInvoiceFieldsInput(BaseModel):
    document_id: str = Field(..., description="Document identifier corresponding to an invoice")


class GetSourceEvidenceInput(BaseModel):
    document_id: str = Field(..., description="Document identifier to inspect")
    field_name: Optional[str] = Field(None, description="Specific field name to locate (e.g. 'total_amount', 'invoice_date')")
    page_number: Optional[int] = Field(1, ge=1, description="Page number to inspect")
    query_text: Optional[str] = Field(None, description="Specific text phrase to find bounding box coordinates for")


class RunInvoiceValidationInput(BaseModel):
    document_id: str = Field(..., description="Document identifier to execute deterministic validation checks against")


class RunReconciliationInput(BaseModel):
    invoice_id: int = Field(..., description="Database integer ID of the InvoiceDetails entity")
    po_id: Optional[int] = Field(None, description="Optional database integer ID of the PurchaseOrder to match against")
    grn_id: Optional[int] = Field(None, description="Optional database integer ID of the GoodsReceipt to match against")
    match_mode: str = Field("THREE_WAY", description="Matching mode: TWO_WAY or THREE_WAY")


class GetDiscrepancyDetailsInput(BaseModel):
    reconciliation_run_id: int = Field(..., description="Integer ID of the ReconciliationRun")


class CreateReviewCaseInput(BaseModel):
    document_id: str = Field(..., description="Document identifier to submit to the human review queue")
    reason: str = Field(..., min_length=5, description="Clear business justification for human review")
    priority: str = Field("MEDIUM", description="Review priority: LOW, MEDIUM, HIGH, CRITICAL")


class AssignReviewCaseInput(BaseModel):
    case_id: int = Field(..., description="Integer ID of the ReviewQueue item or APApprovalCase")
    reviewer_username_or_id: str = Field(..., description="Username or user ID of the authorized reviewer to assign")
    case_type: str = Field("DOCUMENT_REVIEW", description="Type of case: 'DOCUMENT_REVIEW' or 'AP_APPROVAL'")


class PrepareReportInput(BaseModel):
    document_id: Optional[str] = Field(None, description="Target document identifier")
    reconciliation_run_id: Optional[int] = Field(None, description="Optional reconciliation run identifier")
    report_type: str = Field("DISCREPANCY_SUMMARY", description="Report format: DISCREPANCY_SUMMARY or AUDIT_TRAIL")


class GetWorkflowStatusInput(BaseModel):
    document_id: str = Field(..., description="Document identifier to query lifecycle pipeline status")


class RequestApprovalInput(BaseModel):
    invoice_id: int = Field(..., description="Integer ID of the InvoiceDetails entity")
    justification: str = Field(..., min_length=5, description="Detailed rationale for requesting managerial sign-off")
    requested_action: str = Field("APPROVE_VARIANCE", description="Requested management decision: APPROVE_VARIANCE or REQUEST_CREDIT_NOTE")


class PrepareWorkflowCaseInput(BaseModel):
    invoice_id: int = Field(..., description="Integer ID of the InvoiceDetails entity to prepare workflow case for")
    rationale: str = Field(..., min_length=5, description="Operational reason for preparing the workflow case")


class RecommendReviewerInput(BaseModel):
    case_id: int = Field(..., description="Integer ID of the APWorkflowCase")
    recommended_reviewer_username: str = Field(..., description="Username of the recommended human reviewer")
    justification: str = Field(..., min_length=5, description="Rationale for recommending this specific reviewer")


class DraftMissingInfoRequestInput(BaseModel):
    case_id: int = Field(..., description="Integer ID of the APWorkflowCase")
    recipient_type: str = Field("VENDOR", description="Recipient category: VENDOR or BUYER")
    missing_items: List[str] = Field(..., description="List of missing documents or data fields")
    message_draft: str = Field(..., min_length=10, description="Polite draft inquiry message")


class ProposeCorrectionInput(BaseModel):
    invoice_id: int = Field(..., description="Integer ID of the InvoiceDetails entity")
    field_name: str = Field(..., description="Field name to correct (e.g. 'invoice_number', 'total_amount')")
    proposed_value: str = Field(..., description="Proposed corrected value supported by evidence")
    evidence_reason: str = Field(..., min_length=5, description="Grounding justification and citation reference")


class RecommendWorkflowDecisionInput(BaseModel):
    case_id: int = Field(..., description="Integer ID of the APWorkflowCase")
    recommendation: str = Field(..., description="Recommended decision: APPROVE or REJECT")
    justification: str = Field(..., min_length=5, description="Detailed business rationale for the recommendation")
    confidence: float = Field(0.9, ge=0.0, le=1.0, description="Confidence score for this recommendation")


# ============================================================
# Base Agent Tool Interface
# ============================================================

class BaseAgentTool(ABC):
    name: str
    description: str
    args_schema: Type[BaseModel]
    requires_permission: Optional[str] = None
    is_sensitive: bool = False

    def to_tool_definition(self) -> Dict[str, Any]:
        """Exports schema in OpenAI / standard tool calling format."""
        schema = self.args_schema.model_json_schema()
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": schema,
            },
        }

    def execute(
        self,
        user: User,
        db: Session,
        arguments: Dict[str, Any],
        evidence_collector: Optional[EvidenceCollector] = None,
        tenant_id: str = "default_tenant",
    ) -> ToolResult:
        start_time = time.time()
        # 1. Server-side Authorization Check
        auth_ok, auth_err = check_tool_authorization(
            tool_name=self.name,
            user=user,
            is_sensitive=self.is_sensitive,
            requires_permission=self.requires_permission,
        )
        if not auth_ok:
            return ToolResult(
                success=False,
                error=auth_err,
                execution_time_ms=(time.time() - start_time) * 1000.0,
            )

        # 2. Strict Typed Schema Validation
        try:
            validated_args = self.args_schema(**arguments)
        except ValidationError as val_err:
            return ToolResult(
                success=False,
                error=f"Invalid arguments for tool '{self.name}': {val_err}",
                execution_time_ms=(time.time() - start_time) * 1000.0,
            )

        # 3. Safe Execution
        try:
            result_data = self._run(
                user=user,
                db=db,
                args=validated_args,
                evidence_collector=evidence_collector,
                tenant_id=tenant_id,
            )
            return ToolResult(
                success=True,
                data=result_data,
                execution_time_ms=(time.time() - start_time) * 1000.0,
            )
        except SecurityViolationError as sec_err:
            return ToolResult(
                success=False,
                error=f"Security Policy Violation: {sec_err}",
                execution_time_ms=(time.time() - start_time) * 1000.0,
            )
        except Exception as exc:
            logger.error(f"Error executing agent tool '{self.name}': {exc}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"Tool execution failed: {str(exc)}",
                execution_time_ms=(time.time() - start_time) * 1000.0,
            )

    @abstractmethod
    def _run(
        self,
        user: User,
        db: Session,
        args: Any,
        evidence_collector: Optional[EvidenceCollector],
        tenant_id: str,
    ) -> Any:
        pass

    @staticmethod
    def _resolve_document(db: Session, document_id: str) -> Optional[Document]:
        query = db.query(Document).filter(
            (Document.document_id == document_id)
            | (Document.id == int(document_id) if document_id.isdigit() else False)
        )
        return query.first()


# ============================================================
# Tool Implementations
# ============================================================

class SearchDocumentsTool(BaseAgentTool):
    name = "search_documents"
    description = "Search authorized enterprise documents with tenant scoping, metadata filters, and text matching."
    args_schema = SearchDocumentsInput
    is_sensitive = False

    def _run(self, user: User, db: Session, args: SearchDocumentsInput, evidence_collector: Optional[EvidenceCollector], tenant_id: str) -> Any:
        query = db.query(Document)

        # Tenant & ownership scoping
        if not (user.is_superuser or user.role in (UserRole.ADMIN, UserRole.AUDITOR, UserRole.REVIEWER)):
            query = query.filter(Document.uploader_id == user.id)

        if args.status:
            query = query.filter(Document.status == args.status.upper())

        if args.query:
            term = f"%{args.query.strip()}%"
            query = query.filter(
                or_(
                    Document.filename.ilike(term),
                    Document.original_filename.ilike(term),
                    Document.document_id.ilike(term),
                )
            )

        docs = query.order_by(desc(Document.created_at)).limit(args.limit).all()

        results = []
        for d in docs:
            doc_type = d.classification.predicted_type if d.classification else "unknown"
            if args.document_type and doc_type.lower() != args.document_type.lower():
                continue
            results.append({
                "document_id": d.document_id,
                "id": d.id,
                "filename": d.original_filename,
                "document_type": doc_type,
                "status": d.status.value,
                "ocr_confidence": d.ocr_confidence,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            })
        return {"total_found": len(results), "documents": results}


class GetDocumentMetadataTool(BaseAgentTool):
    name = "get_document_metadata"
    description = "Retrieve structured processing metadata and status for an authorized document."
    args_schema = GetDocumentMetadataInput
    is_sensitive = False

    def _run(self, user: User, db: Session, args: GetDocumentMetadataInput, evidence_collector: Optional[EvidenceCollector], tenant_id: str) -> Any:
        doc = self._resolve_document(db, args.document_id)
        if not doc:
            raise ValueError(f"Document '{args.document_id}' not found.")

        access_ok, access_err = check_document_access(user, doc, tenant_id)
        if not access_ok:
            raise SecurityViolationError(access_err)

        predicted_type = doc.classification.predicted_type if doc.classification else "unclassified"
        metadata = {
            "document_id": doc.document_id,
            "id": doc.id,
            "filename": doc.original_filename,
            "file_type": doc.file_type,
            "file_size_bytes": doc.file_size_bytes,
            "status": doc.status.value,
            "ocr_page_count": doc.ocr_page_count,
            "ocr_confidence": doc.ocr_confidence,
            "predicted_type": predicted_type,
            "created_at": doc.created_at.isoformat() if doc.created_at else None,
            "has_pii": doc.has_pii,
        }

        if evidence_collector:
            evidence_collector.record_verified_fact(
                document_id=doc.document_id,
                filename=doc.original_filename,
                field_name="status",
                snippet=f"Status: {doc.status.value}, Type: {predicted_type}",
                confidence=doc.ocr_confidence,
            )

        return metadata


class GetExtractedInvoiceFieldsTool(BaseAgentTool):
    name = "get_extracted_invoice_fields"
    description = "Retrieve all extracted invoice fields and line items for an authorized invoice document."
    args_schema = GetExtractedInvoiceFieldsInput
    is_sensitive = False

    def _run(self, user: User, db: Session, args: GetExtractedInvoiceFieldsInput, evidence_collector: Optional[EvidenceCollector], tenant_id: str) -> Any:
        doc = self._resolve_document(db, args.document_id)
        if not doc:
            raise ValueError(f"Document '{args.document_id}' not found.")

        access_ok, access_err = check_document_access(user, doc, tenant_id)
        if not access_ok:
            raise SecurityViolationError(access_err)

        inv = doc.invoice_details
        if not inv:
            raise ValueError(f"Document '{args.document_id}' does not have extracted invoice details.")

        line_items = []
        for line in inv.line_items:
            line_amt = getattr(line, "line_total", getattr(line, "total_price", None))
            line_items.append({
                "id": line.id,
                "item_code": line.item_code,
                "description": sanitize_untrusted_text(line.description, "line_desc").strip(),
                "quantity": float(line.quantity) if line.quantity is not None else None,
                "unit_price": float(line.unit_price) if line.unit_price is not None else None,
                "total_price": float(line_amt) if line_amt is not None else None,
                "line_total": float(line_amt) if line_amt is not None else None,
            })

        data = {
            "invoice_id": inv.id,
            "document_id": doc.document_id,
            "invoice_number": inv.invoice_number,
            "vendor_name": inv.vendor_name,
            "vendor_tax_id": inv.vendor_tax_id,
            "customer_name": inv.customer_name,
            "po_reference": inv.po_reference,
            "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
            "due_date": inv.due_date.isoformat() if inv.due_date else None,
            "subtotal": float(inv.subtotal) if inv.subtotal is not None else None,
            "tax_amount": float(inv.tax_amount) if inv.tax_amount is not None else None,
            "freight_amount": float(inv.freight_amount) if inv.freight_amount is not None else 0.0,
            "discount_amount": float(inv.discount_amount) if inv.discount_amount is not None else 0.0,
            "total_amount": float(inv.total_amount) if inv.total_amount is not None else None,
            "currency": inv.currency,
            "reconciliation_status": inv.reconciliation_status,
            "line_items_count": len(line_items),
            "line_items": line_items,
        }

        if evidence_collector:
            evidence_collector.record_verified_fact(
                document_id=doc.document_id,
                filename=doc.original_filename,
                field_name="total_amount",
                snippet=f"Total: {inv.currency} {inv.total_amount}",
                confidence=doc.ocr_confidence,
            )
            if inv.invoice_number:
                evidence_collector.record_verified_fact(
                    document_id=doc.document_id,
                    filename=doc.original_filename,
                    field_name="invoice_number",
                    snippet=f"Invoice No: {inv.invoice_number}",
                    confidence=doc.ocr_confidence,
                )

        return data


class GetSourceEvidenceTool(BaseAgentTool):
    name = "get_source_evidence"
    description = "Retrieve exact spatial bounding boxes, page references, and OCR text snippets for document claims."
    args_schema = GetSourceEvidenceInput
    is_sensitive = False

    def _run(self, user: User, db: Session, args: GetSourceEvidenceInput, evidence_collector: Optional[EvidenceCollector], tenant_id: str) -> Any:
        doc = self._resolve_document(db, args.document_id)
        if not doc:
            raise ValueError(f"Document '{args.document_id}' not found.")

        access_ok, access_err = check_document_access(user, doc, tenant_id)
        if not access_ok:
            raise SecurityViolationError(access_err)

        query = db.query(DocumentOCRResult).filter(
            DocumentOCRResult.document_id == doc.id,
            DocumentOCRResult.page_number == args.page_number,
        )

        if args.query_text:
            query = query.filter(DocumentOCRResult.text.ilike(f"%{args.query_text.strip()}%"))

        ocr_entries = query.limit(10).all()
        evidence_items = []
        for ocr in ocr_entries:
            try:
                bbox = json.loads(ocr.bounding_box) if ocr.bounding_box else None
            except Exception:
                bbox = None

            evidence_items.append({
                "page_number": ocr.page_number,
                "text": sanitize_untrusted_text(ocr.text, "ocr_snippet").strip(),
                "confidence": ocr.confidence,
                "bounding_box": bbox,
            })

            if evidence_collector:
                evidence_collector.record_verified_fact(
                    document_id=doc.document_id,
                    filename=doc.original_filename,
                    field_name=args.field_name or "ocr_text",
                    snippet=ocr.text[:120],
                    page_number=ocr.page_number,
                    bounding_box=bbox,
                    confidence=ocr.confidence,
                )

        return {
            "document_id": doc.document_id,
            "page_number": args.page_number,
            "evidence_count": len(evidence_items),
            "evidence": evidence_items,
        }


class RunInvoiceValidationTool(BaseAgentTool):
    name = "run_invoice_validation"
    description = "Execute deterministic validation rules against a document and return rule results."
    args_schema = RunInvoiceValidationInput
    is_sensitive = False

    def _run(self, user: User, db: Session, args: RunInvoiceValidationInput, evidence_collector: Optional[EvidenceCollector], tenant_id: str) -> Any:
        doc = self._resolve_document(db, args.document_id)
        if not doc:
            raise ValueError(f"Document '{args.document_id}' not found.")

        access_ok, access_err = check_document_access(user, doc, tenant_id)
        if not access_ok:
            raise SecurityViolationError(access_err)

        service = ValidationService()
        result = service.validate_document(db=db, document_id=doc.document_id, user_id=user.id)

        failed_rules = []
        for item in result.results:
            if item.status in ("FAILED", "WARNING"):
                failed_rules.append({
                    "rule_id": item.rule_id,
                    "rule_name": item.rule_name,
                    "status": item.status,
                    "severity": item.severity,
                    "message": item.message,
                })
            if evidence_collector:
                evidence_collector.record_validation_result(
                    document_id=doc.document_id,
                    rule_id=item.rule_id,
                    status=item.status,
                    details=item.message,
                )

        return {
            "document_id": doc.document_id,
            "run_id": result.id,
            "overall_status": result.overall_status,
            "total_rules": result.total_rules_evaluated,
            "passed": result.rules_passed,
            "failed": result.rules_failed,
            "warnings": result.rules_warning,
            "flagged_issues": failed_rules,
        }


class RunReconciliationTool(BaseAgentTool):
    name = "run_reconciliation"
    description = "Execute deterministic 2-way or 3-way matching between invoice, PO, and goods receipt."
    args_schema = RunReconciliationInput
    is_sensitive = False

    def _run(self, user: User, db: Session, args: RunReconciliationInput, evidence_collector: Optional[EvidenceCollector], tenant_id: str) -> Any:
        inv = db.query(InvoiceDetails).filter(InvoiceDetails.id == args.invoice_id).first()
        if not inv:
            raise ValueError(f"InvoiceDetails with ID {args.invoice_id} not found.")

        mode_enum = MatchMode.THREE_WAY if args.match_mode.upper() == "THREE_WAY" else MatchMode.TWO_WAY
        rec_run, findings = APService.execute_reconciliation(
            db=db,
            invoice_id=args.invoice_id,
            po_id=args.po_id,
            grn_id=args.grn_id,
            match_mode=mode_enum,
            triggered_by_id=user.id,
        )

        findings_summary = []
        for f in findings:
            findings_summary.append({
                "rule_id": f.rule_id,
                "severity": f.severity.value,
                "field_name": f.field_name,
                "expected": f.expected_value,
                "actual": f.actual_value,
                "variance": float(f.variance_amount) if f.variance_amount is not None else None,
                "recommended_action": f.recommended_action,
            })
            if evidence_collector:
                evidence_collector.record_validation_result(
                    document_id=str(inv.document_id),
                    rule_id=f.rule_id,
                    status=f.severity.value,
                    details=f"Expected: {f.expected_value}, Actual: {f.actual_value}. {f.recommended_action}",
                    field_name=f.field_name,
                )

        return {
            "reconciliation_run_id": rec_run.id,
            "run_number": rec_run.run_number,
            "invoice_id": args.invoice_id,
            "status": rec_run.status.value,
            "match_mode": rec_run.match_mode.value,
            "findings_count": len(findings),
            "findings": findings_summary,
        }


class GetDiscrepancyDetailsTool(BaseAgentTool):
    name = "get_discrepancy_details"
    description = "Retrieve granular discrepancy findings for a specific reconciliation run."
    args_schema = GetDiscrepancyDetailsInput
    is_sensitive = False

    def _run(self, user: User, db: Session, args: GetDiscrepancyDetailsInput, evidence_collector: Optional[EvidenceCollector], tenant_id: str) -> Any:
        findings = db.query(ReconciliationFinding).filter(
            ReconciliationFinding.reconciliation_run_id == args.reconciliation_run_id
        ).all()

        results = []
        for f in findings:
            results.append({
                "id": f.id,
                "rule_id": f.rule_id,
                "severity": f.severity.value,
                "field_name": f.field_name,
                "expected_value": f.expected_value,
                "actual_value": f.actual_value,
                "variance_amount": float(f.variance_amount) if f.variance_amount is not None else None,
                "variance_percentage": float(f.variance_percentage) if f.variance_percentage is not None else None,
                "tolerance_threshold": f.tolerance_threshold,
                "recommended_action": f.recommended_action,
                "is_review_required": f.is_review_required,
            })
            if evidence_collector:
                evidence_collector.record_validation_result(
                    document_id=f"run_{args.reconciliation_run_id}",
                    rule_id=f.rule_id,
                    status=f.severity.value,
                    details=f"{f.field_name}: expected {f.expected_value}, got {f.actual_value}. Action: {f.recommended_action}",
                )

        return {"reconciliation_run_id": args.reconciliation_run_id, "total_findings": len(results), "findings": results}


class CreateReviewCaseTool(BaseAgentTool):
    name = "create_review_case"
    description = "Enqueues an eligible document into the human review queue. Requires REVIEWER or ADMIN role."
    args_schema = CreateReviewCaseInput
    requires_permission = "REVIEWER"
    is_sensitive = True

    def _run(self, user: User, db: Session, args: CreateReviewCaseInput, evidence_collector: Optional[EvidenceCollector], tenant_id: str) -> Any:
        doc = self._resolve_document(db, args.document_id)
        if not doc:
            raise ValueError(f"Document '{args.document_id}' not found.")

        prio_map = {
            "LOW": ReviewPriority.LOW,
            "MEDIUM": ReviewPriority.MEDIUM,
            "HIGH": ReviewPriority.HIGH,
            "CRITICAL": ReviewPriority.CRITICAL,
        }
        priority = prio_map.get(args.priority.upper(), ReviewPriority.MEDIUM)

        item = ReviewQueueService.evaluate_and_enqueue_document(
            db=db,
            document_id=doc.id,
            reason=f"[Agent Enqueued] {args.reason}",
            priority=priority,
            trigger_type="OPERATIONAL_AGENT_INVESTIGATION",
        )

        if evidence_collector:
            evidence_collector.record_recommendation(
                document_id=doc.document_id,
                recommendation=f"Review Case #{item.id if item else 'queued'} opened with priority {args.priority}: {args.reason}",
            )

        return {
            "case_id": item.id if item else None,
            "document_id": doc.document_id,
            "status": "QUEUED",
            "priority": args.priority.upper(),
            "reason": args.reason,
        }


class AssignReviewCaseTool(BaseAgentTool):
    name = "assign_review_case"
    description = "Assigns an existing review case or AP approval case to an authorized user. Requires REVIEWER or ADMIN role."
    args_schema = AssignReviewCaseInput
    requires_permission = "REVIEWER"
    is_sensitive = True

    def _run(self, user: User, db: Session, args: AssignReviewCaseInput, evidence_collector: Optional[EvidenceCollector], tenant_id: str) -> Any:
        # Resolve target reviewer user
        target_user = None
        if args.reviewer_username_or_id.isdigit():
            target_user = db.query(User).filter(User.id == int(args.reviewer_username_or_id)).first()
        if not target_user:
            target_user = db.query(User).filter(User.username == args.reviewer_username_or_id.strip()).first()

        if not target_user:
            raise ValueError(f"Reviewer user '{args.reviewer_username_or_id}' not found.")

        if args.case_type.upper() == "AP_APPROVAL":
            case = db.query(APApprovalCase).filter(APApprovalCase.id == args.case_id).first()
            if not case:
                raise ValueError(f"APApprovalCase #{args.case_id} not found.")
            case.assigned_approver_id = target_user.id
            db.commit()
            return {"case_id": case.id, "case_type": "AP_APPROVAL", "assigned_to": target_user.username}
        else:
            queue_item = db.query(ReviewQueue).filter(ReviewQueue.id == args.case_id).first()
            if not queue_item:
                raise ValueError(f"ReviewQueue item #{args.case_id} not found.")
            queue_item.assigned_to_id = target_user.id
            queue_item.status = ReviewStatus.IN_REVIEW
            db.commit()
            return {"case_id": queue_item.id, "case_type": "DOCUMENT_REVIEW", "assigned_to": target_user.username}


class PrepareReportTool(BaseAgentTool):
    name = "prepare_report"
    description = "Compile a structured markdown summary report of document verification, validation, and discrepancies."
    args_schema = PrepareReportInput
    is_sensitive = False

    def _run(self, user: User, db: Session, args: PrepareReportInput, evidence_collector: Optional[EvidenceCollector], tenant_id: str) -> Any:
        lines = [f"# Operational Investigation Report: {args.report_type}"]

        if args.document_id:
            doc = self._resolve_document(db, args.document_id)
            if doc:
                lines.append(f"**Document ID:** `{doc.document_id}` ({doc.original_filename})")
                lines.append(f"**Lifecycle Status:** `{doc.status.value}`")
                if doc.invoice_details:
                    inv = doc.invoice_details
                    lines.append(f"**Invoice Number:** {inv.invoice_number or 'N/A'}")
                    lines.append(f"**Vendor:** {inv.vendor_name or 'N/A'}")
                    lines.append(f"**Total Amount:** {inv.currency} {inv.total_amount}")
                    lines.append(f"**Reconciliation Status:** `{inv.reconciliation_status}`")

        if args.reconciliation_run_id:
            rec = db.query(ReconciliationRun).filter(ReconciliationRun.id == args.reconciliation_run_id).first()
            if rec:
                lines.append(f"\n### Reconciliation Run `{rec.run_number}`")
                lines.append(f"- **Mode:** {rec.match_mode.value}")
                lines.append(f"- **Status:** `{rec.status.value}`")
                lines.append(f"- **Findings Count:** {len(rec.findings)}")
                for f in rec.findings:
                    lines.append(f"  - [{f.severity.value}] **{f.rule_id}**: Expected `{f.expected_value}`, got `{f.actual_value}`. Action: {f.recommended_action}")

        report_content = "\n".join(lines)
        return {"report_type": args.report_type, "content": report_content}


class GetWorkflowStatusTool(BaseAgentTool):
    name = "get_workflow_status"
    description = "Read full processing lifecycle status of a document from ingestion through reconciliation."
    args_schema = GetWorkflowStatusInput
    is_sensitive = False

    def _run(self, user: User, db: Session, args: GetWorkflowStatusInput, evidence_collector: Optional[EvidenceCollector], tenant_id: str) -> Any:
        doc = self._resolve_document(db, args.document_id)
        if not doc:
            raise ValueError(f"Document '{args.document_id}' not found.")

        access_ok, access_err = check_document_access(user, doc, tenant_id)
        if not access_ok:
            raise SecurityViolationError(access_err)

        stages = {
            "upload": {"status": "COMPLETED", "uploaded_at": doc.created_at.isoformat() if doc.created_at else None},
            "ocr": {"status": "COMPLETED" if doc.ocr_confidence is not None else doc.status.value, "confidence": doc.ocr_confidence},
            "classification": {
                "status": "COMPLETED" if doc.classification else "PENDING",
                "predicted_type": doc.classification.predicted_type if doc.classification else None,
            },
            "extraction": {
                "status": "COMPLETED" if doc.invoice_details or doc.contract_details or doc.form_details else "PENDING",
                "type": "invoice" if doc.invoice_details else ("contract" if doc.contract_details else ("form" if doc.form_details else None)),
            },
            "validation": {
                "status": "COMPLETED" if doc.validation_runs else "PENDING",
                "runs_count": len(doc.validation_runs),
            },
            "reconciliation": {
                "status": doc.invoice_details.reconciliation_status if doc.invoice_details else "N/A",
            },
            "review": {
                "in_queue": doc.review_item is not None,
                "status": doc.review_item.status.value if doc.review_item else "NONE",
            },
        }

        return {"document_id": doc.document_id, "overall_status": doc.status.value, "stages": stages}


class RequestApprovalTool(BaseAgentTool):
    name = "request_approval"
    description = "Submits an approval case for human manager sign-off on an out-of-tolerance invoice. Note: The agent cannot independently approve or pay invoices."
    args_schema = RequestApprovalInput
    requires_permission = "REVIEWER"
    is_sensitive = True

    def _run(self, user: User, db: Session, args: RequestApprovalInput, evidence_collector: Optional[EvidenceCollector], tenant_id: str) -> Any:
        inv = db.query(InvoiceDetails).filter(InvoiceDetails.id == args.invoice_id).first()
        if not inv:
            raise ValueError(f"InvoiceDetails with ID {args.invoice_id} not found.")

        # STRICT RESTRICTION: The agent CANNOT approve or pay the invoice.
        # It creates an APApprovalCase requiring human approval!
        approval_case = APApprovalCase(
            case_number=f"APC-{time.strftime('%Y%m%d')}-{int(time.time() * 1000) % 100000:05d}",
            invoice_id=inv.id,
            status=ApprovalStatus.PENDING_APPROVAL,
            approval_tier=1,
            trigger_reasons_snapshot=json.dumps([f"[Agent Requested] {args.justification}"]),
            requested_action=args.requested_action,
        )
        db.add(approval_case)
        db.commit()
        db.refresh(approval_case)

        if evidence_collector:
            evidence_collector.record_recommendation(
                document_id=str(inv.document_id),
                recommendation=f"Submitted AP Approval Case `{approval_case.case_number}` awaiting manager sign-off: {args.justification}",
            )

        return {
            "case_id": approval_case.id,
            "case_number": approval_case.case_number,
            "invoice_id": inv.id,
            "status": "PENDING_APPROVAL",
            "message": "Approval request queued. An authorized finance manager must sign off before funds can be released.",
        }


class PrepareWorkflowCaseTool(BaseAgentTool):
    name = "prepare_workflow_case"
    description = (
        "Initializes or advances a durable AP workflow case for an authorized invoice. "
        "Evaluates active approval policies and computes governance requirements."
    )
    args_schema = PrepareWorkflowCaseInput
    requires_permission = "REVIEWER"
    is_sensitive = True

    def _run(
        self,
        args: PrepareWorkflowCaseInput,
        user: User,
        db: Session,
        evidence_collector: Optional[EvidenceCollector] = None,
    ) -> Dict[str, Any]:
        from app.services.workflow.service import APWorkflowService
        result = APWorkflowService.agent_prepare_case(
            db=db,
            invoice_id=args.invoice_id,
            agent_user=user,
            rationale=args.rationale,
        )
        if evidence_collector:
            evidence_collector.record_recommendation(
                document_id=str(args.invoice_id),
                recommendation=f"Prepared workflow case {result['case_number']} (State: {result['current_state']}).",
            )
        return result


class RecommendReviewerTool(BaseAgentTool):
    name = "recommend_reviewer"
    description = "Recommends an optimal human reviewer for a workflow case based on department, amount tier, or workload."
    args_schema = RecommendReviewerInput
    requires_permission = None
    is_sensitive = False

    def _run(
        self,
        args: RecommendReviewerInput,
        user: User,
        db: Session,
        evidence_collector: Optional[EvidenceCollector] = None,
    ) -> Dict[str, Any]:
        from app.models.workflow import APWorkflowCase, APWorkflowEvent
        from datetime import datetime, timezone
        case = db.get(APWorkflowCase, args.case_id)
        if not case:
            raise ValueError(f"Workflow case ID {args.case_id} not found.")

        event = APWorkflowEvent(
            workflow_case_id=case.id,
            user_id=user.id,
            actor_type="AGENT",
            from_state=case.current_state.value,
            to_state=case.current_state.value,
            action="AGENT_RECOMMEND_REVIEWER",
            rationale=f"Recommended reviewer '{args.recommended_reviewer_username}': {args.justification}",
            created_at=datetime.now(timezone.utc),
        )
        db.add(event)
        db.commit()

        return {
            "case_id": case.id,
            "case_number": case.case_number,
            "recommended_reviewer": args.recommended_reviewer_username,
            "justification": args.justification,
            "status": "RECORDED",
        }


class DraftMissingInfoRequestTool(BaseAgentTool):
    name = "draft_missing_info_request"
    description = "Drafts a formal, courteous request for missing invoice data, PO numbers, or delivery receipts."
    args_schema = DraftMissingInfoRequestInput
    requires_permission = "REVIEWER"
    is_sensitive = True

    def _run(
        self,
        args: DraftMissingInfoRequestInput,
        user: User,
        db: Session,
        evidence_collector: Optional[EvidenceCollector] = None,
    ) -> Dict[str, Any]:
        from app.models.workflow import APWorkflowCase, APWorkflowEvent
        from app.services.workflow.outbox import WorkflowOutboxDispatcher
        from datetime import datetime, timezone

        case = db.get(APWorkflowCase, args.case_id)
        if not case:
            raise ValueError(f"Workflow case ID {args.case_id} not found.")

        now = datetime.now(timezone.utc)
        event = APWorkflowEvent(
            workflow_case_id=case.id,
            user_id=user.id,
            actor_type="AGENT",
            from_state=case.current_state.value,
            to_state=case.current_state.value,
            action="AGENT_DRAFT_INQUIRY",
            rationale=f"Draft inquiry to {args.recipient_type}: Missing [{', '.join(args.missing_items)}]. Draft: {args.message_draft}",
            evidence_refs={"missing_items": args.missing_items},
            created_at=now,
        )
        db.add(event)

        dedup_key = f"draft_info_{case.id}_{now.timestamp()}"
        WorkflowOutboxDispatcher.enqueue(
            db=db,
            case_id=case.id,
            tenant_id=case.tenant_id,
            event_type="WORKFLOW_INQUIRY_DRAFTED",
            deduplication_key=dedup_key,
            payload={
                "case_number": case.case_number,
                "recipient_type": args.recipient_type,
                "missing_items": args.missing_items,
                "message_draft": args.message_draft,
            },
        )
        db.commit()

        return {
            "case_id": case.id,
            "case_number": case.case_number,
            "recipient_type": args.recipient_type,
            "missing_items": args.missing_items,
            "draft_message": args.message_draft,
            "status": "QUEUED_FOR_REVIEW",
        }


class ProposeCorrectionTool(BaseAgentTool):
    name = "propose_correction"
    description = "Proposes a verifiable field correction with grounding evidence. Requires human reviewer confirmation."
    args_schema = ProposeCorrectionInput
    requires_permission = "REVIEWER"
    is_sensitive = True

    def _run(
        self,
        args: ProposeCorrectionInput,
        user: User,
        db: Session,
        evidence_collector: Optional[EvidenceCollector] = None,
    ) -> Dict[str, Any]:
        from app.models.invoice import InvoiceDetails
        from app.models.review import ReviewQueue, ReviewPriority, ReviewStatus
        from datetime import datetime, timezone

        inv = db.get(InvoiceDetails, args.invoice_id)
        if not inv:
            raise ValueError(f"Invoice ID {args.invoice_id} not found.")

        if evidence_collector:
            evidence_collector.record_recommendation(
                document_id=str(inv.document_id),
                recommendation=f"Proposed correction for field '{args.field_name}' -> '{args.proposed_value}': {args.evidence_reason}",
            )

        return {
            "invoice_id": inv.id,
            "field_name": args.field_name,
            "proposed_value": args.proposed_value,
            "evidence_reason": args.evidence_reason,
            "message": "Field correction proposal logged. An authorized reviewer must confirm the correction in the review queue.",
        }


class RecommendWorkflowDecisionTool(BaseAgentTool):
    name = "recommend_workflow_decision"
    description = (
        "Records an AI recommendation (APPROVE or REJECT) with rationale for human managerial review. "
        "Strict Security Invariant: The agent cannot independently authorize or approve invoices."
    )
    args_schema = RecommendWorkflowDecisionInput
    requires_permission = None
    is_sensitive = False

    def _run(
        self,
        args: RecommendWorkflowDecisionInput,
        user: User,
        db: Session,
        evidence_collector: Optional[EvidenceCollector] = None,
    ) -> Dict[str, Any]:
        from app.services.workflow.service import APWorkflowService
        result = APWorkflowService.agent_recommend_decision(
            db=db,
            case_id=args.case_id,
            recommendation=args.recommendation,
            justification=args.justification,
            confidence=args.confidence,
            agent_user=user,
        )
        if evidence_collector:
            evidence_collector.record_recommendation(
                document_id=str(args.case_id),
                recommendation=f"Recommended [{args.recommendation}] for case {result['case_number']}: {args.justification}",
            )
        return result


# ============================================================
# Central Registry
# ============================================================

class ToolRegistry:
    """Registry maintaining available operational agent tools with strict validation and authorization."""

    def __init__(self):
        self._tools: Dict[str, BaseAgentTool] = {}
        self._register_default_tools()

    def _register_default_tools(self):
        tools = [
            SearchDocumentsTool(),
            GetDocumentMetadataTool(),
            GetExtractedInvoiceFieldsTool(),
            GetSourceEvidenceTool(),
            RunInvoiceValidationTool(),
            RunReconciliationTool(),
            GetDiscrepancyDetailsTool(),
            CreateReviewCaseTool(),
            AssignReviewCaseTool(),
            PrepareReportTool(),
            GetWorkflowStatusTool(),
            RequestApprovalTool(),
            PrepareWorkflowCaseTool(),
            RecommendReviewerTool(),
            DraftMissingInfoRequestTool(),
            ProposeCorrectionTool(),
            RecommendWorkflowDecisionTool(),
        ]
        for t in tools:
            self._tools[t.name] = t

    def get_tool(self, name: str) -> Optional[BaseAgentTool]:
        return self._tools.get(name)

    def list_tools(self) -> List[BaseAgentTool]:
        return list(self._tools.values())

    def get_definitions_for_user(self, user: User) -> List[Dict[str, Any]]:
        """Returns standard OpenAI-compatible tool definitions filtered by user access."""
        defs = []
        for tool in self._tools.values():
            auth_ok, _ = check_tool_authorization(
                tool_name=tool.name,
                user=user,
                is_sensitive=tool.is_sensitive,
                requires_permission=tool.requires_permission,
            )
            if auth_ok:
                defs.append(tool.to_tool_definition())
        return defs


# Global registry singleton
tool_registry = ToolRegistry()
