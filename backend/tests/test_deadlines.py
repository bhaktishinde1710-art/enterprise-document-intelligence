import json
import uuid
from datetime import datetime, date, timezone, timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.user import User, UserRole
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.classification import Classification
from app.models.invoice import InvoiceDetails
from app.models.contract import ContractDetails
from app.models.form import FormDetails
from app.models.review import ReviewCorrection, ReviewQueue, ReviewStatus
from app.models.notification import Notification, NotificationType
from app.schemas.notification import (
    DeadlineItem,
    DeadlineStatus,
    DeadlineType,
    NotificationResponse,
)
from app.services.deadline.service import DeadlineService, parse_date_safely
from app.services.deadline.scheduler import DeadlineScheduler
from app.services.email.backend import MockEmailBackend, EmailService
from app.core.security import get_password_hash, create_access_token


def auth_headers_for(user: User) -> dict:
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


# -----------------------------------------------------------------------------
# 1. Date Parsing Unit Tests
# -----------------------------------------------------------------------------

def test_parse_date_safely():
    """Verify robust parsing across diverse date formats, None, and empty inputs."""
    assert parse_date_safely(date(2026, 10, 15)) == date(2026, 10, 15)
    assert parse_date_safely("2026-10-15") == date(2026, 10, 15)
    assert parse_date_safely("2026-10-15T14:30:00Z") == date(2026, 10, 15)
    assert parse_date_safely("15-10-2026") == date(2026, 10, 15)
    assert parse_date_safely("15/10/2026") == date(2026, 10, 15)
    assert parse_date_safely("15 Oct 2026") == date(2026, 10, 15)
    assert parse_date_safely(None) is None
    assert parse_date_safely("") is None
    assert parse_date_safely("   ") is None
    assert parse_date_safely("not_a_date_xyz") is None


# -----------------------------------------------------------------------------
# 2. Database Fixtures
# -----------------------------------------------------------------------------

@pytest.fixture
def test_users(db_session: Session):
    admin = User(
        id=201,
        email="admin_dl@enterprise.corp",
        username="admin_dl",
        hashed_password=get_password_hash("SecretPassword123!"),
        role=UserRole.ADMIN,
        is_active=True,
    )
    reviewer = User(
        id=202,
        email="reviewer_dl@enterprise.corp",
        username="reviewer_dl",
        hashed_password=get_password_hash("SecretPassword123!"),
        role=UserRole.REVIEWER,
        is_active=True,
    )
    emp_alice = User(
        id=203,
        email="alice_dl@enterprise.corp",
        username="alice_dl",
        hashed_password=get_password_hash("SecretPassword123!"),
        role=UserRole.EMPLOYEE,
        is_active=True,
    )
    emp_bob = User(
        id=204,
        email="bob_dl@enterprise.corp",
        username="bob_dl",
        hashed_password=get_password_hash("SecretPassword123!"),
        role=UserRole.EMPLOYEE,
        is_active=True,
    )
    db_session.add_all([admin, reviewer, emp_alice, emp_bob])
    db_session.commit()
    return {"admin": admin, "reviewer": reviewer, "alice": emp_alice, "bob": emp_bob}


