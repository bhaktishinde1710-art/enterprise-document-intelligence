import json
import logging
import re
from typing import List, Optional, Set
from sqlalchemy.orm import Session

from app.models.contract import ContractClause, ContractDetails
from app.models.document import Document
from app.services.validation.base import BaseValidator, ValidationExecutionResult, ValidationRuleResult

logger = logging.getLogger("enterprise_document_intelligence.validation.contract")

CRITICAL_CLAUSE_FAMILIES = {"TERMINATION", "CONFIDENTIALITY"}


class ContractValidator(BaseValidator):
    """
    Validates extracted contract terms, timeline ordering, counterparty adequacy,
    and clause evidence while strictly reporting risk indicators as non-error review cues.
    Does NOT offer legal conclusions or legal compliance certifications.
    """

    def validate(self, doc: Document, db: Session) -> ValidationExecutionResult:
        rule_results: List[ValidationRuleResult] = []
        contract_details: Optional[ContractDetails] = (
            doc.contract_details
            or db.query(ContractDetails).filter(ContractDetails.document_id == doc.id).first()
        )

        if not contract_details:
            rule_results.append(
                ValidationRuleResult(
                    rule_id="CON_EXTRACT_PREREQ",
                    validation_type="PREREQUISITE",
                    status="ERROR",
                    severity="CRITICAL",
                    message="Document has no extracted contract intelligence records. Extraction must precede validation.",
                    affected_fields=["contract_details"],
                    requires_review=True,
                )
            )
            return self._compile_run_result(doc.document_id, "contract", rule_results)

        clauses: List[ContractClause] = (
            contract_details.clauses
            if contract_details.clauses
            else db.query(ContractClause).filter(ContractClause.contract_id == contract_details.id).all()
        )

        # ----------------------------------------------------------------------
        # Rule 1: CON_ESSENTIAL_METADATA (Counterparties & Effective Date)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_essential_metadata(contract_details))

        # ----------------------------------------------------------------------
        # Rule 2: CON_TIMELINE_ORDER (Expiration Date >= Effective Date)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_timeline_order(contract_details))

        # ----------------------------------------------------------------------
        # Rule 3: CON_RENEWAL_TIMELINE (Renewal Date Consistency)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_renewal_timeline(contract_details))

        # ----------------------------------------------------------------------
        # Rule 4: CON_DATE_AMBIGUITY (Ambiguous or Unparseable Date Milestones)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_date_ambiguities(contract_details, doc))

        # ----------------------------------------------------------------------
        # Rule 5: CON_NOTICE_PERIOD (Notice Period Feasibility)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_notice_period(contract_details))

        # ----------------------------------------------------------------------
        # Rule 6: CON_CRITICAL_CLAUSES (Essential Clause Evidence Presence)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_critical_clauses(clauses))

        # ----------------------------------------------------------------------
        # Rule 7: CON_HIGH_RISK_CLAUSES (Risk Indicators Separated From Errors)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_risk_indicators(clauses))

        # ----------------------------------------------------------------------
        # Rule 8: CON_SIGNATURE_STATUS (Execution / Signature State)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_signature_status(contract_details))

        return self._compile_run_result(doc.document_id, "contract", rule_results)

    def _validate_essential_metadata(self, contract: ContractDetails) -> ValidationRuleResult:
        parties_data = []
        if contract.parties:
            try:
                parties_data = json.loads(contract.parties) if isinstance(contract.parties, str) else contract.parties
            except Exception:
                parties_data = []

        missing_items = []
        if len(parties_data) < 2:
            missing_items.append("parties (minimum 2 counterparties expected)")
        if not contract.effective_date:
            missing_items.append("effective_date")

        if missing_items:
            return ValidationRuleResult(
                rule_id="CON_ESSENTIAL_METADATA",
                validation_type="ESSENTIAL_METADATA",
                status="REVIEW_REQUIRED",
                severity="HIGH",
                message=f"Essential contract metadata incomplete: {', '.join(missing_items)}. Manual review recommended.",
                affected_fields=["parties", "effective_date"],
                observed_value=f"Parties count: {len(parties_data)}, Effective date: {contract.effective_date}",
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="CON_ESSENTIAL_METADATA",
            validation_type="ESSENTIAL_METADATA",
            status="PASS",
            severity="LOW",
            message=f"Essential counterparties ({len(parties_data)} identified) and effective date are present.",
            affected_fields=["parties", "effective_date"],
        )

    def _validate_timeline_order(self, contract: ContractDetails) -> ValidationRuleResult:
        if contract.effective_date and contract.expiration_date:
            if contract.expiration_date < contract.effective_date:
                return ValidationRuleResult(
                    rule_id="CON_TIMELINE_ORDER",
                    validation_type="CHRONOLOGICAL_CONSISTENCY",
                    status="ERROR",
                    severity="HIGH",
                    message=(
                        f"Chronological conflict detected: Expiration date ({contract.expiration_date.isoformat()}) "
                        f"precedes effective date ({contract.effective_date.isoformat()})."
                    ),
                    affected_fields=["effective_date", "expiration_date"],
                    observed_value=contract.expiration_date.isoformat(),
                    expected_value=f">= {contract.effective_date.isoformat()}",
                    requires_review=True,
                )
            return ValidationRuleResult(
                rule_id="CON_TIMELINE_ORDER",
                validation_type="CHRONOLOGICAL_CONSISTENCY",
                status="PASS",
                severity="LOW",
                message="Effective date precedes expiration date as expected.",
                affected_fields=["effective_date", "expiration_date"],
            )

        return ValidationRuleResult(
            rule_id="CON_TIMELINE_ORDER",
            validation_type="CHRONOLOGICAL_CONSISTENCY",
            status="PASS",
            severity="LOW",
            message="Contract lacks fixed expiration date or effective date; skipping sequence check.",
            affected_fields=["effective_date", "expiration_date"],
        )

    def _validate_renewal_timeline(self, contract: ContractDetails) -> ValidationRuleResult:
        if contract.renewal_date and contract.effective_date:
            if contract.renewal_date < contract.effective_date:
                return ValidationRuleResult(
                    rule_id="CON_RENEWAL_TIMELINE",
                    validation_type="CHRONOLOGICAL_CONSISTENCY",
                    status="ERROR",
                    severity="HIGH",
                    message=(
                        f"Potential timeline discrepancy: Renewal date ({contract.renewal_date.isoformat()}) "
                        f"precedes effective date ({contract.effective_date.isoformat()})."
                    ),
                    affected_fields=["effective_date", "renewal_date"],
                    observed_value=contract.renewal_date.isoformat(),
                    expected_value=f">= {contract.effective_date.isoformat()}",
                    requires_review=True,
                )
            return ValidationRuleResult(
                rule_id="CON_RENEWAL_TIMELINE",
                validation_type="CHRONOLOGICAL_CONSISTENCY",
                status="PASS",
                severity="LOW",
                message="Renewal date occurs chronologically after the effective date.",
                affected_fields=["effective_date", "renewal_date"],
            )

        return ValidationRuleResult(
            rule_id="CON_RENEWAL_TIMELINE",
            validation_type="CHRONOLOGICAL_CONSISTENCY",
            status="PASS",
            severity="LOW",
            message="No renewal date extracted; timeline consistency satisfied.",
            affected_fields=["renewal_date"],
        )

    def _validate_date_ambiguities(self, contract: ContractDetails, doc: Document) -> ValidationRuleResult:
        raw = doc.ocr_raw_text or ""
        ambiguous_pattern = re.search(r"\b(0[1-9]|1[0-2])/(0[1-9]|1[0-2])/(\d{4})\b", raw)
        if ambiguous_pattern:
            d_str = ambiguous_pattern.group(0)
            return ValidationRuleResult(
                rule_id="CON_DATE_AMBIGUITY",
                validation_type="FORMAT_VALIDATION",
                status="REVIEW_REQUIRED",
                severity="MEDIUM",
                message=f"Ambiguous date notation '{d_str}' detected in agreement text. Manual review recommended to confirm milestone schedule.",
                affected_fields=["effective_date", "expiration_date"],
                evidence=d_str,
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="CON_DATE_AMBIGUITY",
            validation_type="FORMAT_VALIDATION",
            status="PASS",
            severity="LOW",
            message="All extracted contract dates are clear and unambiguous.",
            affected_fields=["effective_date", "expiration_date"],
        )

    def _validate_notice_period(self, contract: ContractDetails) -> ValidationRuleResult:
        if contract.notice_period_days is not None:
            if contract.notice_period_days < 0 or contract.notice_period_days > 365:
                return ValidationRuleResult(
                    rule_id="CON_NOTICE_PERIOD",
                    validation_type="VALUE_SANITY",
                    status="WARNING",
                    severity="MEDIUM",
                    message=(
                        f"Unusual notice period extracted ({contract.notice_period_days} days). "
                        "Typical commercial notice periods range between 15 and 180 days. Manual verification recommended."
                    ),
                    affected_fields=["notice_period_days"],
                    observed_value=str(contract.notice_period_days),
                    requires_review=True,
                )
            return ValidationRuleResult(
                rule_id="CON_NOTICE_PERIOD",
                validation_type="VALUE_SANITY",
                status="PASS",
                severity="LOW",
                message=f"Notice period of {contract.notice_period_days} days falls within typical commercial parameters.",
                affected_fields=["notice_period_days"],
            )

        if contract.notice_period:
            return ValidationRuleResult(
                rule_id="CON_NOTICE_PERIOD",
                validation_type="VALUE_SANITY",
                status="WARNING",
                severity="LOW",
                message=f"Notice period text extracted ('{contract.notice_period}') but could not be parsed to a definitive day count.",
                affected_fields=["notice_period"],
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="CON_NOTICE_PERIOD",
            validation_type="VALUE_SANITY",
            status="PASS",
            severity="LOW",
            message="No notice period specified; skipping duration evaluation.",
            affected_fields=["notice_period_days"],
        )

    def _validate_critical_clauses(self, clauses: List[ContractClause]) -> ValidationRuleResult:
        detected_types: Set[str] = {c.clause_type for c in clauses}
        missing = CRITICAL_CLAUSE_FAMILIES - detected_types

        if missing:
            return ValidationRuleResult(
                rule_id="CON_CRITICAL_CLAUSES",
                validation_type="CLAUSE_EVIDENCE",
                status="REVIEW_REQUIRED",
                severity="MEDIUM",
                message=(
                    f"Clause evidence for standard corporate provisions ({', '.join(sorted(missing))}) "
                    "was not detected in extracted sections. Manual review recommended to confirm agreement scope."
                ),
                affected_fields=["clauses"],
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="CON_CRITICAL_CLAUSES",
            validation_type="CLAUSE_EVIDENCE",
            status="PASS",
            severity="LOW",
            message=f"Evidence for critical corporate clauses ({', '.join(sorted(CRITICAL_CLAUSE_FAMILIES))}) is present.",
            affected_fields=["clauses"],
        )

    def _validate_risk_indicators(self, clauses: List[ContractClause]) -> ValidationRuleResult:
        high_risk = [c for c in clauses if c.risk_level == "HIGH" or c.requires_human_attention]

        if high_risk:
            clause_names = [c.clause_type for c in high_risk]
            return ValidationRuleResult(
                rule_id="CON_HIGH_RISK_CLAUSES",
                validation_type="RISK_INDICATOR",
                status="REVIEW_REQUIRED",
                severity="MEDIUM",
                message=(
                    f"Elevated risk indicators identified in {len(high_risk)} clause(s): {', '.join(clause_names)}. "
                    "This is an informational risk indicator, not a deterministic rule failure. Legal review recommended."
                ),
                affected_fields=["clauses"],
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="CON_HIGH_RISK_CLAUSES",
            validation_type="RISK_INDICATOR",
            status="PASS",
            severity="LOW",
            message="No high-risk clause flags or human attention indicators triggered.",
            affected_fields=["clauses"],
        )

    def _validate_signature_status(self, contract: ContractDetails) -> ValidationRuleResult:
        status = contract.signature_status or "UNKNOWN"
        if status == "UNSIGNED":
            return ValidationRuleResult(
                rule_id="CON_SIGNATURE_STATUS",
                validation_type="EXECUTION_STATUS",
                status="REVIEW_REQUIRED",
                severity="LOW",
                message="Document appears unexecuted with blank or unsigned signature blocks. Manual confirmation recommended.",
                affected_fields=["signature_status"],
                observed_value="UNSIGNED",
                requires_review=True,
            )
        elif status == "UNKNOWN":
            return ValidationRuleResult(
                rule_id="CON_SIGNATURE_STATUS",
                validation_type="EXECUTION_STATUS",
                status="REVIEW_REQUIRED",
                severity="LOW",
                message="Signature execution status could not be decisively verified from visual evidence.",
                affected_fields=["signature_status"],
                observed_value="UNKNOWN",
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="CON_SIGNATURE_STATUS",
            validation_type="EXECUTION_STATUS",
            status="PASS",
            severity="LOW",
            message="Contract displays executed signature evidence.",
            affected_fields=["signature_status"],
            observed_value="SIGNED",
        )
