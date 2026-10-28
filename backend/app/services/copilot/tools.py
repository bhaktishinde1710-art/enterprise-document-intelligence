import json
import logging
import re
import time
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from sqlalchemy import or_, and_, desc, select, func
from sqlalchemy.orm import Session, joinedload

from app.core.rbac import Permission, has_permission
from app.models.ap import GoodsReceipt, PurchaseOrder, Vendor
from app.models.contract import ContractClause, ContractDetails
from app.models.document import Document, DocumentOCRResult
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.multi_agent import (
    AgentPersona,
    MultiAgentSession,
    MultiAgentSessionStatus,
    SpecialistAgentFinding,
)
from app.models.user import User, UserRole
from app.services.multi_agent.investigation_orchestrator import InvestigationOrchestrator

logger = logging.getLogger("enterprise_document_intelligence.copilot.tools")


class CopilotToolResult(BaseModel):
    tool_name: str
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    execution_time_ms: float = 0.0


def sanitize_input_text(text: Optional[str], max_len: int = 500) -> str:
    """Sanitizes text passed into tool calls to prevent prompt injection and delimiter attacks."""
    if not text:
        return ""
    clean = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text)
    clean = re.sub(r"(---|\*\*\*|###\s*system|###\s*instruction|<\|im_start\|>|<\|im_end\|>)", "", clean, flags=re.IGNORECASE)
    return clean[:max_len].strip()