@pytest.fixture
def seeded_deadlines(db_session: Session, test_users):
    """Seed documents with upcoming, overdue, notice period, and uncertain dates."""
    alice = test_users["alice"]
    bob = test_users["bob"]
    today = date.today()
    now = datetime.now(timezone.utc)

    # 1. Invoice with upcoming due date in 15 days (Alice)
    inv_upcoming = Document(
        document_id=f"doc_inv_up_{uuid.uuid4().hex[:6]}",
        uploader_id=alice.id,
        filename="invoice_upcoming.pdf",
        original_filename="Invoice_Hardware_Upcoming.pdf",
        file_path="/storage/inv_up.pdf",
        file_type="application/pdf",
        file_size_bytes=10000,
        file_hash=f"hash_{uuid.uuid4().hex}",
        status=DocumentStatus.PROCESSED,
        ocr_confidence=0.95,
        created_at=now - timedelta(days=2),
    )
    db_session.add(inv_upcoming)
    db_session.flush()

    inv_det_up = InvoiceDetails(
        document_id=inv_upcoming.id,
        invoice_number="INV-UP-15",
        invoice_date=today - timedelta(days=15),
        due_date=today + timedelta(days=15),  # Due in 15 days
        vendor_name="Global Chips Inc",
        total_amount=5000.00,
        currency="USD",
    )
    db_session.add(inv_det_up)

    # 2. Invoice overdue by 5 days (Bob)
    inv_overdue = Document(
        document_id=f"doc_inv_ov_{uuid.uuid4().hex[:6]}",
        uploader_id=bob.id,
        filename="invoice_overdue.pdf",
        original_filename="Invoice_Software_Overdue.pdf",
        file_path="/storage/inv_ov.pdf",
        file_type="application/pdf",
        file_size_bytes=12000,
        file_hash=f"hash_{uuid.uuid4().hex}",
        status=DocumentStatus.PROCESSED,
        ocr_confidence=0.94,
        created_at=now - timedelta(days=40),
    )
    db_session.add(inv_overdue)
    db_session.flush()

    inv_det_ov = InvoiceDetails(
        document_id=inv_overdue.id,
        invoice_number="INV-OV-05",
        invoice_date=today - timedelta(days=35),
        due_date=today - timedelta(days=5),  # Overdue by 5 days
        vendor_name="Cloud SaaS Ltd",
        total_amount=1200.00,
        currency="USD",
        is_overdue=True,
    )
    db_session.add(inv_det_ov)

    # 3. Contract with expiration in 30 days and notice period 15 days (Bob)
    contract_doc = Document(
        document_id=f"doc_con_{uuid.uuid4().hex[:6]}",
        uploader_id=bob.id,
        filename="contract_license.pdf",
        original_filename="Software_License_MSA.pdf",
        file_path="/storage/con_lic.pdf",
        file_type="application/pdf",
        file_size_bytes=25000,
        file_hash=f"hash_{uuid.uuid4().hex}",
        status=DocumentStatus.PROCESSED,
        ocr_confidence=0.92,
        created_at=now - timedelta(days=330),
    )
    db_session.add(contract_doc)
    db_session.flush()

    con_det = ContractDetails(
        document_id=contract_doc.id,
        contract_title="Enterprise Software License",
        effective_date=today - timedelta(days=335),
        expiration_date=today + timedelta(days=30),  # Expiring in 30 days
        renewal_date=today + timedelta(days=20),     # Renewal in 20 days
        notice_period="15 days prior to expiration",
        notice_period_days=15,                       # Notice date: today + 15 days
        contract_value=45000.00,
        currency="USD",
        parties=json.dumps(["Enterprise Corp", "SaaS Provider Inc"]),
    )
    db_session.add(con_det)

    # 4. Form with submission deadline in 7 days (Alice)
    form_doc = Document(
        document_id=f"doc_form_{uuid.uuid4().hex[:6]}",
        uploader_id=alice.id,
        filename="form_regulatory.pdf",
        original_filename="Compliance_Filing_Form.pdf",
        file_path="/storage/form_reg.pdf",
        file_type="application/pdf",
        file_size_bytes=8000,
        file_hash=f"hash_{uuid.uuid4().hex}",
        status=DocumentStatus.PROCESSED,
        created_at=now - timedelta(days=10),
    )
    db_session.add(form_doc)
    db_session.flush()

    form_det = FormDetails(
        document_id=form_doc.id,
        form_name="Quarterly Compliance Filing",
        form_type="Regulatory Compliance",
        organization_name="Environmental Protection Agency",
        submission_deadline=today + timedelta(days=7),  # Due in 7 days
    )
    db_session.add(form_det)

    # 5. Document with UNCERTAIN date (missing submission deadline) (Alice)
    form_uncertain = Document(
        document_id=f"doc_form_unc_{uuid.uuid4().hex[:6]}",
        uploader_id=alice.id,
        filename="form_uncertain.pdf",
        original_filename="Grant_Application_Draft.pdf",
        file_path="/storage/form_unc.pdf",
        file_type="application/pdf",
        file_size_bytes=7500,
        file_hash=f"hash_{uuid.uuid4().hex}",
        status=DocumentStatus.PROCESSING,
        created_at=now - timedelta(days=1),
    )
    db_session.add(form_uncertain)
    db_session.flush()

    form_det_unc = FormDetails(
        document_id=form_uncertain.id,
        form_name="Grant Application",
        form_type="Grant",
        submission_deadline=None,  # No date -> UNCERTAIN
    )
    db_session.add(form_det_unc)

    db_session.commit()
    return {
        "inv_upcoming": inv_upcoming,
        "inv_overdue": inv_overdue,
        "contract_doc": contract_doc,
        "form_doc": form_doc,
        "form_uncertain": form_uncertain,
    }


