import logging
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlalchemy import select

from app.models.ap import FindingSeverity
from app.models.invoice import InvoiceDetails
from app.models.multi_agent import AgentPersona
from app.services.multi_agent.agents.base import (
    AgentExecutionResult,
    AgentExecutionStatus,
    BaseSpecialistAgent,
    InvestigationContext,
)

logger = logging.getLogger("enterprise_document_intelligence.agents.forecasting_bi")


class ForecastingBIAgent(BaseSpecialistAgent):
    """
    Forecasting and Business Intelligence Specialist Agent.
    Audits payable amounts, aging distribution buckets (0-30, 31-60, 61-90, 90+),
    and enforces transparent data sufficiency constraints (reporting descriptive schedules
    when historical records are under 3 billing cycles, avoiding pseudo-forecasting).
    """

    name = "Forecasting & Business Intelligence Agent"
    persona = AgentPersona.FORECASTING_BI_AGENT
    description = (
        "Calculates AP aging schedules, upcoming vendor cash obligations, and projects cash outflow "
        "only when historical records provide sufficient empirical foundation."
    )

    def run(self, ctx: InvestigationContext) -> AgentExecutionResult:
        findings: List[Dict[str, Any]] = []
        evidence_list: List[Dict[str, Any]] = []
        today = date.today()

        # Query all open/unpaid or general invoices for this vendor/tenant to compute aging
        query = select(InvoiceDetails).where(InvoiceDetails.tenant_id == ctx.tenant_id)
        if ctx.vendor and ctx.vendor.id:
            query = query.where(InvoiceDetails.vendor_id == ctx.vendor.id)

        all_invoices = list(ctx.db.scalars(query).all())

        # Group into aging buckets based on due_date (or invoice_date + 30 days if due_date missing)
        bucket_0_30 = Decimal("0.00")
        bucket_31_60 = Decimal("0.00")
        bucket_61_90 = Decimal("0.00")
        bucket_90_plus = Decimal("0.00")
        total_open_payables = Decimal("0.00")
        overdue_total = Decimal("0.00")

        # Distinct monthly billing cycles
        distinct_months = set()

        for inv in all_invoices:
            amt = Decimal(str(inv.total_amount or 0.0))
            inv_date = inv.invoice_date or today
            due = inv.due_date or inv_date
            distinct_months.add((inv_date.year, inv_date.month))
            total_open_payables += amt

            days_overdue = (today - due).days
            if days_overdue <= 0:
                # Current / not overdue
                bucket_0_30 += amt
            elif 1 <= days_overdue <= 30:
                bucket_0_30 += amt
                overdue_total += amt
            elif 31 <= days_overdue <= 60:
                bucket_31_60 += amt
                overdue_total += amt
            elif 61 <= days_overdue <= 90:
                bucket_61_90 += amt
                overdue_total += amt
            else:
                bucket_90_plus += amt
                overdue_total += amt

        cycle_count = len(distinct_months)
        data_sufficiency = "SUFFICIENT" if cycle_count >= 3 else "INSUFFICIENT"

        aging_distribution = {
            "bucket_current_to_30_days": float(bucket_0_30),
            "bucket_31_to_60_days": float(bucket_31_60),
            "bucket_61_to_90_days": float(bucket_61_90),
            "bucket_90_plus_days": float(bucket_90_plus),
            "total_open_payables": float(total_open_payables),
            "total_overdue": float(overdue_total),
        }

        # Insufficient history handling
        if data_sufficiency == "INSUFFICIENT":
            findings.append({
                "finding_type": "INSUFFICIENT_DATA_FOR_PREDICTIVE_FORECAST",
                "severity": FindingSeverity.INFO.value,
                "title": f"Descriptive schedule only: {cycle_count} billing cycle(s) on record",
                "description": (
                    f"Only {cycle_count} distinct billing cycle(s) identified (minimum 3 cycles required for regression projection). "
                    "Presenting deterministic empirical aging schedule; forward-looking predictive extrapolation suppressed."
                ),
                "confidence": 1.0,
                "financial_impact": 0.0,
                "evidence": {
                    "historical_billing_cycles": cycle_count,
                    "minimum_cycles_required": 3,
                    "aging_schedule": aging_distribution,
                },
            })
            evidence_list.append(findings[-1]["evidence"])
        else:
            # Sufficient history: calculate 30-day forecast run-rate
            avg_monthly_burn = float(round(total_open_payables / Decimal(str(cycle_count)), 2)) if cycle_count > 0 else 0.0
            findings.append({
                "finding_type": "CASH_OUTFLOW_SCHEDULE_PROJECTED",
                "severity": FindingSeverity.INFO.value,
                "title": f"Empirical run-rate projection: estimated 30-day outflow of {avg_monthly_burn:.2f}",
                "description": (
                    f"Based on {cycle_count} observed historical billing cycles, vendor has a baseline average monthly volume "
                    f"of {avg_monthly_burn:.2f}. Total open payables stand at {float(total_open_payables):.2f}."
                ),
                "confidence": 0.90,
                "financial_impact": avg_monthly_burn,
                "evidence": {
                    "historical_cycles": cycle_count,
                    "projected_monthly_outflow": avg_monthly_burn,
                    "aging_schedule": aging_distribution,
                },
            })
            evidence_list.append(findings[-1]["evidence"])

        # Check for severe aging / overdue debt (> 60 days)
        severe_overdue = bucket_61_90 + bucket_90_plus
        if severe_overdue > Decimal("0.0"):
            findings.append({
                "finding_type": "OVERDUE_PAYABLES_EXPOSURE",
                "severity": FindingSeverity.WARNING.value if severe_overdue < Decimal("50000.0") else FindingSeverity.ERROR.value,
                "title": f"Aged payables past 60 days overdue: {float(severe_overdue):.2f}",
                "description": (
                    f"Identified {float(severe_overdue):.2f} in aged payables exceeding 60 days past due "
                    f"({float(bucket_61_90):.2f} in 61-90 days, {float(bucket_90_plus):.2f} in 90+ days). "
                    "Risk of vendor credit hold or late interest penalties."
                ),
                "confidence": 1.0,
                "financial_impact": float(severe_overdue),
                "evidence": {
                    "bucket_61_to_90": float(bucket_61_90),
                    "bucket_90_plus": float(bucket_90_plus),
                    "total_aged_past_60d": float(severe_overdue),
                },
            })
            evidence_list.append(findings[-1]["evidence"])

        # Empirical risk score
        risk_score = 0.0
        if total_open_payables > Decimal("0.0"):
            overdue_ratio = float(overdue_total / total_open_payables)
            risk_score = min(60.0, overdue_ratio * 50.0)
        if severe_overdue > Decimal("10000.0"):
            risk_score += 20.0
        risk_score = min(100.0, max(0.0, risk_score))

        summary = (
            f"BI analysis completed across {len(all_invoices)} invoices ({cycle_count} billing cycles). "
            f"Total open: {float(total_open_payables):.2f}, Overdue: {float(overdue_total):.2f} "
            f"({data_sufficiency} for forecasting)."
        )

        return AgentExecutionResult(
            agent_name=self.name,
            persona=self.persona.value,
            status=AgentExecutionStatus.SUCCESS,
            risk_score=round(risk_score, 1),
            findings=findings,
            summary=summary,
            evidence=evidence_list,
            metrics={
                "total_invoices_audited": len(all_invoices),
                "billing_cycles": cycle_count,
                "aging_distribution": aging_distribution,
                "data_sufficiency": data_sufficiency,
            },
            data_sufficiency=data_sufficiency,
        )
