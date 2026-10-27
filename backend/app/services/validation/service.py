import json
import logging
import uuid
from typing import Dict, List, Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.contract import ContractDetails
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.form import FormDetails
from app.models.invoice import InvoiceDetails
from app.models.validation import ValidationResult, ValidationRun, ValidationStatus
from app.schemas.validation import (
    ValidationHistoryResponse,
    ValidationResultItemResponse,
    ValidationRunResponse,
)
from app.services.validation.base import BaseValidator, ValidationExecutionResult
from app.services.validation.contract_validator import ContractValidator
from app.services.validation.form_validator import FormValidator
from app.services.validation.invoice_validator import InvoiceValidator

logger = logging.getLogger("enterprise_document_intelligence.validation.service")


class ValidationService:
    """
    Coordinates multi-document validation pipelines:
    1. Selects specialized domain validator based on document classification.
    2. Enforces extraction prerequisites.
    3. Runs deterministic and heuristic cross-checks without mutating source text.
    4. Persists execution runs and individual rule results transactionally.
    5. Updates document lifecycle status and emits immutable audit logs.
    """

    def __init__(
        self,
        invoice_validator: Optional[InvoiceValidator] = None,
        contract_validator: Optional[ContractValidator] = None,
        form_validator: Optional[FormValidator] = None,
    ):
        self.invoice_validator = invoice_validator or InvoiceValidator()
        self.contract_validator = contract_validator or ContractValidator()
        self.form_validator = form_validator or FormValidator()

    def get_validator_for_type(self, doc_type: str) -> BaseValidator:
        clean_type = (doc_type or "").lower().strip()
        if clean_type == "invoice":
            return self.invoice_validator
        elif clean_type == "contract":
            return self.contract_validator
        elif clean_type == "form":
            return self.form_validator
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported document type for validation: '{doc_type}'. Supported types: INVOICE, CONTRACT, FORM.",
            )

    def validate_document(
        self,
        db: Session,
        document_id: str,
        user_id: int,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> ValidationRunResponse:
        # 1. Fetch Document
        doc = db.query(Document).filter(
            (Document.document_id == document_id)
            | (Document.id == int(document_id) if document_id.isdigit() else False)
        ).first()

        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )

        # 2. Check Classification
        pred_type = None
        if doc.classification and doc.classification.predicted_type:
            pred_type = doc.classification.predicted_type
        elif doc.classification and doc.classification.predicted_class:
            pred_type = doc.classification.predicted_class

        if not pred_type:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Document '{doc.document_id}' has not been classified. Run classification first.",
            )

        doc_type_str = pred_type.lower()
        validator = self.get_validator_for_type(doc_type_str)

        # 3. Prerequisite Checks: Ensure extraction has been performed
        if doc_type_str == "invoice":
            inv_exists = db.query(InvoiceDetails).filter(InvoiceDetails.document_id == doc.id).first()
            if not inv_exists:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Document '{doc.document_id}' has not undergone invoice extraction. Run extraction first.",
                )
        elif doc_type_str == "contract":
            con_exists = db.query(ContractDetails).filter(ContractDetails.document_id == doc.id).first()
            if not con_exists:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Document '{doc.document_id}' has not undergone contract extraction. Run extraction first.",
                )
        elif doc_type_str == "form":
            form_exists = db.query(FormDetails).filter(FormDetails.document_id == doc.id).first()
            if not form_exists:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Document '{doc.document_id}' has not undergone form extraction. Run extraction first.",
                )

        # 4. Execute Validation
        try:
            execution_result: ValidationExecutionResult = validator.validate(doc, db)
        except Exception as e:
            logger.exception("Validation execution failed for document %s: %s", doc.document_id, e)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"An error occurred while executing document validation: {str(e)}",
            )

        # 5. Transactional Persistence
        run_uuid = f"val_run_{uuid.uuid4().hex[:16]}"

        # Mark prior runs as inactive
        db.query(ValidationRun).filter(ValidationRun.document_id == doc.id).update(
            {"is_active": False}, synchronize_session=False
        )

        validation_run = ValidationRun(
            run_id=run_uuid,
            document_id=doc.id,
            document_type=doc_type_str,
            overall_status=execution_result.overall_status,
            rule_set_version=execution_result.rule_set_version,
            total_rules=execution_result.total_rules,
            passed_rules=execution_result.passed_rules,
            warning_rules=execution_result.warning_rules,
            review_required_rules=execution_result.review_required_rules,
            error_rules=execution_result.error_rules,
            requires_review=execution_result.requires_review,
            is_active=True,
            created_at=execution_result.timestamp,
        )
        db.add(validation_run)
        db.flush()

        result_item_responses: List[ValidationResultItemResponse] = []

        for rule in execution_result.results:
            aff_fields_str = json.dumps(rule.affected_fields) if rule.affected_fields else None
            # Validate status enum
            try:
                status_enum = ValidationStatus(rule.status)
            except ValueError:
                status_enum = ValidationStatus.REVIEW_REQUIRED

            v_res = ValidationResult(
                run_id=run_uuid,
                document_id=doc.id,
                rule_id=rule.rule_id,
                document_type=doc_type_str,
                status=status_enum,
                validation_type=rule.validation_type,
                field_name=rule.field_name or (rule.affected_fields[0] if rule.affected_fields else None),
                affected_fields=aff_fields_str,
                message=rule.message,
                severity=rule.severity,
                observed_value=rule.observed_value,
                expected_value=rule.expected_value,
                evidence=rule.evidence,
                rule_set_version=rule.rule_set_version,
                requires_review=rule.requires_review,
                is_resolved=False,
                created_at=rule.timestamp,
            )
            db.add(v_res)
            db.flush()

            result_item_responses.append(
                ValidationResultItemResponse(
                    id=v_res.id,
                    rule_id=rule.rule_id,
                    validation_type=rule.validation_type,
                    field_name=v_res.field_name,
                    affected_fields=rule.affected_fields,
                    status=rule.status,
                    severity=rule.severity,
                    message=rule.message,
                    observed_value=rule.observed_value,
                    expected_value=rule.expected_value,
                    evidence=rule.evidence,
                    rule_set_version=rule.rule_set_version,
                    requires_review=rule.requires_review,
                    created_at=rule.timestamp,
                )
            )

        # 6. Update Document Status & Auto-Route to Review Queue
        if execution_result.overall_status in ["ERROR", "REVIEW_REQUIRED"]:
            doc.status = DocumentStatus.REVIEW_REQUIRED
            try:
                from app.services.review.service import ReviewQueueService
                ReviewQueueService.evaluate_and_enqueue_document(
                    db=db,
                    document_id=doc.id,
                    reason=f"Validation {execution_result.overall_status.lower()}: {execution_result.error_rules} errors, {execution_result.review_required_rules} review flags",
                    trigger_type="VALIDATION_ERROR" if execution_result.overall_status == "ERROR" else "VALIDATION_REVIEW_REQUIRED",
                )
            except Exception as q_err:
                logger.warning("Failed to auto-enqueue document %s to review queue: %s", doc.document_id, q_err)
        elif execution_result.overall_status in ["PASS", "WARNING"]:
            if doc.status in [DocumentStatus.EXTRACTION_COMPLETED, DocumentStatus.REVIEW_REQUIRED]:
                doc.status = DocumentStatus.PROCESSED

        # 7. Emit Immutable Audit Log
        audit_entry = AuditLog(
            user_id=user_id,
            action="VALIDATION_EXECUTION_SUCCESS",
            resource_type="document",
            resource_id=doc.document_id,
            details=json.dumps({
                "document_id": doc.document_id,
                "run_id": run_uuid,
                "document_type": doc_type_str,
                "overall_status": execution_result.overall_status,
                "total_rules": execution_result.total_rules,
                "passed_rules": execution_result.passed_rules,
                "error_rules": execution_result.error_rules,
                "warning_rules": execution_result.warning_rules,
                "requires_review": execution_result.requires_review,
            }),
            ip_address=client_ip,
            user_agent=user_agent,
        )
        db.add(audit_entry)
        db.commit()
        db.refresh(validation_run)

        # Record Prometheus validation metrics
        try:
            from app.core.metrics import record_validation
            failures = [
                {"rule_category": r.rule_id.split("_")[0] if "_" in r.rule_id else "general", "severity": r.severity}
                for r in execution_result.results
                if r.status in ["FAILED", "ERROR"]
            ]
            record_validation(
                document_type=doc_type_str,
                status=execution_result.overall_status.lower(),
                failures=failures,
            )
        except Exception:
            pass

        return ValidationRunResponse(
            run_id=validation_run.run_id,
            document_id=doc.document_id,
            document_type=doc_type_str,
            overall_status=validation_run.overall_status,
            rule_set_version=validation_run.rule_set_version,
            total_rules=validation_run.total_rules,
            passed_rules=validation_run.passed_rules,
            warning_rules=validation_run.warning_rules,
            review_required_rules=validation_run.review_required_rules,
            error_rules=validation_run.error_rules,
            requires_review=validation_run.requires_review,
            results=result_item_responses,
            created_at=validation_run.created_at,
        )

    def get_latest_validation(
        self,
        db: Session,
        document_id: str,
        user_id: Optional[int] = None,
    ) -> ValidationRunResponse:
        doc = db.query(Document).filter(
            (Document.document_id == document_id)
            | (Document.id == int(document_id) if document_id.isdigit() else False)
        ).first()

        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )

        active_run = (
            db.query(ValidationRun)
            .filter(ValidationRun.document_id == doc.id, ValidationRun.is_active == True)
            .first()
        )

        if not active_run:
            # Fallback to latest by created_at
            active_run = (
                db.query(ValidationRun)
                .filter(ValidationRun.document_id == doc.id)
                .order_by(ValidationRun.created_at.desc())
                .first()
            )

        if not active_run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No validation results found for document '{document_id}'. Run validation first.",
            )

        # Retrieve results for this run
        results_rows = (
            db.query(ValidationResult)
            .filter(ValidationResult.run_id == active_run.run_id)
            .all()
        )

        result_items: List[ValidationResultItemResponse] = []
        for r in results_rows:
            aff_list = []
            if r.affected_fields:
                try:
                    aff_list = json.loads(r.affected_fields) if isinstance(r.affected_fields, str) else r.affected_fields
                except Exception:
                    aff_list = []

            result_items.append(
                ValidationResultItemResponse(
                    id=r.id,
                    rule_id=r.rule_id,
                    validation_type=r.validation_type,
                    field_name=r.field_name,
                    affected_fields=aff_list,
                    status=r.status.value if hasattr(r.status, "value") else str(r.status),
                    severity=r.severity,
                    message=r.message,
                    observed_value=r.observed_value,
                    expected_value=r.expected_value,
                    evidence=r.evidence,
                    rule_set_version=r.rule_set_version,
                    requires_review=r.requires_review,
                    created_at=r.created_at,
                )
            )

        return ValidationRunResponse(
            run_id=active_run.run_id,
            document_id=doc.document_id,
            document_type=active_run.document_type,
            overall_status=active_run.overall_status,
            rule_set_version=active_run.rule_set_version,
            total_rules=active_run.total_rules,
            passed_rules=active_run.passed_rules,
            warning_rules=active_run.warning_rules,
            review_required_rules=active_run.review_required_rules,
            error_rules=active_run.error_rules,
            requires_review=active_run.requires_review,
            results=result_items,
            created_at=active_run.created_at,
        )

    def get_validation_history(
        self,
        db: Session,
        document_id: str,
        user_id: Optional[int] = None,
    ) -> ValidationHistoryResponse:
        doc = db.query(Document).filter(
            (Document.document_id == document_id)
            | (Document.id == int(document_id) if document_id.isdigit() else False)
        ).first()

        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )

        runs = (
            db.query(ValidationRun)
            .filter(ValidationRun.document_id == doc.id)
            .order_by(ValidationRun.created_at.desc())
            .all()
        )

        run_responses: List[ValidationRunResponse] = []
        for run in runs:
            # We omit full results array in history list for performance or include summary
            run_responses.append(
                ValidationRunResponse(
                    run_id=run.run_id,
                    document_id=doc.document_id,
                    document_type=run.document_type,
                    overall_status=run.overall_status,
                    rule_set_version=run.rule_set_version,
                    total_rules=run.total_rules,
                    passed_rules=run.passed_rules,
                    warning_rules=run.warning_rules,
                    review_required_rules=run.review_required_rules,
                    error_rules=run.error_rules,
                    requires_review=run.requires_review,
                    results=[],
                    created_at=run.created_at,
                )
            )

        return ValidationHistoryResponse(
            document_id=doc.document_id,
            total_runs=len(run_responses),
            runs=run_responses,
        )


_validation_service: Optional[ValidationService] = None


def get_validation_service() -> ValidationService:
    global _validation_service
    if _validation_service is None:
        _validation_service = ValidationService()
    return _validation_service