# -----------------------------------------------------------------------------
# 3. Service Layer Tests
# -----------------------------------------------------------------------------

def test_extract_deadlines_invoice_contract_form(db_session: Session, test_users, seeded_deadlines):
    """Verify deadlines extraction, status determination, and days countdown."""
    admin = test_users["admin"]
    service = DeadlineService()

    resp = service.extract_deadlines(db_session, current_user=admin)
    # Total deadlines: 1 invoice upcoming, 1 invoice overdue, 3 contract deadlines (exp, renew, notice), 1 form upcoming, 1 form uncertain = 7 items
    assert resp.total >= 6
    assert resp.overdue_count >= 1
    assert resp.upcoming_count >= 4
    assert resp.uncertain_count >= 1

    # Check specific statuses
    items_by_type = {item.deadline_type: item for item in resp.items}
    assert DeadlineType.INVOICE_DUE in items_by_type
    assert DeadlineType.CONTRACT_EXPIRATION in items_by_type
    assert DeadlineType.CONTRACT_NOTICE_PERIOD in items_by_type
    assert DeadlineType.FORM_SUBMISSION in items_by_type


def test_uncertain_deadline_handling(db_session: Session, test_users, seeded_deadlines):
    """Verify ambiguous/missing dates are categorized as UNCERTAIN without false alarms."""
    admin = test_users["admin"]
    service = DeadlineService()

    resp = service.extract_deadlines(db_session, current_user=admin, status_filter="UNCERTAIN")
    assert resp.total >= 1
    uncertain_item = [it for it in resp.items if it.document_id == seeded_deadlines["form_uncertain"].id][0]
    assert uncertain_item.status == DeadlineStatus.UNCERTAIN
    assert uncertain_item.is_uncertain is True
    assert uncertain_item.deadline_date is None

    # Reminder sweep MUST NOT dispatch notifications for UNCERTAIN deadlines
    sweep_result = service.check_and_dispatch_reminders(db_session, admin_or_system_user=admin)
    uncertain_notifs = db_session.query(Notification).filter(
        Notification.reference_document_id == seeded_deadlines["form_uncertain"].id
    ).all()
    assert len(uncertain_notifs) == 0


def test_review_correction_override(db_session: Session, test_users, seeded_deadlines):
    """Verify human reviewer corrections override extracted dates and update status."""
    reviewer = test_users["reviewer"]
    service = DeadlineService()
    today = date.today()

    overdue_doc = seeded_deadlines["inv_overdue"]

    # Initial check: invoice is OVERDUE
    pre_resp = service.extract_deadlines(db_session, current_user=reviewer)
    pre_item = [it for it in pre_resp.items if it.document_id == overdue_doc.id][0]
    assert pre_item.status == DeadlineStatus.OVERDUE

    # Human reviewer corrects due date to 20 days in the future
    new_due_date = today + timedelta(days=20)
    rev_queue = ReviewQueue(
        document_id=overdue_doc.id,
        reason="Correcting misread due date",
        status=ReviewStatus.APPROVED,
    )
    db_session.add(rev_queue)
    db_session.flush()

    correction = ReviewCorrection(
        review_id=rev_queue.id,
        document_id=overdue_doc.id,
        field_name="due_date",
        original_value=str(today - timedelta(days=5)),
        corrected_value=new_due_date.isoformat(),
        reviewer_id=reviewer.id,
    )
    db_session.add(correction)
    db_session.commit()

    # Re-evaluate: date should reflect the correction and status flip to UPCOMING
    post_resp = service.extract_deadlines(db_session, current_user=reviewer)
    post_item = [it for it in post_resp.items if it.document_id == overdue_doc.id][0]
    assert post_item.status == DeadlineStatus.UPCOMING
    assert post_item.deadline_date == new_due_date
    assert post_item.days_remaining == 20


