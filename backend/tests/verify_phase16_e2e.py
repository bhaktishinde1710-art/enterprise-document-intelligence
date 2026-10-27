import os
import sys
import json
import uuid
import time
from datetime import datetime, date, timezone, timedelta
from typing import Dict, Any, List

# Ensure backend root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database.session import get_db
from app.database.base_class import Base
from app.models.user import User, UserRole
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.classification import Classification
from app.models.invoice import InvoiceDetails
from app.models.contract import ContractDetails
from app.models.form import FormDetails
from app.models.review import ReviewQueue, ReviewStatus, ReviewCorrection
from app.models.notification import Notification, NotificationType
from app.schemas.notification import DeadlineStatus, DeadlineType as SchemaDeadlineType
from app.services.deadline.service import DeadlineService, parse_date_safely
from app.services.deadline.scheduler import DeadlineScheduler
from app.services.email.backend import MockEmailBackend, email_service
from app.core.security import create_access_token, get_password_hash


def setup_in_memory_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    return TestingSessionLocal(), client


def auth_headers_for(user: User) -> dict:
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


def seed_phase16_corpus(db: Session) -> Dict[str, Any]:
    """
    Seeds a realistic multi-user corporate scenario with invoices, contracts,
    forms, review corrections, and ambiguous dates.
    """
    # 1. Users
    admin = User(
        username="admin_corp",
        email="admin@enterprise.io",
        hashed_password=get_password_hash("AdminPass123!"),
        full_name="Enterprise Admin",
        role=UserRole.ADMIN,
        is_active=True,
    )
    alice = User(
        username="alice_procurement",
        email="alice@enterprise.io",
        hashed_password=get_password_hash("AlicePass123!"),
        full_name="Alice Procurement",
        role=UserRole.EMPLOYEE,
        is_active=True,
    )
    bob = User(
        username="bob_legal",
        email="bob@enterprise.io",
        hashed_password=get_password_hash("BobPass123!"),
        full_name="Bob Legal Ops",
        role=UserRole.EMPLOYEE,
        is_active=True,
    )
    reviewer = User(
        username="reviewer_clara",
        email="clara@enterprise.io",
        hashed_password=get_password_hash("ClaraPass123!"),
        full_name="Clara Reviewer",
        role=UserRole.REVIEWER,
        is_active=True,
    )
    db.add_all([admin, alice, bob, reviewer])
    db.flush()

    today = date.today()
    now = datetime.now(timezone.utc)

    # 2. Documents
    # Invoice 1: Upcoming in 15 days (Alice)
    inv1_doc = Document(
        document_id=f"doc_inv_up_{uuid.uuid4().hex[:6]}",
        uploader_id=alice.id,
        filename="dell_hardware_inv.pdf",
        original_filename="Dell_Hardware_Invoice_2026.pdf",
        file_path="/storage/dell_inv.pdf",
        file_type="application/pdf",
        file_size_bytes=15000,
        file_hash=f"hash_{uuid.uuid4().hex}",
        status=DocumentStatus.PROCESSED,
        ocr_confidence=0.96,
        created_at=now - timedelta(days=5),
    )
    db.add(inv1_doc)
    db.flush()
    inv1_det = InvoiceDetails(
        document_id=inv1_doc.id,
        invoice_number="DELL-INV-8910",
        invoice_date=today - timedelta(days=15),
        due_date=today + timedelta(days=15),  # Upcoming 15 days
        vendor_name="Dell Technologies",
        total_amount=18500.00,
        currency="USD",
    )
    db.add(inv1_det)

    # Invoice 2: Overdue by 4 days (Bob)
    inv2_doc = Document(
        document_id=f"doc_inv_ov_{uuid.uuid4().hex[:6]}",
        uploader_id=bob.id,
        filename="aws_cloud_overdue.pdf",
        original_filename="AWS_Cloud_Hosting_Invoice.pdf",
        file_path="/storage/aws_inv.pdf",
        file_type="application/pdf",
        file_size_bytes=14000,
        file_hash=f"hash_{uuid.uuid4().hex}",
        status=DocumentStatus.PROCESSED,
        ocr_confidence=0.94,
        created_at=now - timedelta(days=35),
    )
    db.add(inv2_doc)
    db.flush()
    inv2_det = InvoiceDetails(
        document_id=inv2_doc.id,
        invoice_number="AWS-INV-4421",
        invoice_date=today - timedelta(days=34),
        due_date=today - timedelta(days=4),  # Overdue 4 days
        vendor_name="Amazon Web Services",
        total_amount=4200.00,
        currency="USD",
        is_overdue=True,
    )
    db.add(inv2_det)

    # Contract 1: Software MSA, Expiring in 30 days, Notice Period 15 days (Bob)
    con1_doc = Document(
        document_id=f"doc_con_msa_{uuid.uuid4().hex[:6]}",
        uploader_id=bob.id,
        filename="salesforce_msa.pdf",
        original_filename="Salesforce_Enterprise_MSA.pdf",
        file_path="/storage/sf_msa.pdf",
        file_type="application/pdf",
        file_size_bytes=45000,
        file_hash=f"hash_{uuid.uuid4().hex}",
        status=DocumentStatus.PROCESSED,
        ocr_confidence=0.93,
        created_at=now - timedelta(days=335),
    )
    db.add(con1_doc)
    db.flush()
    con1_det = ContractDetails(
        document_id=con1_doc.id,
        contract_title="Salesforce Enterprise Master Services Agreement",
        effective_date=today - timedelta(days=335),
        expiration_date=today + timedelta(days=30),  # Expiring in 30 days
        renewal_date=today + timedelta(days=20),     # Renewal in 20 days
        notice_period="15 days prior to expiration",
        notice_period_days=15,                       # Notice date: today + 15 days
        contract_value=120000.00,
        currency="USD",
        parties=json.dumps(["Enterprise Corp", "Salesforce Inc"]),
    )
    db.add(con1_det)

    # Form 1: Compliance Filing Due in 7 days (Alice)
    form1_doc = Document(
        document_id=f"doc_form_sec_{uuid.uuid4().hex[:6]}",
        uploader_id=alice.id,
        filename="sec_form_10q.pdf",
        original_filename="SEC_Quarterly_10Q_Filing.pdf",
        file_path="/storage/sec_10q.pdf",
        file_type="application/pdf",
        file_size_bytes=22000,
        file_hash=f"hash_{uuid.uuid4().hex}",
        status=DocumentStatus.PROCESSED,
        ocr_confidence=0.91,
        created_at=now - timedelta(days=12),
    )
    db.add(form1_doc)
    db.flush()
    form1_det = FormDetails(
        document_id=form1_doc.id,
        form_name="SEC Form 10-Q Quarterly Report",
        form_type="Regulatory Compliance",
        organization_name="Securities and Exchange Commission",
        submission_deadline=today + timedelta(days=7),  # Due in 7 days
    )
    db.add(form1_det)

    # Form 2: Draft Grant Application without submission deadline -> UNCERTAIN (Alice)
    form2_doc = Document(
        document_id=f"doc_form_unc_{uuid.uuid4().hex[:6]}",
        uploader_id=alice.id,
        filename="darpa_grant_draft.pdf",
        original_filename="DARPA_Research_Grant_Draft.pdf",
        file_path="/storage/darpa_grant.pdf",
        file_type="application/pdf",
        file_size_bytes=18000,
        file_hash=f"hash_{uuid.uuid4().hex}",
        status=DocumentStatus.PROCESSING,
        ocr_confidence=0.88,
        created_at=now - timedelta(days=2),
    )
    db.add(form2_doc)
    db.flush()
    form2_det = FormDetails(
        document_id=form2_doc.id,
        form_name="DARPA AI Grant Application",
        form_type="Grant",
        submission_deadline=None,  # Missing date -> UNCERTAIN
    )
    db.add(form2_det)

    # Document 6: Invoice with bad OCR extracted due date, later corrected by reviewer (Bob)
    inv3_doc = Document(
        document_id=f"doc_inv_corr_{uuid.uuid4().hex[:6]}",
        uploader_id=bob.id,
        filename="cisco_hardware_inv.pdf",
        original_filename="Cisco_Switches_Invoice.pdf",
        file_path="/storage/cisco_inv.pdf",
        file_type="application/pdf",
        file_size_bytes=11000,
        file_hash=f"hash_{uuid.uuid4().hex}",
        status=DocumentStatus.PROCESSED,
        ocr_confidence=0.89,
        created_at=now - timedelta(days=10),
    )
    db.add(inv3_doc)
    db.flush()
    inv3_det = InvoiceDetails(
        document_id=inv3_doc.id,
        invoice_number="CSCO-9988",
        invoice_date=today - timedelta(days=20),
        due_date=today - timedelta(days=60),  # Wrong OCR extraction
        vendor_name="Cisco Systems",
        total_amount=32000.00,
        currency="USD",
    )
    db.add(inv3_det)

    # Review queue and correction on inv3_doc setting actual verified due date to today + 1 day
    rev_q = ReviewQueue(
        document_id=inv3_doc.id,
        reason="Due date OCR correction required",
        status=ReviewStatus.APPROVED,
    )
    db.add(rev_q)
    db.flush()

    corr = ReviewCorrection(
        review_id=rev_q.id,
        document_id=inv3_doc.id,
        field_name="due_date",
        original_value=str(today - timedelta(days=60)),
        corrected_value=(today + timedelta(days=1)).isoformat(),
        reviewer_id=reviewer.id,
        reason="OCR misread 2026-03 as 2026-01. Confirmed actual due date is tomorrow.",
    )
    db.add(corr)

    db.commit()

    return {
        "admin": admin,
        "alice": alice,
        "bob": bob,
        "reviewer": reviewer,
        "inv1_doc": inv1_doc,
        "inv2_doc": inv2_doc,
        "con1_doc": con1_doc,
        "form1_doc": form1_doc,
        "form2_doc": form2_doc,
        "inv3_doc": inv3_doc,
    }


