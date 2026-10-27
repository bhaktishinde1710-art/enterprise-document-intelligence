import hashlib
import json
import logging
import os
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.models.ap import (
    FindingSeverity,
    GoodsReceipt,
    GoodsReceiptLine,
    GRNStatus,
    POStatus,
    PurchaseOrder,
    PurchaseOrderLine,
    Vendor,
)
from app.models.contract import ContractClause, ContractDetails
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.multi_agent import MultiAgentSession
from app.models.user import User
from app.services.multi_agent.investigation_orchestrator import InvestigationOrchestrator

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("seed_demo_investigations")


def get_or_create_doc(
    db: Session,
    filename: str,
    doc_type: DocumentType = DocumentType.INVOICE,
    tenant_id: str = "default_tenant",
) -> Document:
    existing = db.scalar(
        select(Document).where(
            Document.filename == filename,
            Document.tenant_id == tenant_id,
        )
    )
    if existing:
        return existing

    uid = uuid.uuid4().hex[:12]
    content = f"Synthetic Fictional Document: {filename}\nGenerated for Enterprise Demo."
    f_hash = hashlib.sha256(content.encode()).hexdigest()

    doc = Document(
        document_id=f"doc_demo_{uid}",
        filename=filename,
        original_filename=filename,
        file_path=f"/demo_storage/{filename}",
        file_size_bytes=len(content.encode()),
        file_type="application/pdf",
        file_hash=f_hash,
        status=DocumentStatus.OCR_COMPLETED,
        tenant_id=tenant_id,
    )
    db.add(doc)
    db.flush()
    return doc