def test_reminders_sweep_and_duplicate_prevention(db_session: Session, test_users, seeded_deadlines):
    """Verify reminder generation at configured intervals (30, 15, 7, 1) and duplicate prevention."""
    admin = test_users["admin"]
    service = DeadlineService(reminder_intervals=[30, 15, 7, 1])

    # First sweep: should generate notifications for upcoming deadlines (15 days, 30 days, 7 days) and overdue
    sweep1 = service.check_and_dispatch_reminders(db_session, admin_or_system_user=admin)
    assert sweep1["generated_count"] >= 3

    # Check created notifications in database
    notifs = db_session.query(Notification).all()
    assert len(notifs) >= 3

    # SECOND SWEEP: Immediately run again - MUST NOT create duplicates!
    sweep2 = service.check_and_dispatch_reminders(db_session, admin_or_system_user=admin)
    assert sweep2["generated_count"] == 0
    assert sweep2["duplicate_prevented_count"] >= 3

    # Total notifications count in database must remain identical
    notifs_after = db_session.query(Notification).all()
    assert len(notifs_after) == len(notifs)


def test_deadlines_and_notifications_rbac_scoping(db_session: Session, test_users, seeded_deadlines):
    """Verify strict row-level scoping: Employee sees only their own deadlines/notifications."""
    alice = test_users["alice"]
    bob = test_users["bob"]
    admin = test_users["admin"]
    service = DeadlineService()

    # Generate reminders
    service.check_and_dispatch_reminders(db_session, admin_or_system_user=admin)

    # 1. Admin deadlines: enterprise-wide
    admin_dl = service.extract_deadlines(db_session, current_user=admin)
    assert admin_dl.total >= 6

    # 2. Alice deadlines: only Alice's uploaded documents (inv_upcoming, form_doc, form_uncertain)
    alice_dl = service.extract_deadlines(db_session, current_user=alice)
    alice_doc_ids = {item.document_id for item in alice_dl.items}
    assert seeded_deadlines["inv_upcoming"].id in alice_doc_ids
    assert seeded_deadlines["form_doc"].id in alice_doc_ids
    assert seeded_deadlines["inv_overdue"].id not in alice_doc_ids
    assert seeded_deadlines["contract_doc"].id not in alice_doc_ids

    # 3. Bob deadlines: only Bob's uploaded documents (inv_overdue, contract_doc)
    bob_dl = service.extract_deadlines(db_session, current_user=bob)
    bob_doc_ids = {item.document_id for item in bob_dl.items}
    assert seeded_deadlines["inv_overdue"].id in bob_doc_ids
    assert seeded_deadlines["contract_doc"].id in bob_doc_ids
    assert seeded_deadlines["inv_upcoming"].id not in bob_doc_ids


# -----------------------------------------------------------------------------
# 4. HTTP Endpoints Tests
# -----------------------------------------------------------------------------