def main():
    print("=" * 80)
    print("PHASE 16 E2E VERIFICATION: DEADLINE TRACKING & NOTIFICATIONS")
    print("=" * 80)

    db, client = setup_in_memory_db()
    corpus = seed_phase16_corpus(db)
    service = DeadlineService()

    admin = corpus["admin"]
    alice = corpus["alice"]
    bob = corpus["bob"]
    reviewer = corpus["reviewer"]

    admin_headers = auth_headers_for(admin)
    alice_headers = auth_headers_for(alice)
    bob_headers = auth_headers_for(bob)
    reviewer_headers = auth_headers_for(reviewer)

    # -------------------------------------------------------------------------
    # TEST 1: Date Extraction across Invoices, Contracts, and Forms
    # -------------------------------------------------------------------------
    print("\n[TEST 1] Verifying Multi-Document Deadline Extraction & Computation...")
    deadlines = service.extract_deadlines(db=db, current_user=admin)
    print(f"  -> Extracted total items: {deadlines.total}")
    print(f"  -> Overdue count: {deadlines.overdue_count}")
    print(f"  -> Upcoming count: {deadlines.upcoming_count}")
    print(f"  -> Uncertain count: {deadlines.uncertain_count}")

    # Expected deadlines:
    # 1. inv1 (Dell) due in 15 days -> UPCOMING
    # 2. inv2 (AWS) due -4 days -> OVERDUE
    # 3. con1 exp in 30 days -> UPCOMING
    # 4. con1 ren in 20 days -> UPCOMING
    # 5. con1 notice in 15 days -> UPCOMING
    # 6. form1 SEC due in 7 days -> UPCOMING
    # 7. form2 DARPA (missing date) -> UNCERTAIN
    # 8. inv3 Cisco (corrected date: +1 day) -> UPCOMING
    assert deadlines.total >= 7, f"Expected at least 7 deadline entries, got {deadlines.total}"
    assert deadlines.overdue_count >= 1, f"Expected at least 1 overdue item, got {deadlines.overdue_count}"
    assert deadlines.uncertain_count >= 1, f"Expected at least 1 uncertain item, got {deadlines.uncertain_count}"

    # Check uncertain deadline isolation
    unc_items = [d for d in deadlines.items if d.status == DeadlineStatus.UNCERTAIN]
    assert len(unc_items) >= 1
    darpa_unc = next((d for d in unc_items if "DARPA" in d.document_title or "darpa" in d.document_code), None)
    assert darpa_unc is not None, "DARPA grant should be flagged UNCERTAIN"
    assert darpa_unc.days_remaining is None, "Uncertain deadline must not provide days_remaining"
    assert darpa_unc.deadline_date is None, "Uncertain deadline date must be None"
    print("  [PASS] Multi-document extraction and status determination verified.")

    # -------------------------------------------------------------------------
    # TEST 2: Reviewer Human Correction Override
    # -------------------------------------------------------------------------
    print("\n[TEST 2] Verifying Human Review Correction Override on Deadlines...")
    cisco_dl = next((d for d in deadlines.items if d.document_id == corpus["inv3_doc"].id), None)
    assert cisco_dl is not None, "Cisco invoice deadline should be found"
    assert cisco_dl.status == DeadlineStatus.UPCOMING, f"Expected UPCOMING after correction, got {cisco_dl.status}"
    assert cisco_dl.days_remaining == 1, f"Expected 1 day remaining after human correction, got {cisco_dl.days_remaining}"
    assert cisco_dl.deadline_date == (date.today() + timedelta(days=1)), "Corrected date should match human override"
    print(f"  -> Cisco Invoice raw date was overdue; corrected to: {cisco_dl.deadline_date} (days remaining: {cisco_dl.days_remaining})")
    print("  [PASS] Human review correction override successfully verified.")

    # -------------------------------------------------------------------------
    # TEST 3: Automated Reminder Dispatch & Strict Duplicate Prevention
    # -------------------------------------------------------------------------
    print("\n[TEST 3] Verifying Reminders Sweep, Mock Email, and Duplicate Prevention...")
    # Configure MockEmailBackend to clear captured emails
    mock_email = MockEmailBackend()
    email_service._backend = mock_email
    mock_email.clear()

    # First sweep: should trigger reminders for matched intervals
    sweep1 = service.check_and_dispatch_reminders(db=db, admin_or_system_user=admin)
    gen_count1 = sweep1["generated_count"]
    dup_count1 = sweep1["duplicate_prevented_count"]
    print(f"  -> Sweep 1: Generated = {gen_count1}, Duplicates Prevented = {dup_count1}")
    assert gen_count1 > 0, "Sweep 1 should generate reminder notifications"
    assert dup_count1 == 0, "Sweep 1 should have 0 duplicate prevention hits"

    # Verify no UNCERTAIN documents generated notifications
    unc_notifs = (
        db.query(Notification)
        .filter(Notification.reference_document_id == corpus["form2_doc"].id)
        .all()
    )
    assert len(unc_notifs) == 0, "UNCERTAIN documents must NEVER generate notifications"

    # Second immediate sweep: MUST prevent duplicates and generate 0 new notifications
    sweep2 = service.check_and_dispatch_reminders(db=db, admin_or_system_user=admin)
    gen_count2 = sweep2["generated_count"]
    dup_count2 = sweep2["duplicate_prevented_count"]
    print(f"  -> Sweep 2: Generated = {gen_count2}, Duplicates Prevented = {dup_count2}")
    assert gen_count2 == 0, f"Sweep 2 must generate 0 notifications, got {gen_count2}"
    assert dup_count2 == gen_count1, f"Sweep 2 duplicate count {dup_count2} should match Sweep 1 generated count {gen_count1}"
    print("  [PASS] Duplicate prevention strictly enforced across sweeps.")

    # -------------------------------------------------------------------------
    # TEST 4: RBAC and Scoping of Deadlines and Notifications
    # -------------------------------------------------------------------------
    print("\n[TEST 4] Verifying RBAC and Scoping across Roles...")
    # Alice (Employee) extraction
    alice_dl = service.extract_deadlines(db=db, current_user=alice)
    alice_doc_ids = {d.document_id for d in alice_dl.items}
    # Alice uploaded: inv1_doc, form1_doc, form2_doc
    # Bob uploaded: inv2_doc, con1_doc, inv3_doc
    assert corpus["inv1_doc"].id in alice_doc_ids, "Alice should see Dell invoice"
    assert corpus["form1_doc"].id in alice_doc_ids, "Alice should see SEC form"
    assert corpus["inv2_doc"].id not in alice_doc_ids, "Alice must NOT see Bob's overdue invoice"
    assert corpus["con1_doc"].id not in alice_doc_ids, "Alice must NOT see Bob's contract"
    print(f"  -> Alice extracted {alice_dl.total} items (strictly Alice's documents)")

    # Bob (Employee) extraction
    bob_dl = service.extract_deadlines(db=db, current_user=bob)
    bob_doc_ids = {d.document_id for d in bob_dl.items}
    assert corpus["inv2_doc"].id in bob_doc_ids, "Bob should see AWS invoice"
    assert corpus["con1_doc"].id in bob_doc_ids, "Bob should see Salesforce contract"
    assert corpus["inv1_doc"].id not in bob_doc_ids, "Bob must NOT see Alice's invoice"
    print(f"  -> Bob extracted {bob_dl.total} items (strictly Bob's documents)")

    # Clara (Reviewer) extraction
    reviewer_dl = service.extract_deadlines(db=db, current_user=reviewer)
    assert reviewer_dl.total == deadlines.total, "Reviewer must have enterprise-wide deadline visibility"
    print(f"  -> Reviewer Clara extracted {reviewer_dl.total} items (enterprise-wide)")
    print("  [PASS] Role-based scoping verified.")

    # -------------------------------------------------------------------------
    # TEST 5: REST API Endpoints & Notification State
    # -------------------------------------------------------------------------
    print("\n[TEST 5] Verifying Deadlines & Notifications REST APIs...")

    # GET /api/v1/deadlines
    resp_dl = client.get("/api/v1/deadlines?status=UPCOMING", headers=admin_headers)
    assert resp_dl.status_code == 200
    dl_data = resp_dl.json()
    assert dl_data["total"] >= 1
    assert all(item["status"] == "UPCOMING" for item in dl_data["items"])
    print(f"  -> GET /api/v1/deadlines?status=UPCOMING returned {len(dl_data['items'])} items")

    # GET /api/v1/deadlines/summary
    resp_sum = client.get("/api/v1/deadlines/summary", headers=admin_headers)
    assert resp_sum.status_code == 200
    sum_data = resp_sum.json()
    assert "total" in sum_data
    assert "overdue_count" in sum_data
    assert "upcoming_count" in sum_data
    assert "upcoming_7_days" in sum_data
    assert "upcoming_30_days" in sum_data
    print(f"  -> Summary: Total={sum_data['total']}, Overdue={sum_data['overdue_count']}, Upcoming 7d={sum_data['upcoming_7_days']}")

    # GET /api/v1/notifications
    resp_notifs = client.get("/api/v1/notifications", headers=alice_headers)
    assert resp_notifs.status_code == 200
    alice_notifs = resp_notifs.json()
    print(f"  -> GET /api/v1/notifications for Alice returned {alice_notifs['total']} notifications")

    # GET /api/v1/notifications/unread-count
    resp_unread = client.get("/api/v1/notifications/unread-count", headers=alice_headers)
    assert resp_unread.status_code == 200
    unread_data = resp_unread.json()
    assert unread_data["unread_count"] >= 0
    print(f"  -> Alice unread count: {unread_data['unread_count']}")

    # PATCH /api/v1/notifications/{id}/read
    if alice_notifs["items"]:
        first_id = alice_notifs["items"][0]["id"]
        resp_read = client.patch(f"/api/v1/notifications/{first_id}/read", headers=alice_headers)
        assert resp_read.status_code == 200
        assert resp_read.json()["is_read"] is True
        print(f"  -> Marked notification #{first_id} as read")

    # POST /api/v1/notifications/mark-all-read
    resp_all_read = client.post("/api/v1/notifications/mark-all-read", headers=alice_headers)
    assert resp_all_read.status_code == 200
    resp_unread_after = client.get("/api/v1/notifications/unread-count", headers=alice_headers)
    assert resp_unread_after.json()["unread_count"] == 0
    print("  -> Marked all read; verified unread count = 0")

    # Mark deadline as completed: PATCH /api/v1/deadlines/{doc_id}/complete
    target_doc = corpus["inv1_doc"]
    resp_comp = client.patch(f"/api/v1/deadlines/{target_doc.id}/complete", headers=admin_headers)
    assert resp_comp.status_code == 200
    assert resp_comp.json()["status"] == "success"
    print(f"  -> Completed deadline for document #{target_doc.id}")

    # Verify alias routes work
    resp_alias_dl = client.get("/api/deadlines/summary", headers=admin_headers)
    assert resp_alias_dl.status_code == 200
    resp_alias_notif = client.get("/api/notifications/unread-count", headers=admin_headers)
    assert resp_alias_notif.status_code == 200
    print("  [PASS] REST API endpoints and backward-compatible route aliases verified.")

    # -------------------------------------------------------------------------
    # TEST 6: Background Scheduler Execution & Config Settings
    # -------------------------------------------------------------------------
    print("\n[TEST 6] Verifying Background Deadline Scheduler & Config Settings...")
    scheduler = DeadlineScheduler(interval_seconds=60)
    assert not scheduler.is_running()
    scheduler.start()
    assert scheduler.is_running()
    print(f"  -> Scheduler status: {scheduler.get_status()}")

    # Manual check trigger via scheduler
    sched_result = scheduler.check_now(db_session=db)
    assert "status" in sched_result
    assert sched_result["status"] == "success"
    scheduler.stop()
    assert not scheduler.is_running()
    print("  -> Scheduler stopped gracefully.")

    # Configurable settings API: GET & PUT
    settings_resp = client.get("/api/v1/deadlines/settings", headers=admin_headers)
    assert settings_resp.status_code == 200
    assert "reminder_intervals" in settings_resp.json()

    put_resp = client.put(
        "/api/v1/deadlines/settings",
        json={"reminder_intervals": [45, 30, 14, 7, 1], "email_alerts_enabled": True},
        headers=admin_headers,
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["reminder_intervals"] == [45, 30, 14, 7, 1]
    assert put_resp.json()["email_alerts_enabled"] is True
    print("  [PASS] Background scheduler and deadline settings verified.")

    print("\n" + "=" * 80)
    print("ALL PHASE 16 E2E VERIFICATION CHECKS PASSED SUCCESSFULLY!")
    print("=" * 80)


if __name__ == "__main__":
    main()