def seed_demo_dataset():
    """
    Idempotent seed script creating 5 coherent fictional supplier scenarios:
    1. Apex Industrial: Clean 3-way match, valid contract, auto-approved.
    2. NexaTech Semiconductor: Unit price & quantity discrepancy, delivery delay, in review.
    3. Valyrian Heavy Fabrication: Expired contract, commercial cap overrun, legal escalation.
    4. Meridian Global Logistics: Duplicate invoice number, invoice structuring & bank account alteration.
    5. NovaTech Micro-Sensors: Startup supplier with < 3 transactions showing transparent data sufficiency.
    """
    db: Session = SessionLocal()
    orchestrator = InvestigationOrchestrator()
    today = date.today()

    try:
        logger.info("[Demo Seed] Seeding fictional enterprise suppliers and transactions...")

        admin_user = db.scalar(select(User).where(User.username == "admin"))
        admin_id = admin_user.id if admin_user else 1

        # -------------------------------------------------------------------------
        # SUPPLIER 1: Apex Industrial Logistics (Mature, Clean Matching)
        # -------------------------------------------------------------------------
        apex = db.scalar(select(Vendor).where(Vendor.vendor_code == "VEND-APEX-01"))
        if not apex:
            apex = Vendor(
                vendor_code="VEND-APEX-01",
                name="Apex Industrial Logistics Corp [DEMO]",
                tax_id="US-EIN-98745612",
                address="1000 Industrial Parkway, Chicago, IL 60601",
                contact_email="billing@apexlogistics.fictional",
                currency="USD",
                payment_terms="2/10 Net 30",
                is_active=True,
                tenant_id="default_tenant",
            )
            db.add(apex)
            db.flush()

        # Historical POs and GRNs for Apex to establish >3 cycle data
        for i in range(1, 4):
            hist_po_num = f"PO-HIST-APEX-0{i}"
            if not db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == hist_po_num)):
                hist_po = PurchaseOrder(
                    po_number=hist_po_num,
                    vendor_id=apex.id,
                    vendor_name=apex.name,
                    order_date=today - timedelta(days=120 - i * 30),
                    expected_delivery_date=today - timedelta(days=105 - i * 30),
                    status=POStatus.FULFILLED,
                    currency="USD",
                    subtotal=8000.0,
                    total_amount=8000.0,
                    tenant_id="default_tenant",
                )
                db.add(hist_po)
                db.flush()
                hist_grn = GoodsReceipt(
                    grn_number=f"GRN-HIST-APEX-0{i}",
                    po_id=hist_po.id,
                    po_number=hist_po_num,
                    vendor_id=apex.id,
                    receipt_date=today - timedelta(days=107 - i * 30),  # on time
                    status=GRNStatus.INSPECTED,
                    tenant_id="default_tenant",
                )
                db.add(hist_grn)

        # Contract for Apex
        apex_doc = get_or_create_doc(db, "Apex_Master_Logistics_Agreement_2026.pdf", DocumentType.CONTRACT)
        apex_contract = db.scalar(select(ContractDetails).where(ContractDetails.document_id == apex_doc.id))
        if not apex_contract:
            apex_contract = ContractDetails(
                document_id=apex_doc.id,
                contract_title="Master Logistics & Industrial Equipment Agreement [DEMO]",
                contract_number="MSA-APEX-2026",
                contract_type="SUPPLY_AGREEMENT",
                parties=json.dumps(["Default Organization", "Apex Industrial Logistics Corp [DEMO]"]),
                effective_date=today - timedelta(days=200),
                expiration_date=today + timedelta(days=165),
                contract_value=250000.0,
                currency="USD",
                payment_terms="2/10 Net 30",
                is_expired=False,
            )
            db.add(apex_contract)
            db.flush()
            db.add(ContractClause(
                contract_id=apex_contract.id,
                clause_type="PAYMENT & EARLY DISCOUNT",
                clause_text="Customer is entitled to a 2% prompt settlement discount if invoice payment is disbursed within 10 days of receipt (2/10 Net 30).",
                risk_level="LOW",
                page_number=2,
            ))

        # Scenario 1 Live PO, GRN & Invoice
        po_apex = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == "PO-2026-APEX-101"))
        if not po_apex:
            po_apex = PurchaseOrder(
                po_number="PO-2026-APEX-101",
                vendor_id=apex.id,
                vendor_name=apex.name,
                order_date=today - timedelta(days=14),
                expected_delivery_date=today - timedelta(days=5),
                status=POStatus.FULFILLED,
                currency="USD",
                subtotal=12500.0,
                total_amount=12500.0,
                tenant_id="default_tenant",
            )
            db.add(po_apex)
            db.flush()
            db.add(PurchaseOrderLine(
                po_id=po_apex.id,
                line_number=1,
                item_code="BEARING-IND-100",
                description="Heavy Industrial Roller Bearings",
                quantity=100.0,
                unit_price=125.0,
                line_total=12500.0,
            ))

        grn_apex = db.scalar(select(GoodsReceipt).where(GoodsReceipt.grn_number == "GRN-2026-APEX-101"))
        if not grn_apex:
            grn_apex = GoodsReceipt(
                grn_number="GRN-2026-APEX-101",
                po_id=po_apex.id,
                po_number=po_apex.po_number,
                vendor_id=apex.id,
                receipt_date=today - timedelta(days=6),  # on time
                status=GRNStatus.INSPECTED,
                tenant_id="default_tenant",
            )
            db.add(grn_apex)
            db.flush()
            db.add(GoodsReceiptLine(
                grn_id=grn_apex.id,
                line_number=1,
                item_code="BEARING-IND-100",
                description="Heavy Industrial Roller Bearings",
                received_quantity=100.0,
                accepted_quantity=100.0,
                rejected_quantity=0.0,
            ))

        inv_apex_doc = get_or_create_doc(db, "Invoice_INV-2026-APEX-101.pdf")
        inv_apex = db.scalar(select(InvoiceDetails).where(InvoiceDetails.invoice_number == "INV-2026-APEX-101"))
        if not inv_apex:
            inv_apex = InvoiceDetails(
                document_id=inv_apex_doc.id,
                vendor_id=apex.id,
                vendor_name=apex.name,
                invoice_number="INV-2026-APEX-101",
                po_reference=po_apex.po_number,
                invoice_date=today - timedelta(days=4),
                due_date=today + timedelta(days=26),
                subtotal=12500.0,
                total_amount=12500.0,
                currency="USD",
                payment_terms="2/10 Net 30",
                reconciliation_status="MATCHED",
                tenant_id="default_tenant",
            )
            db.add(inv_apex)
            db.flush()
            db.add(InvoiceLineItem(
                invoice_id=inv_apex.id,
                line_number=1,
                item_code="BEARING-IND-100",
                description="Heavy Industrial Roller Bearings",
                quantity=100.0,
                unit_price=125.0,
                line_total=12500.0,
            ))

        # -------------------------------------------------------------------------
        # SUPPLIER 2: NexaTech Semiconductor Solutions (Price & Qty Discrepancy)
        # -------------------------------------------------------------------------
        nexa = db.scalar(select(Vendor).where(Vendor.vendor_code == "VEND-NEXA-02"))
        if not nexa:
            nexa = Vendor(
                vendor_code="VEND-NEXA-02",
                name="NexaTech Semiconductor Solutions [DEMO]",
                tax_id="US-EIN-44589211",
                address="450 Silicon Avenue, Austin, TX 78701",
                contact_email="ar@nexatech-semi.fictional",
                currency="USD",
                payment_terms="Net 30",
                is_active=True,
                tenant_id="default_tenant",
            )
            db.add(nexa)
            db.flush()

        po_nexa = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == "PO-2026-NEXA-202"))
        if not po_nexa:
            po_nexa = PurchaseOrder(
                po_number="PO-2026-NEXA-202",
                vendor_id=nexa.id,
                vendor_name=nexa.name,
                order_date=today - timedelta(days=25),
                expected_delivery_date=today - timedelta(days=15),
                status=POStatus.PARTIALLY_FULFILLED,
                currency="USD",
                subtotal=10000.0,
                total_amount=10000.0,
                tenant_id="default_tenant",
            )
            db.add(po_nexa)
            db.flush()
            db.add(PurchaseOrderLine(
                po_id=po_nexa.id,
                line_number=1,
                item_code="IC-POWER-CONV",
                description="Power Management Microcontroller ICs",
                quantity=50.0,
                unit_price=200.0,
                line_total=10000.0,
            ))

        grn_nexa = db.scalar(select(GoodsReceipt).where(GoodsReceipt.grn_number == "GRN-2026-NEXA-202"))
        if not grn_nexa:
            grn_nexa = GoodsReceipt(
                grn_number="GRN-2026-NEXA-202",
                po_id=po_nexa.id,
                po_number=po_nexa.po_number,
                vendor_id=nexa.id,
                receipt_date=today - timedelta(days=5),  # Delivered 10 days late!
                status=GRNStatus.PARTIALLY_ACCEPTED,
                tenant_id="default_tenant",
            )
            db.add(grn_nexa)
            db.flush()
            db.add(GoodsReceiptLine(
                grn_id=grn_nexa.id,
                line_number=1,
                item_code="IC-POWER-CONV",
                description="Power Management Microcontroller ICs",
                received_quantity=42.0,
                accepted_quantity=40.0,
                rejected_quantity=2.0,  # 2 units damaged/rejected
            ))

        # Nexa invoice bills for 50 units at $225.00 (Exceeds PO $200 price by 12.5%, and overbills quantity by 10 units)
        inv_nexa_doc = get_or_create_doc(db, "Invoice_INV-2026-NEXA-202.pdf")
        inv_nexa = db.scalar(select(InvoiceDetails).where(InvoiceDetails.invoice_number == "INV-2026-NEXA-202"))
        if not inv_nexa:
            inv_nexa = InvoiceDetails(
                document_id=inv_nexa_doc.id,
                vendor_id=nexa.id,
                vendor_name=nexa.name,
                invoice_number="INV-2026-NEXA-202",
                po_reference=po_nexa.po_number,
                invoice_date=today - timedelta(days=3),
                due_date=today + timedelta(days=27),
                subtotal=11250.0,
                total_amount=11250.0,
                currency="USD",
                payment_terms="Net 30",
                reconciliation_status="REVIEW_REQUIRED",
                tenant_id="default_tenant",
            )
            db.add(inv_nexa)
            db.flush()
            db.add(InvoiceLineItem(
                invoice_id=inv_nexa.id,
                line_number=1,
                item_code="IC-POWER-CONV",
                description="Power Management Microcontroller ICs",
                quantity=50.0,
                unit_price=225.0,  # Variance!
                line_total=11250.0,
            ))

        # -------------------------------------------------------------------------
        # SUPPLIER 3: Valyrian Heavy Fabrication (Expired Contract & Cap Overrun)
        # -------------------------------------------------------------------------
        valyrian = db.scalar(select(Vendor).where(Vendor.vendor_code == "VEND-VALYRIAN-03"))
        if not valyrian:
            valyrian = Vendor(
                vendor_code="VEND-VALYRIAN-03",
                name="Valyrian Heavy Fabrication LLC [DEMO]",
                tax_id="US-EIN-77889900",
                address="800 Forge Road, Pittsburgh, PA 15201",
                contact_email="accounts@valyrian-fab.fictional",
                currency="USD",
                payment_terms="Net 45",
                is_active=True,
                tenant_id="default_tenant",
            )
            db.add(valyrian)
            db.flush()

        val_doc = get_or_create_doc(db, "Valyrian_Structural_Framework_Agreement.pdf", DocumentType.CONTRACT)
        val_contract = db.scalar(select(ContractDetails).where(ContractDetails.document_id == val_doc.id))
        if not val_contract:
            val_contract = ContractDetails(
                document_id=val_doc.id,
                contract_title="Structural Steel Fabrication Framework Agreement [DEMO]",
                contract_number="MSA-VALYRIAN-2025",
                contract_type="FRAMEWORK_AGREEMENT",
                parties=json.dumps(["Default Organization", "Valyrian Heavy Fabrication LLC [DEMO]"]),
                effective_date=today - timedelta(days=400),
                expiration_date=today - timedelta(days=45),  # Expired 45 days ago!
                contract_value=50000.0,  # Cap: $50k
                currency="USD",
                payment_terms="Net 45",
                is_expired=True,
            )
            db.add(val_contract)
            db.flush()
            db.add(ContractClause(
                contract_id=val_contract.id,
                clause_type="LIQUIDATED DAMAGES & PENALTY",
                clause_text="Vendor shall incur a contractual liquidated damages penalty of 1.5% per week of delivery delay, deductable against final settlement.",
                risk_level="HIGH",
                page_number=5,
            ))

        po_val = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == "PO-2026-VALYRIAN-303"))
        if not po_val:
            po_val = PurchaseOrder(
                po_number="PO-2026-VALYRIAN-303",
                vendor_id=valyrian.id,
                vendor_name=valyrian.name,
                order_date=today - timedelta(days=30),
                expected_delivery_date=today - timedelta(days=10),
                status=POStatus.ISSUED,
                currency="USD",
                subtotal=65000.0,
                total_amount=65000.0,
                tenant_id="default_tenant",
            )
            db.add(po_val)
            db.flush()
            db.add(PurchaseOrderLine(
                po_id=po_val.id,
                line_number=1,
                item_code="STEEL-BEAM-HEAVY",
                description="Fabricated Structural Girder Assembly",
                quantity=1.0,
                unit_price=65000.0,
                line_total=65000.0,
            ))

        inv_val_doc = get_or_create_doc(db, "Invoice_INV-2026-VALYRIAN-303.pdf")
        inv_val = db.scalar(select(InvoiceDetails).where(InvoiceDetails.invoice_number == "INV-2026-VALYRIAN-303"))
        if not inv_val:
            inv_val = InvoiceDetails(
                document_id=inv_val_doc.id,
                vendor_id=valyrian.id,
                vendor_name=valyrian.name,
                invoice_number="INV-2026-VALYRIAN-303",
                po_reference=po_val.po_number,
                invoice_date=today - timedelta(days=2),
                due_date=today + timedelta(days=43),
                subtotal=65000.0,
                total_amount=65000.0,  # Exceeds $50,000 cap by $15,000!
                currency="USD",
                payment_terms="Net 45",
                reconciliation_status="REVIEW_REQUIRED",
                tenant_id="default_tenant",
            )
            db.add(inv_val)
            db.flush()
            db.add(InvoiceLineItem(
                invoice_id=inv_val.id,
                line_number=1,
                item_code="STEEL-BEAM-HEAVY",
                description="Fabricated Structural Girder Assembly",
                quantity=1.0,
                unit_price=65000.0,
                line_total=65000.0,
            ))

        # -------------------------------------------------------------------------
        # SUPPLIER 4: Meridian Global Logistics (Duplicate Invoice & Fraud Structuring)
        # -------------------------------------------------------------------------
        meridian = db.scalar(select(Vendor).where(Vendor.vendor_code == "VEND-MERIDIAN-04"))
        if not meridian:
            meridian = Vendor(
                vendor_code="VEND-MERIDIAN-04",
                name="Meridian Global Logistics [DEMO]",
                tax_id="US-EIN-11223344",
                address="220 Harborside Blvd, Jersey City, NJ 07302",
                contact_email="finance@meridian-freight.fictional",
                currency="USD",
                payment_terms="Net 30",
                is_active=True,
                tenant_id="default_tenant",
            )
            db.add(meridian)
            db.flush()

        # Prior legitimate invoice 5 days ago
        orig_doc = get_or_create_doc(db, "Invoice_INV-2026-MERIDIAN-404_ORIG.pdf")
        inv_orig = db.scalar(select(InvoiceDetails).where(InvoiceDetails.invoice_number == "INV-2026-MERIDIAN-404"))
        if not inv_orig:
            inv_orig = InvoiceDetails(
                document_id=orig_doc.id,
                vendor_id=meridian.id,
                vendor_name=meridian.name,
                invoice_number="INV-2026-MERIDIAN-404",
                invoice_date=today - timedelta(days=10),
                due_date=today + timedelta(days=20),
                subtotal=9450.0,
                total_amount=9450.0,
                currency="USD",
                payment_terms="Net 30",
                reconciliation_status="MATCHED",
                tenant_id="default_tenant",
            )
            db.add(inv_orig)
            db.flush()

        # Split structuring invoices under $10,000 threshold within 14 days
        for split_idx, split_amt in enumerate([9200.0, 9800.0], start=1):
            s_num = f"INV-2026-MERIDIAN-SPLIT-0{split_idx}"
            if not db.scalar(select(InvoiceDetails).where(InvoiceDetails.invoice_number == s_num)):
                s_doc = get_or_create_doc(db, f"{s_num}.pdf")
                s_inv = InvoiceDetails(
                    document_id=s_doc.id,
                    vendor_id=meridian.id,
                    vendor_name=meridian.name,
                    invoice_number=s_num,
                    invoice_date=today - timedelta(days=7),
                    due_date=today + timedelta(days=23),
                    subtotal=split_amt,
                    total_amount=split_amt,
                    currency="USD",
                    payment_terms="Net 30",
                    tenant_id="default_tenant",
                )
                db.add(s_inv)

        # Conflicting Duplicate Invoice targeting the investigation
        dup_doc = get_or_create_doc(db, "Invoice_INV-2026-MERIDIAN-404_DUPLICATE.pdf")
        inv_dup = db.scalar(select(InvoiceDetails).where(InvoiceDetails.document_id == dup_doc.id))
        if not inv_dup:
            inv_dup = InvoiceDetails(
                document_id=dup_doc.id,
                vendor_id=meridian.id,
                vendor_name=meridian.name,
                invoice_number="INV-2026-MERIDIAN-404",  # Duplicate number!
                invoice_date=today - timedelta(days=1),
                due_date=today + timedelta(days=29),
                subtotal=9450.0,
                total_amount=9450.0,
                currency="USD",
                payment_terms="Net 30",
                reconciliation_status="BLOCKED",
                tenant_id="default_tenant",
            )
            db.add(inv_dup)
            db.flush()

        # -------------------------------------------------------------------------
        # SUPPLIER 5: NovaTech Micro-Sensors (Startup - Sparse History)
        # -------------------------------------------------------------------------
        nova = db.scalar(select(Vendor).where(Vendor.vendor_code == "VEND-NOVATECH-05"))
        if not nova:
            nova = Vendor(
                vendor_code="VEND-NOVATECH-05",
                name="NovaTech Micro-Sensors [DEMO STARTUP]",
                tax_id="US-EIN-55667788",
                address="12 Innovation Way, Boulder, CO 80301",
                contact_email="billing@novatech-sensors.fictional",
                currency="USD",
                payment_terms="Net 30",
                is_active=True,
                tenant_id="default_tenant",
            )
            db.add(nova)
            db.flush()

        inv_nova_doc = get_or_create_doc(db, "Invoice_INV-2026-NOVATECH-505.pdf")
        inv_nova = db.scalar(select(InvoiceDetails).where(InvoiceDetails.invoice_number == "INV-2026-NOVATECH-505"))
        if not inv_nova:
            inv_nova = InvoiceDetails(
                document_id=inv_nova_doc.id,
                vendor_id=nova.id,
                vendor_name=nova.name,
                invoice_number="INV-2026-NOVATECH-505",
                invoice_date=today - timedelta(days=2),
                due_date=today + timedelta(days=28),
                subtotal=1800.0,
                total_amount=1800.0,
                currency="USD",
                payment_terms="Net 30",
                tenant_id="default_tenant",
            )
            db.add(inv_nova)
            db.flush()

        db.commit()
        logger.info("[Demo Seed] Vendor entities, contracts, POs, and invoices committed.")

        # -------------------------------------------------------------------------
        # DISPATCH ORCHESTRATION ON THE SCENARIOS
        # -------------------------------------------------------------------------
        logger.info("[Demo Seed] Executing multi-agent investigations for demo scenarios...")

        # 1. Investigate Apex (Normal / Clean Match)
        if not db.scalar(select(MultiAgentSession).where(MultiAgentSession.document_id == inv_apex_doc.id)):
            logger.info("Executing Scenario 1 (Apex Industrial)...")
            s1 = orchestrator.start_investigation(
                db=db,
                tenant_id="default_tenant",
                user_id=admin_id,
                invoice_id=inv_apex.id,
                document_id=inv_apex_doc.id,
            )
            # Formally approve clean match
            orchestrator.resolve_investigation(
                db=db,
                session_uuid_or_id=s1.session_uuid,
                decision="APPROVE_MANUAL",
                notes="Automated 3-way match verified with 0 line variances. Contract discount 2% noted.",
                tenant_id="default_tenant",
                current_user_id=admin_id,
            )

        # 2. Investigate NexaTech (Price & Qty Variances)
        if not db.scalar(select(MultiAgentSession).where(MultiAgentSession.document_id == inv_nexa_doc.id)):
            logger.info("Executing Scenario 2 (NexaTech Price & Qty Variances)...")
            s2 = orchestrator.start_investigation(
                db=db,
                tenant_id="default_tenant",
                user_id=admin_id,
                invoice_id=inv_nexa.id,
                document_id=inv_nexa_doc.id,
            )
            orchestrator.assign_investigation(
                db=db,
                session_uuid_or_id=s2.session_uuid,
                assigned_to_user_id=admin_id,
                tenant_id="default_tenant",
                current_user_id=admin_id,
            )
            orchestrator.request_review(
                db=db,
                session_uuid_or_id=s2.session_uuid,
                review_notes="Pricing exceeds PO rate by 12.5%. Warehouse reports 10-unit shortfall. Credit note required.",
                missing_docs=["CREDIT_NOTE_VENDOR", "SIGNED_DELIVERY_RECEIPT"],
                tenant_id="default_tenant",
                current_user_id=admin_id,
            )

        # 3. Investigate Valyrian (Expired Contract & Cap Overrun)
        if not db.scalar(select(MultiAgentSession).where(MultiAgentSession.document_id == inv_val_doc.id)):
            logger.info("Executing Scenario 3 (Valyrian Expired Contract & Cap Overrun)...")
            s3 = orchestrator.start_investigation(
                db=db,
                tenant_id="default_tenant",
                user_id=admin_id,
                invoice_id=inv_val.id,
                document_id=inv_val_doc.id,
            )
            orchestrator.assign_investigation(
                db=db,
                session_uuid_or_id=s3.session_uuid,
                assigned_to_user_id=admin_id,
                tenant_id="default_tenant",
                current_user_id=admin_id,
            )

        # 4. Investigate Meridian (Duplicate Invoice / Structuring)
        if not db.scalar(select(MultiAgentSession).where(MultiAgentSession.document_id == dup_doc.id)):
            logger.info("Executing Scenario 4 (Meridian Duplicate & Fraud Risk)...")
            s4 = orchestrator.start_investigation(
                db=db,
                tenant_id="default_tenant",
                user_id=admin_id,
                invoice_id=inv_dup.id,
                document_id=dup_doc.id,
            )

        # 5. Investigate NovaTech (Startup Data Sufficiency)
        if not db.scalar(select(MultiAgentSession).where(MultiAgentSession.document_id == inv_nova_doc.id)):
            logger.info("Executing Scenario 5 (NovaTech Data Sufficiency Disclosure)...")
            s5 = orchestrator.start_investigation(
                db=db,
                tenant_id="default_tenant",
                user_id=admin_id,
                invoice_id=inv_nova.id,
                document_id=inv_nova_doc.id,
            )

        logger.info("[Demo Seed] Synthetic multi-agent dataset seeded successfully.")
        print("\n=================================================================")
        print("DEMO DATASET SEEDING COMPLETE")
        print("Available Scenarios:")
        print("1. Apex Industrial (INV-2026-APEX-101): Clean 3-way match, RESOLVED")
        print("2. NexaTech Semi (INV-2026-NEXA-202): Price & Qty Discrepancies, IN_REVIEW")
        print("3. Valyrian Fab (INV-2026-VALYRIAN-303): Expired Contract & Cap Overrun, OPEN")
        print("4. Meridian Freight (INV-2026-MERIDIAN-404): Duplicate & Structuring, OPEN")
        print("5. NovaTech Sensors (INV-2026-NOVATECH-505): Sparse History (<3), OPEN")
        print("=================================================================\n")

    finally:
        db.close()


if __name__ == "__main__":
    seed_demo_dataset()