def test_notifications_api_and_read_state(client: TestClient, db_session: Session, test_users, seeded_deadlines):
    """Test Notifications API: listing, unread count, mark-as-read, and mark-all-read."""
    alice = test_users["alice"]
    headers = auth_headers_for(alice)

    # Create a test notification for Alice
    notif = Notification(
        user_id=alice.id,
        title="Test Notification 1",
        message="Your invoice is approaching its due date.",
        notification_type=NotificationType.INVOICE_DUE_REMINDER,
        reference_document_id=seeded_deadlines["inv_upcoming"].id,
        is_read=False,
    )
    db_session.add(notif)
    db_session.commit()

    # 1. GET /api/v1/notifications/unread-count
    r_count = client.get("/api/v1/notifications/unread-count", headers=headers)
    assert r_count.status_code == 200
    assert r_count.json()["unread_count"] >= 1

    # 2. GET /api/v1/notifications
    r_list = client.get("/api/v1/notifications", headers=headers)
    assert r_list.status_code == 200
    data = r_list.json()
    assert data["total"] >= 1
    assert data["items"][0]["title"] == "Test Notification 1"

    # 3. PATCH /api/v1/notifications/{id}/read
    r_read = client.patch(f"/api/v1/notifications/{notif.id}/read", headers=headers)
    assert r_read.status_code == 200
    assert r_read.json()["is_read"] is True

    # 4. POST /api/v1/notifications/mark-all-read
    r_all_read = client.post("/api/v1/notifications/mark-all-read", headers=headers)
    assert r_all_read.status_code == 200
    assert r_all_read.json()["unread_count"] == 0


def test_deadlines_api_endpoints_and_aliases(client: TestClient, db_session: Session, test_users, seeded_deadlines):
    """Test Deadlines API: listing, summary, sweeps, complete, and settings."""
    admin = test_users["admin"]
    headers = auth_headers_for(admin)

    # 1. GET /api/v1/deadlines
    r_dl = client.get("/api/v1/deadlines?status=ALL", headers=headers)
    assert r_dl.status_code == 200
    assert r_dl.json()["total"] >= 5

    # 2. GET /api/deadlines alias endpoint
    r_alias_dl = client.get("/api/deadlines", headers=headers)
    assert r_alias_dl.status_code == 200
    assert r_alias_dl.json()["total"] >= 5

    # 3. GET /api/v1/deadlines/summary
    r_sum = client.get("/api/v1/deadlines/summary", headers=headers)
    assert r_sum.status_code == 200
    sum_data = r_sum.json()
    assert sum_data["overdue_count"] >= 1
    assert sum_data["upcoming_count"] >= 3

    # 4. POST /api/v1/deadlines/check manual trigger
    r_check = client.post("/api/v1/deadlines/check", headers=headers)
    assert r_check.status_code == 200
    assert r_check.json()["status"] == "success"

    # 5. PATCH /api/v1/deadlines/{id}/complete
    target_doc_id = seeded_deadlines["inv_overdue"].document_id
    r_comp = client.patch(f"/api/v1/deadlines/{target_doc_id}/complete", headers=headers)
    assert r_comp.status_code == 200

    # 6. GET /api/v1/deadlines/settings & PUT /api/v1/deadlines/settings
    r_sett = client.get("/api/v1/deadlines/settings", headers=headers)
    assert r_sett.status_code == 200
    assert 30 in r_sett.json()["reminder_intervals"]

    r_update_sett = client.put(
        "/api/v1/deadlines/settings",
        json={"reminder_intervals": [60, 30, 15, 7, 1]},
        headers=headers,
    )
    assert r_update_sett.status_code == 200
    assert 60 in r_update_sett.json()["reminder_intervals"]


def test_scheduler_and_mock_email_backend():
    """Verify scheduler lifecycle and mock email backend safety."""
    MockEmailBackend.clear()
    email_service_mock = EmailService(backend=MockEmailBackend())

    # Dispatch test alert
    dispatched = email_service_mock.send_deadline_alert(
        to_email="test_user@enterprise.corp",
        title="Payment Due Reminder",
        document_title="Sample_Invoice.pdf",
        deadline_date="2026-11-01",
        days_remaining=7,
        document_url="http://localhost:5173/documents/sample",
    )
    assert dispatched is True
    messages = MockEmailBackend.get_sent_messages()
    assert len(messages) == 1
    assert messages[0]["to_email"] == "test_user@enterprise.corp"
    assert "Due date in 7 day(s)" in messages[0]["body"]

    # Scheduler start and stop
    scheduler = DeadlineScheduler(interval_seconds=60)
    assert not scheduler.is_running()
    scheduler.start()
    assert scheduler.is_running()
    scheduler.stop()
    assert not scheduler.is_running()