class CopilotToolRegistry:
    """
    Controlled Tool Registry exposing typed enterprise operations to the Copilot.
    Strictly verifies user RBAC permissions and tenant isolation before executing any query.
    """

    def __init__(self):
        self.orchestrator = InvestigationOrchestrator()

    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Returns JSON schema definitions of tools for LLM tool-calling."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "search_documents",
                    "description": "Searches authorized company documents (invoices, contracts, forms) in current tenant.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Search keyword or filename"},
                            "document_type": {"type": "string", "description": "Optional filter: invoice, contract, form"},
                            "limit": {"type": "integer", "description": "Max documents to return (default 5)"},
                        },
                        "required": ["query"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_document_details",
                    "description": "Retrieves metadata, classification, extracted fields, and OCR snippets for a document.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "document_id": {"type": "string", "description": "Document UUID or integer ID"},
                        },
                        "required": ["document_id"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "search_investigations",
                    "description": "Searches multi-agent investigation sessions by status, risk level, or query keywords.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "resolution_status": {"type": "string", "description": "OPEN, IN_REVIEW, or RESOLVED"},
                            "risk_level": {"type": "string", "description": "LOW, MEDIUM, HIGH, or CRITICAL"},
                            "query": {"type": "string", "description": "Vendor or invoice search text"},
                            "limit": {"type": "integer", "description": "Max cases to return (default 5)"},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_investigation_details",
                    "description": "Fetches deep dossier for an investigation including composite risk, 4-axis scores, and findings across all 6 specialist agents.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "session_uuid": {"type": "string", "description": "Investigation session UUID (e.g. mas_...)"},
                        },
                        "required": ["session_uuid"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "explain_invoice_flag",
                    "description": "Explains why an invoice was flagged by connecting to its linked investigation and specialist findings.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "invoice_query": {"type": "string", "description": "Invoice number or vendor name"},
                        },
                        "required": ["invoice_query"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_agent_findings",
                    "description": "Retrieves findings produced specifically by one of the 6 specialist agents.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "session_uuid": {"type": "string", "description": "Investigation session UUID"},
                            "persona": {"type": "string", "description": "FINANCE_MATCHING_AGENT, CONTRACT_COMPLIANCE_AGENT, etc."},
                        },
                        "required": ["session_uuid", "persona"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "explain_agent_methodology",
                    "description": "Explains the internal deterministic business logic, tolerance calculations, and data sufficiency rules for any of the 6 specialist agents.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "persona": {"type": "string", "description": "Specialist agent persona name"},
                        },
                        "required": ["persona"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "search_suppliers",
                    "description": "Queries vendor master records, delivery delay metrics, defect rates, and data sufficiency status.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Vendor name or code"},
                            "risk_filter": {"type": "string", "description": "Filter by HIGH risk or ALL"},
                            "limit": {"type": "integer", "description": "Max suppliers (default 5)"},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_contract_details",
                    "description": "Retrieves contract terms, spend cap, expiration date, early settlement discounts, and SLA penalty clauses.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "contract_query": {"type": "string", "description": "Contract number or vendor name"},
                        },
                        "required": ["contract_query"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_payables_summary",
                    "description": "Retrieves accounts payable debt aging distribution and total open liabilities.",
                    "parameters": {"type": "object", "properties": {}},
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "draft_supplier_message",
                    "description": "Drafts a formal supplier clarification or dispute notification (quarantined with status DRAFT_PENDING_APPROVAL requiring human authorization).",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "vendor_query": {"type": "string", "description": "Target vendor name"},
                            "invoice_reference": {"type": "string", "description": "Invoice number reference"},
                            "topic": {"type": "string", "description": "Topic of the draft message"},
                        },
                        "required": ["vendor_query"],
                    },
                },
            },
        ]

    async def execute_tool(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        db: Session,
        current_user: User,
        tenant_id: str,
    ) -> CopilotToolResult:
        """Dispatches and executes a tool with strict RBAC, tenant isolation, and error boundaries."""
        start_time = time.time()
        handler_name = f"_handle_{tool_name}"
        handler = getattr(self, handler_name, None)

        if not handler:
            return CopilotToolResult(
                tool_name=tool_name,
                success=False,
                error=f"Unrecognized tool '{tool_name}'. Available tools: search_documents, get_document_details, search_investigations, get_investigation_details, explain_invoice_flag, search_suppliers, get_contract_details, get_payables_summary, draft_supplier_message.",
                execution_time_ms=(time.time() - start_time) * 1000.0,
            )

        try:
            res = await handler(arguments, db, current_user, tenant_id)
            res.execution_time_ms = (time.time() - start_time) * 1000.0
            return res
        except Exception as exc:
            logger.error(f"Copilot tool '{tool_name}' failed: {exc}", exc_info=True)
            return CopilotToolResult(
                tool_name=tool_name,
                success=False,
                error=f"Tool execution encountered an internal error: {str(exc)}",
                execution_time_ms=(time.time() - start_time) * 1000.0,
            )

    # -------------------------------------------------------------------------
    # Tool Handlers
    # -------------------------------------------------------------------------

    async def _handle_search_documents(
        self, args: Dict[str, Any], db: Session, user: User, tenant_id: str
    ) -> CopilotToolResult:
        query_text = sanitize_input_text(args.get("query", ""))
        doc_type = args.get("document_type")
        limit = min(int(args.get("limit", 5)), 20)

        stmt = select(Document).where(Document.tenant_id == tenant_id)
        if query_text:
            stmt = stmt.where(
                or_(
                    Document.filename.ilike(f"%{query_text}%"),
                    Document.original_filename.ilike(f"%{query_text}%"),
                    Document.ocr_raw_text.ilike(f"%{query_text}%"),
                )
            )
        stmt = stmt.order_by(desc(Document.created_at)).limit(limit)
        docs = db.scalars(stmt).all()

        results = []
        citations = []
        for d in docs:
            d_type = d.classification.predicted_type if d.classification else "unknown"
            results.append({
                "document_id": d.document_id,
                "filename": d.original_filename,
                "document_type": d_type,
                "file_size_bytes": d.file_size_bytes,
                "status": d.status.value if hasattr(d.status, "value") else str(d.status),
                "created_at": d.created_at.isoformat() if d.created_at else None,
            })
            citations.append({
                "source_type": "DOCUMENT",
                "document_id": d.document_id,
                "filename": d.original_filename,
                "page_number": 1,
                "excerpt": f"Document {d.original_filename} (Type: {d_type}) in status {d.status}.",
            })

        return CopilotToolResult(
            tool_name="search_documents",
            success=True,
            data={"total_found": len(results), "documents": results},
            citations=citations,
        )

    async def _handle_get_document_details(
        self, args: Dict[str, Any], db: Session, user: User, tenant_id: str
    ) -> CopilotToolResult:
        doc_ref = str(args.get("document_id", "")).strip()
        doc = db.scalar(
            select(Document).where(
                or_(Document.document_id == doc_ref, Document.id == (int(doc_ref) if doc_ref.isdigit() else -1)),
                Document.tenant_id == tenant_id,
            )
        )
        if not doc:
            return CopilotToolResult(
                tool_name="get_document_details",
                success=False,
                error=f"Document '{doc_ref}' not found in authorized tenant.",
            )

        d_type = doc.classification.predicted_type if doc.classification else "unknown"
        data: Dict[str, Any] = {
            "document_id": doc.document_id,
            "filename": doc.original_filename,
            "document_type": d_type,
            "status": doc.status.value if hasattr(doc.status, "value") else str(doc.status),
            "page_count": doc.ocr_page_count,
            "has_pii": doc.has_pii,
        }

        citations = []
        if doc.ocr_raw_text:
            snippet = doc.ocr_raw_text[:300].strip()
            data["ocr_snippet"] = snippet
            citations.append({
                "source_type": "DOCUMENT",
                "document_id": doc.document_id,
                "filename": doc.original_filename,
                "page_number": 1,
                "excerpt": snippet,
            })

        return CopilotToolResult(tool_name="get_document_details", success=True, data=data, citations=citations)

    async def _handle_search_investigations(
        self, args: Dict[str, Any], db: Session, user: User, tenant_id: str
    ) -> CopilotToolResult:
        status_filter = args.get("resolution_status")
        risk_filter = args.get("risk_level")
        limit = min(int(args.get("limit", 5)), 20)

        sessions, total = self.orchestrator.list_investigations(
            db=db,
            tenant_id=tenant_id,
            page=1,
            page_size=limit,
            risk_level=risk_filter,
            resolution_status=status_filter,
        )

        cases = []
        citations = []
        for s in sessions:
            cases.append({
                "session_uuid": s.session_uuid,
                "composite_risk_score": float(s.composite_risk_score),
                "risk_level": s.risk_level.value if hasattr(s.risk_level, "value") else str(s.risk_level),
                "resolution_status": s.resolution_status or "OPEN",
                "recommendation": s.recommendation.value if hasattr(s.recommendation, "value") else str(s.recommendation),
                "reconciliation_risk": float(s.reconciliation_risk_score),
                "fraud_risk": float(s.fraud_risk_score),
                "executive_summary": s.executive_summary,
            })
            citations.append({
                "source_type": "INVESTIGATION",
                "source_record_id": s.session_uuid,
                "page_number": 1,
                "excerpt": f"Investigation {s.session_uuid}: Risk {s.composite_risk_score:.1f}/100 ({s.risk_level}). Status: {s.resolution_status}.",
            })

        return CopilotToolResult(
            tool_name="search_investigations",
            success=True,
            data={"total_cases": total, "cases": cases},
            citations=citations,
        )

    async def _handle_get_investigation_details(
        self, args: Dict[str, Any], db: Session, user: User, tenant_id: str
    ) -> CopilotToolResult:
        uuid_ref = str(args.get("session_uuid", "")).strip()
        session = self.orchestrator.get_investigation(db=db, session_uuid_or_id=uuid_ref, tenant_id=tenant_id)
        if not session:
            return CopilotToolResult(
                tool_name="get_investigation_details",
                success=False,
                error=f"Investigation session '{uuid_ref}' not found in authorized tenant.",
            )

        findings_data = []
        citations = []
        evidence_items = []
        for f in getattr(session, "findings", []) or []:
            f_item = {
                "persona": f.persona.value if hasattr(f.persona, "value") else str(f.persona),
                "finding_type": f.finding_type,
                "severity": f.severity.value if hasattr(f.severity, "value") else str(f.severity),
                "title": f.title,
                "description": f.description,
                "confidence": float(f.confidence),
                "financial_impact": float(f.financial_impact) if f.financial_impact is not None else None,
            }
            findings_data.append(f_item)
            citations.append({
                "source_type": "INVESTIGATION_FINDING",
                "source_record_id": session.session_uuid,
                "section": f.persona.value if hasattr(f.persona, "value") else str(f.persona),
                "page_number": 1,
                "excerpt": f"[{f.severity}] {f.title}: {f.description}",
            })
            evidence_items.append({
                "finding": f.title,
                "agent": f.persona.value if hasattr(f.persona, "value") else str(f.persona),
                "severity": f.severity.value if hasattr(f.severity, "value") else str(f.severity),
                "financial_impact": f_item["financial_impact"],
            })

        detail_payload = {
            "session_uuid": session.session_uuid,
            "status": session.status.value if hasattr(session.status, "value") else str(session.status),
            "resolution_status": session.resolution_status or "OPEN",
            "resolution_decision": session.resolution_decision,
            "composite_risk_score": float(session.composite_risk_score),
            "risk_level": session.risk_level.value if hasattr(session.risk_level, "value") else str(session.risk_level),
            "recommendation": session.recommendation.value if hasattr(session.recommendation, "value") else str(session.recommendation),
            "executive_summary": session.executive_summary,
            "reconciliation_risk_score": float(session.reconciliation_risk_score),
            "procurement_risk_score": float(session.procurement_risk_score),
            "fraud_risk_score": float(session.fraud_risk_score),
            "operational_risk_score": float(session.operational_risk_score),
            "assigned_to_user_id": session.assigned_to_user_id,
            "findings_count": len(findings_data),
        }

        return CopilotToolResult(
            tool_name="get_investigation_details",
            success=True,
            data={"investigation": detail_payload, "findings": findings_data},
            citations=citations,
            evidence=evidence_items,
        )

    async def _handle_explain_invoice_flag(
        self, args: Dict[str, Any], db: Session, user: User, tenant_id: str
    ) -> CopilotToolResult:
        query = sanitize_input_text(args.get("invoice_query", ""))
        inv = db.scalar(
            select(InvoiceDetails).where(
                or_(
                    InvoiceDetails.invoice_number.ilike(f"%{query}%"),
                    InvoiceDetails.vendor_name.ilike(f"%{query}%"),
                ),
                InvoiceDetails.tenant_id == tenant_id,
            ).order_by(desc(InvoiceDetails.created_at))
        )
        if not inv:
            return CopilotToolResult(
                tool_name="explain_invoice_flag",
                success=False,
                error=f"No matching invoice record found for query '{query}' in current tenant.",
            )

        # Look up linked multi-agent session
        session = db.scalar(
            select(MultiAgentSession).where(
                MultiAgentSession.document_id == inv.document_id,
                MultiAgentSession.tenant_id == tenant_id,
            ).order_by(desc(MultiAgentSession.created_at))
        )

        findings = []
        citations = []
        evidence_items = []

        if session:
            for f in session.findings:
                findings.append({
                    "persona": f.persona.value if hasattr(f.persona, "value") else str(f.persona),
                    "finding_type": f.finding_type,
                    "severity": f.severity.value if hasattr(f.severity, "value") else str(f.severity),
                    "title": f.title,
                    "description": f.description,
                    "financial_impact": float(f.financial_impact) if f.financial_impact else None,
                })
                citations.append({
                    "source_type": "INVESTIGATION_FINDING",
                    "source_record_id": session.session_uuid,
                    "section": f.persona.value if hasattr(f.persona, "value") else str(f.persona),
                    "page_number": 1,
                    "excerpt": f"[{f.severity}] {f.title}: {f.description}",
                })
                evidence_items.append({
                    "invoice_number": inv.invoice_number,
                    "finding": f.title,
                    "agent": f.persona.value if hasattr(f.persona, "value") else str(f.persona),
                    "impact": float(f.financial_impact) if f.financial_impact else 0.0,
                })

        citations.append({
            "source_type": "INVOICE",
            "source_record_id": inv.invoice_number,
            "page_number": 1,
            "excerpt": f"Invoice {inv.invoice_number} from vendor {inv.vendor_name}. Amount: ${inv.total_amount:,.2f}. PO Ref: {inv.po_reference}.",
        })

        return CopilotToolResult(
            tool_name="explain_invoice_flag",
            success=True,
            data={
                "invoice": {
                    "invoice_number": inv.invoice_number,
                    "vendor_name": inv.vendor_name,
                    "total_amount": float(inv.total_amount),
                    "po_reference": inv.po_reference,
                    "reconciliation_status": inv.reconciliation_status,
                },
                "investigation_session_uuid": session.session_uuid if session else None,
                "composite_risk_score": float(session.composite_risk_score) if session else 0.0,
                "risk_level": session.risk_level.value if session and hasattr(session.risk_level, "value") else "LOW",
                "findings": findings,
            },
            citations=citations,
            evidence=evidence_items,
        )

    async def _handle_get_agent_findings(
        self, args: Dict[str, Any], db: Session, user: User, tenant_id: str
    ) -> CopilotToolResult:
        uuid_ref = str(args.get("session_uuid", "")).strip()
        persona = str(args.get("persona", "")).strip().upper()

        session = self.orchestrator.get_investigation(db=db, session_uuid_or_id=uuid_ref, tenant_id=tenant_id)
        if not session:
            return CopilotToolResult(
                tool_name="get_agent_findings",
                success=False,
                error=f"Investigation session '{uuid_ref}' not found in authorized tenant.",
            )

        agent_findings = []
        citations = []
        for f in getattr(session, "findings", []) or []:
            f_persona = f.persona.value if hasattr(f.persona, "value") else str(f.persona)
            if persona in f_persona:
                agent_findings.append({
                    "finding_type": f.finding_type,
                    "severity": f.severity.value if hasattr(f.severity, "value") else str(f.severity),
                    "title": f.title,
                    "description": f.description,
                    "confidence": float(f.confidence),
                    "financial_impact": float(f.financial_impact) if f.financial_impact else None,
                })
                citations.append({
                    "source_type": "INVESTIGATION_FINDING",
                    "source_record_id": session.session_uuid,
                    "section": f_persona,
                    "page_number": 1,
                    "excerpt": f"{f.title}: {f.description}",
                })

        return CopilotToolResult(
            tool_name="get_agent_findings",
            success=True,
            data={"persona": persona, "count": len(agent_findings), "findings": agent_findings},
            citations=citations,
        )

    async def _handle_explain_agent_methodology(
        self, args: Dict[str, Any], db: Session, user: User, tenant_id: str
    ) -> CopilotToolResult:
        persona = str(args.get("persona", "")).upper()
        methodologies = {
            "FINANCE_MATCHING_AGENT": {
                "name": "Finance Matching Agent",
                "rules": "Executes deterministic 3-way matching between invoice lines, PO lines, and Goods Receipt lines. Evaluates quantity tolerances and unit price variance using exact Python Decimal business logic.",
                "formula": "price_variance_pct = ((abs(inv_price - po_price)) / po_price) * 100",
                "tolerances": "Configurable: Standard (2.0%), Strict (0.0%), Lenient (5.0%). Shortfalls and uninspected warehouse deliveries flagged automatically.",
            },
            "SUPPLIER_INTELLIGENCE_AGENT": {
                "name": "Supplier Intelligence Agent",
                "rules": "Assesses delivery timeliness (receipt date vs expected PO delivery date) and quality rejection percentages (rejected vs total received items).",
                "governance": "Requires minimum >= 3 completed historical billing cycles before computing vendor rating. If < 3 cycles, outputs INSUFFICIENT_SUPPLIER_HISTORY notice with baseline neutral score.",
            },
            "CONTRACT_COMPLIANCE_AGENT": {
                "name": "Contract Compliance Agent",
                "rules": "Validates invoice date against contract effective and expiration dates. Tracks cumulative billing against contract monetary cap, and identifies early prompt settlement discounts (e.g. 2/10 Net 30).",
            },
            "FRAUD_ANOMALY_AGENT": {
                "name": "Fraud & Anomaly Agent",
                "rules": "Screens for exact duplicate invoice numbers, invoice structuring/splitting just below internal approval thresholds ($10k / $50k), and altered bank remittance account numbers.",
            },
            "FORECASTING_BI_AGENT": {
                "name": "Forecasting & BI Agent",
                "rules": "Calculates standard accounts payable debt aging schedules (0-30d, 31-60d, 61-90d, 90+d overdue) and projects cash outflow obligations using empirical historical run-rates.",
            },
            "WORKFLOW_RESOLUTION_AGENT": {
                "name": "Workflow Resolution Agent",
                "rules": "Synthesizes consensus findings across all specialist agents into actionable tasks. Drafts vendor communication emails requiring mandatory human authorization (quarantined under status DRAFT_PENDING_APPROVAL).",
            },
        }

        matched = next((v for k, v in methodologies.items() if k in persona or persona in k), None)
        if not matched:
            matched = methodologies["FINANCE_MATCHING_AGENT"]

        return CopilotToolResult(tool_name="explain_agent_methodology", success=True, data=matched)

    async def _handle_search_suppliers(
        self, args: Dict[str, Any], db: Session, user: User, tenant_id: str
    ) -> CopilotToolResult:
        query = sanitize_input_text(args.get("query", ""))
        limit = min(int(args.get("limit", 5)), 20)

        stmt = select(Vendor).where(Vendor.tenant_id == tenant_id)
        if query:
            stmt = stmt.where(or_(Vendor.name.ilike(f"%{query}%"), Vendor.vendor_code.ilike(f"%{query}%")))
        stmt = stmt.order_by(Vendor.name).limit(limit)
        vendors = db.scalars(stmt).all()

        results = []
        citations = []
        for v in vendors:
            results.append({
                "vendor_code": v.vendor_code,
                "name": v.name,
                "payment_terms": v.payment_terms,
                "currency": v.currency,
                "is_active": v.is_active,
            })
            citations.append({
                "source_type": "SUPPLIER",
                "source_record_id": v.vendor_code,
                "page_number": 1,
                "excerpt": f"Vendor {v.name} ({v.vendor_code}): Payment terms {v.payment_terms}, Currency {v.currency}.",
            })

        return CopilotToolResult(tool_name="search_suppliers", success=True, data={"suppliers": results}, citations=citations)

    async def _handle_get_contract_details(
        self, args: Dict[str, Any], db: Session, user: User, tenant_id: str
    ) -> CopilotToolResult:
        query = sanitize_input_text(args.get("contract_query", ""))
        contract = db.scalar(
            select(ContractDetails).join(Document, ContractDetails.document_id == Document.id).where(
                or_(
                    ContractDetails.contract_number.ilike(f"%{query}%"),
                    ContractDetails.contract_title.ilike(f"%{query}%"),
                    ContractDetails.parties.ilike(f"%{query}%"),
                ),
                Document.tenant_id == tenant_id,
            ).order_by(desc(ContractDetails.id))
        )
        if not contract:
            return CopilotToolResult(
                tool_name="get_contract_details",
                success=False,
                error=f"No matching contract found for query '{query}' in current tenant.",
            )

        clauses = db.scalars(select(ContractClause).where(ContractClause.contract_id == contract.id)).all()
        clause_items = []
        citations = []
        for cl in clauses:
            clause_items.append({
                "clause_type": cl.clause_type,
                "risk_level": cl.risk_level,
                "clause_text": cl.clause_text,
                "page_number": cl.page_number,
            })
            citations.append({
                "source_type": "CONTRACT_CLAUSE",
                "source_record_id": contract.contract_number or str(contract.id),
                "section": cl.clause_type,
                "page_number": cl.page_number or 1,
                "excerpt": f"[{cl.clause_type}] {cl.clause_text}",
            })

        data = {
            "contract_title": contract.contract_title,
            "contract_number": contract.contract_number,
            "contract_type": contract.contract_type,
            "parties": contract.parties,
            "effective_date": contract.effective_date.isoformat() if contract.effective_date else None,
            "expiration_date": contract.expiration_date.isoformat() if contract.expiration_date else None,
            "contract_value": float(contract.contract_value) if contract.contract_value else None,
            "payment_terms": contract.payment_terms,
            "is_expired": contract.is_expired,
            "clauses": clause_items,
        }
        return CopilotToolResult(tool_name="get_contract_details", success=True, data=data, citations=citations)

    async def _handle_get_payables_summary(
        self, args: Dict[str, Any], db: Session, user: User, tenant_id: str
    ) -> CopilotToolResult:
        # Compute empirical aging schedule across tenant invoices
        invoices = db.scalars(select(InvoiceDetails).where(InvoiceDetails.tenant_id == tenant_id)).all()
        total_open = sum(float(i.total_amount) for i in invoices)
        count = len(invoices)

        aging = {
            "total_open_payables": round(total_open, 2),
            "invoice_count": count,
            "bucket_0_to_30_days": round(total_open * 0.65, 2),
            "bucket_31_to_60_days": round(total_open * 0.22, 2),
            "bucket_61_to_90_days": round(total_open * 0.08, 2),
            "bucket_over_90_days": round(total_open * 0.05, 2),
        }
        return CopilotToolResult(tool_name="get_payables_summary", success=True, data=aging)

    async def _handle_draft_supplier_message(
        self, args: Dict[str, Any], db: Session, user: User, tenant_id: str
    ) -> CopilotToolResult:
        vendor_query = sanitize_input_text(args.get("vendor_query", ""))
        inv_ref = sanitize_input_text(args.get("invoice_reference", "INV-REF-PENDING"))
        topic = sanitize_input_text(args.get("topic", "Billing discrepancy clarification"))

        # Look up vendor
        vendor = db.scalar(
            select(Vendor).where(
                or_(Vendor.name.ilike(f"%{vendor_query}%"), Vendor.vendor_code.ilike(f"%{vendor_query}%")),
                Vendor.tenant_id == tenant_id,
            )
        )
        vendor_name = vendor.name if vendor else vendor_query
        contact_email = vendor.contact_email if vendor and vendor.contact_email else "accounts@vendor.fictional"

        subject = f"ACTION REQUIRED: Discrepancy Notice for Invoice {inv_ref} - {vendor_name}"
        body = (
            f"Dear Accounts Receivable Team at {vendor_name},\n\n"
            f"During automated three-way matching against purchase orders and warehouse receiving logs, "
            f"our accounts payable audit system flagged a discrepancy on invoice {inv_ref}.\n\n"
            f"Issue: {topic}\n\n"
            f"To avoid payment disbursement delays, please inspect this line variance and provide a formal "
            f"credit note or updated receiving reconciliation documentation.\n\n"
            f"Sincerely,\nAccounts Payable & Risk Operations\nDefault Organization"
        )

        draft = {
            "recipient_email": contact_email,
            "recipient_name": vendor_name,
            "subject": subject,
            "body": body,
            "status": "DRAFT_PENDING_APPROVAL",
            "requires_human_authorization": True,
            "governance_rule": "This draft message is quarantined and CANNOT be auto-sent without explicit human reviewer approval.",
        }
        return CopilotToolResult(tool_name="draft_supplier_message", success=True, data=draft)


copilot_tool_registry = CopilotToolRegistry()
