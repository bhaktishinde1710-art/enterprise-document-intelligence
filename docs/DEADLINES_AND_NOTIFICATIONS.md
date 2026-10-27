# Enterprise Document Intelligence Platform — Deadline Tracking & Notifications (Phase 16)

## 1. Executive Summary

Phase 16 establishes an enterprise-wide, multi-document deadline tracking and notification service for the Enterprise Document Intelligence Platform. It aggregates temporal commitments from invoices, contracts, and forms, computes dynamic countdowns, enforces human review corrections, avoids duplicate reminder dispatches, isolates ambiguous dates, and respects strict row-level role-based access control (RBAC).

---

## 2. Core Architecture & Workflow

```
                        +----------------------------+
                        | Extracted Document Models  |
                        | (Invoices, Contracts, Form)|
                        +--------------+-------------+
                                       |
                                       v
                        +----------------------------+
                        |  Human Review Corrections  |  (Overrides OCR errors)
                        |    (ReviewCorrection table)|
                        +--------------+-------------+
                                       |
                                       v
                        +----------------------------+
                        |      DeadlineService       |
                        |   - parse_date_safely      |
                        |   - status calculation     |
                        |   - role-based scoping     |
                        +--------------+-------------+
                                       |
             +-------------------------+-------------------------+
             |                                                   |
             v                                                   v
+--------------------------+                        +--------------------------+
|  Active / Confirmed DL   |                        |  Ambiguous / Low Conf    |
| (UPCOMING, OVERDUE, ...) |                        |   (UNCERTAIN status)     |
+------------+-------------+                        +------------+-------------+
             |                                                   |
             v                                                   | (Zero false alarms)
+--------------------------+                                     v
|  Deduplication Check     |                                [ Isolated ]
|  (doc_id + event + days) |
+------------+-------------+
             |
             +-------------------------+
             |                         |
             v (New interval)          v (Already dispatched)
+--------------------------+     +--------------------------+
| Dispatch In-App & Email  |     |   Skip (Deduplicated)    |
| (MockEmailBackend/SMTP)  |     +--------------------------+
+--------------------------+
```

---

## 3. Supported Temporal Events & Status Lifecycle

### A. Document Types & Tracked Events
1. **Invoices**:
   - `INVOICE_DUE`: Payment due date (`due_date`) countdown, overdue detection (`days_remaining < 0`).
2. **Contracts**:
   - `CONTRACT_EXPIRATION`: Agreement termination date (`expiration_date`).
   - `CONTRACT_RENEWAL`: Pre-renewal deadline (`renewal_date`).
   - `CONTRACT_NOTICE_PERIOD`: Prior-notice requirement deadline (`expiration_date - notice_period_days`).
3. **Forms**:
   - `FORM_SUBMISSION`: Statutory compliance / regulatory filing deadline (`submission_deadline`).

### B. Status States
- `OVERDUE`: Confirmed date is in the past (`days_remaining < 0`).
- `UPCOMING`: Confirmed date is in the present/future (`days_remaining >= 0`).
- `COMPLETED`: Document is approved/settled (`is_completed = True` or `status = APPROVED`).
- `UNCERTAIN`: Ambiguous, unparseable, or missing dates, or OCR confidence below threshold (`< 0.70`). **Strictly isolated: never generates notifications or false reminders.**

---

## 4. Human-in-the-Loop Override

When an automated OCR extraction misreads a date (e.g., misreading `2026-03-15` as `2026-01-15`), authorized reviewers can correct the field in the Human-in-the-Loop review workspace (`ReviewCorrection`).

The `DeadlineService` automatically checks `ReviewCorrection` records:
- Overrides raw model dates with the human-verified date.
- Recalculates `days_remaining` and updates the deadline status dynamically.

---

## 5. Duplicate Prevention & Alert Dispatching

### A. Multi-Interval Cadence
Configurable reminder intervals default to **[30, 15, 7, 1]** days prior, day-of (0), and overdue (< 0).

### B. Deduplication Signature
Before generating a notification or sending an email, the service verifies whether an alert was already issued:
$$\text{Signature} = (\text{reference\_document\_id}, \text{notification\_type}, \text{trigger\_days\_remaining})$$

If a notification with this signature exists in the database, the alert is skipped.

### C. Safe Email Backend (`MockEmailBackend`)
- Dispatches are routed through `EmailService`.
- In development and test environments, `MockEmailBackend` captures all messages in-memory (`MockEmailBackend.get_sent_messages()`), preventing any external socket connections, real email leaks, or credential exposure.
- In production, `SMTPEmailBackend` activates via `ENABLE_EMAIL_ALERTS=True` with configured SMTP credentials.

---

## 6. Role-Based Scoping & Security (RBAC)

| Role | Deadline Visibility | Notification Scope | Actions Permitted |
| :--- | :--- | :--- | :--- |
| **`EMPLOYEE`** | Strictly uploaded documents | Strictly uploaded documents | View deadlines, mark-as-read own notifications |
| **`REVIEWER`** | Enterprise-wide | Enterprise-wide | View all, review corrections, mark completed |
| **`AUDITOR`** | Enterprise-wide | Enterprise-wide | View all deadlines and alerts |
| **`ADMIN`** | Enterprise-wide | Enterprise-wide | All actions, sweep triggers, scheduler settings |

---

## 7. Standalone Background Scheduler (`DeadlineScheduler`)

- Independent Python background daemon thread (`DeadlineScheduler`).
- Runs at configurable intervals (`DEADLINE_SCHEDULER_INTERVAL_MINUTES = 60`).
- Lifecycle managed in FastAPI application lifespan (`main.py`):
  - `deadline_scheduler.start()` on startup.
  - `deadline_scheduler.stop()` on shutdown.
- Supports on-demand manual triggers via `POST /api/v1/deadlines/check` and `scheduler.check_now()`.

---

## 8. REST API Reference

| Method | Endpoint | Description | Permitted Roles |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/deadlines` | List tracked deadlines with status and type filters | `EMPLOYEE` (scoped), `REVIEWER`, `AUDITOR`, `ADMIN` |
| `GET` | `/api/v1/deadlines/summary` | Aggregate deadline telemetry (overdue, 7d, 30d, uncertain) | `EMPLOYEE` (scoped), `REVIEWER`, `AUDITOR`, `ADMIN` |
| `POST` | `/api/v1/deadlines/check` | Trigger manual reminder verification sweep | `ADMIN`, `REVIEWER`, `AUDITOR` |
| `PATCH` | `/api/v1/deadlines/{id}/complete` | Mark a document's deadline as completed | `ADMIN`, `REVIEWER`, `AUDITOR` |
| `GET` | `/api/v1/deadlines/settings` | Retrieve active intervals and scheduler telemetry | `ADMIN`, `REVIEWER`, `AUDITOR` |
| `PUT` | `/api/v1/deadlines/settings` | Update reminder intervals and email preferences | `ADMIN` |
| `GET` | `/api/v1/notifications` | List user's in-app notifications | Authenticated Users |
| `GET` | `/api/v1/notifications/unread-count` | Retrieve unread notification count | Authenticated Users |
| `PATCH`| `/api/v1/notifications/{id}/read` | Mark individual notification as read | Authenticated Users |
| `POST` | `/api/v1/notifications/mark-all-read` | Mark all user notifications as read | Authenticated Users |

*Note: Backward-compatible aliases `/api/deadlines/*` and `/api/notifications/*` are also provided.*

---

## 9. Frontend Integration

1. **Deadlines Page (`frontend/src/pages/deadlines/DeadlinesPage.tsx`)**:
   - 5 KPI summary cards: Overdue, Due in 7 Days, Due in 30 Days, Uncertain Dates, Completed.
   - Status tabs (`ALL`, `OVERDUE`, `UPCOMING`, `COMPLETED`, `UNCERTAIN`).
   - Document type dropdown filter (`invoice`, `contract`, `form`).
   - Actions: Direct document navigation and "Mark Complete" toggle.
   - Manual sweep trigger button with loading state.
2. **Notifications & Alert Center (`frontend/src/pages/notifications/NotificationsPage.tsx`)**:
   - Live stream with notification types, severity icons, and channels.
   - Read status toggles and "Mark All as Read" header button.
   - Direct navigation links to affected document detail pages.
3. **Top Navbar (`frontend/src/components/layout/TopNavbar.tsx`)**:
   - Dynamic unread count badge on the Bell icon with automated 30s polling.
4. **Sidebar Navigation (`frontend/src/components/layout/Sidebar.tsx`)**:
   - Added direct link to `/deadlines`.

---

## 10. Verification & Test Coverage

- **Unit Tests**: 9 / 9 passed in `backend/tests/test_deadlines.py` (8.18s).
- **End-to-End Suite**: 6 / 6 passed in `backend/tests/verify_phase16_e2e.py` (multi-document, review override, deduplication, RBAC, REST API, scheduler).
- **Full Backend Regression Suite**: 168 / 168 passed in 72.31s (`python -m pytest tests/`).
- **Frontend Production Build**: Clean build, 0 TypeScript errors in 7.59s (`npm run build`).
