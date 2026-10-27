import logging
import os
import time
from sqlalchemy import text, select
from sqlalchemy.orm import Session
from app.database.session import engine, SessionLocal
from app.database.base_class import Base
from app.core.security import get_password_hash, verify_password
from app.models.user import User, UserRole
from app.services.models.registry import ModelRegistryService
# Import all models to ensure they are registered with Base.metadata
import app.models  # noqa: F401

logger = logging.getLogger(__name__)


def wait_for_db(max_retries: int = 30, retry_delay: float = 1.0) -> None:
    """Waits for PostgreSQL database to be reachable before applying schema migrations."""
    for attempt in range(1, max_retries + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("Database connection established successfully.")
            return
        except Exception as exc:
            logger.warning(f"Database not ready (attempt {attempt}/{max_retries}): {exc}")
            time.sleep(retry_delay)
    raise TimeoutError(f"Database was not ready after {max_retries} attempts.")


def seed_initial_data(db: Session) -> None:
    """
    Idempotently seeds initial admin account and default ML models.
    Avoids duplicate entries when containers restart.
    Safely synchronizes administrator credentials if configured via environment variables.
    """
    # 1. Seed or synchronize Default Administrator
    admin_email = os.getenv("ADMIN_EMAIL", "admin@enterprise.io").strip().lower()
    admin_username = os.getenv("ADMIN_USERNAME", "admin").strip()
    admin_pass = os.getenv("ADMIN_PASSWORD", "AdminPass123!")

    existing_admin = db.execute(
        select(User).where((User.email == admin_email) | (User.username == admin_username))
    ).scalars().first()

    if not existing_admin:
        logger.info(f"Seeding default administrator account: {admin_email}")
        default_admin = User(
            email=admin_email,
            username=admin_username,
            hashed_password=get_password_hash(admin_pass),
            full_name="Enterprise Platform Administrator",
            role=UserRole.ADMIN,
            is_active=True,
            is_superuser=True,
        )
        db.add(default_admin)
        db.commit()
        db.refresh(default_admin)
        logger.info(f"Default administrator '{admin_email}' seeded successfully.")
    else:
        # Existing database: safely synchronize password and administrative privileges if needed
        updated = False
        if not verify_password(admin_pass, existing_admin.hashed_password):
            logger.info(f"Synchronizing administrator password for '{existing_admin.email}' with configured environment credentials.")
            existing_admin.hashed_password = get_password_hash(admin_pass)
            updated = True

        if not existing_admin.is_active:
            existing_admin.is_active = True
            updated = True

        if not existing_admin.is_superuser:
            existing_admin.is_superuser = True
            updated = True

        if existing_admin.role != UserRole.ADMIN:
            existing_admin.role = UserRole.ADMIN
            updated = True

        if updated:
            db.commit()
            db.refresh(existing_admin)
            logger.info("Administrator credentials and privileges successfully synchronized.")
        else:
            logger.info(f"Administrator account '{admin_email}' already exists and credentials are up to date.")

    # 2. Seed Default Organization / Tenant (Phase 6)
    try:
        from app.models.tenant import Tenant, TenantMembership
        default_tenant = db.execute(
            select(Tenant).where(Tenant.tenant_id == "default_tenant")
        ).scalars().first()
        if not default_tenant:
            logger.info("Seeding default organization tenant: 'default_tenant'")
            default_tenant = Tenant(
                tenant_id="default_tenant",
                name="Default Organization",
                slug="default",
                deployment_profile="SAAS",
                is_active=True,
                is_suspended=False,
                max_users=50,
                max_documents_per_month=10000,
                max_storage_bytes=53687091200,
                rate_limit_per_minute=120,
                data_retention_days=365,
                settings={"features": {"agent": True, "ap_matching": True, "webhooks": True}},
            )
            db.add(default_tenant)
            db.commit()
            db.refresh(default_tenant)
            logger.info("Default tenant seeded successfully.")

        # Ensure admin user has membership in default_tenant
        admin_membership = db.execute(
            select(TenantMembership).where(
                TenantMembership.tenant_id == "default_tenant",
                TenantMembership.user_id == (existing_admin.id if existing_admin else default_admin.id),
            )
        ).scalars().first()
        if not admin_membership:
            admin_membership = TenantMembership(
                tenant_id="default_tenant",
                user_id=(existing_admin.id if existing_admin else default_admin.id),
                tenant_role="TENANT_ADMIN",
                is_default=True,
                is_active=True,
            )
            db.add(admin_membership)
            db.commit()
            logger.info("Default administrator tenant membership verified.")
    except Exception as exc:
        logger.warning(f"Tenant seeding note: {exc}")

    # 3. Seed Default ML Models and Versions
    try:
        registry = ModelRegistryService()
        registry.ensure_default_models_registered(db)
        logger.info("Default ML model registry catalogs verified.")
    except Exception as exc:
        logger.warning(f"Model registry seeding note: {exc}")

    # 3. Seed Default AP Approval Policies
    try:
        from app.models.workflow import APApprovalPolicy
        p1 = db.execute(
            select(APApprovalPolicy).where(APApprovalPolicy.policy_name == "Standard Tier 1 AP Policy")
        ).scalars().first()
        if not p1:
            default_p1 = APApprovalPolicy(
                policy_name="Standard Tier 1 AP Policy",
                description="Standard approval limits for routine purchases under 50,000 INR with single reviewer sign-off.",
                tenant_id="default_tenant",
                is_active=True,
                min_amount=0.00,
                max_amount=50000.00,
                max_price_variance_percentage=5.00,
                max_quantity_variance_percentage=0.00,
                allow_non_po=False,
                require_grn_for_goods=True,
                require_vendor_verification=True,
                required_approver_role=UserRole.REVIEWER,
                required_approvals_count=1,
                prevent_self_approval=True,
                escalation_timeout_hours=48,
                auto_escalate_role=UserRole.ADMIN,
            )
            db.add(default_p1)

        p2 = db.execute(
            select(APApprovalPolicy).where(APApprovalPolicy.policy_name == "High-Value Capital Expenditure Policy")
        ).scalars().first()
        if not p2:
            default_p2 = APApprovalPolicy(
                policy_name="High-Value Capital Expenditure Policy",
                description="High value approval limits for purchases exceeding 50,000 INR requiring dual approval and Admin sign-off.",
                tenant_id="default_tenant",
                is_active=True,
                min_amount=50000.01,
                max_amount=None,
                max_price_variance_percentage=0.00,
                max_quantity_variance_percentage=0.00,
                allow_non_po=False,
                require_grn_for_goods=True,
                require_vendor_verification=True,
                required_approver_role=UserRole.ADMIN,
                required_approvals_count=2,
                prevent_self_approval=True,
                escalation_timeout_hours=24,
                auto_escalate_role=UserRole.ADMIN,
            )
            db.add(default_p2)
        db.commit()
        logger.info("Default AP approval policies verified.")
    except Exception as exc:
        logger.warning(f"AP approval policy seeding notice: {exc}")


def apply_additive_migrations() -> None:
    """
    Applies additive, non-destructive schema migrations for existing tables.
    Guarantees backward compatibility without dropping or altering existing data.
    """
    additive_sqls = [
        # AP columns on invoice_details
        "ALTER TABLE invoice_details ADD COLUMN IF NOT EXISTS vendor_id integer REFERENCES vendors(id) ON DELETE SET NULL;",
        "ALTER TABLE invoice_details ADD COLUMN IF NOT EXISTS vendor_tax_id character varying(50);",
        "ALTER TABLE invoice_details ADD COLUMN IF NOT EXISTS po_reference character varying(100);",
        "ALTER TABLE invoice_details ADD COLUMN IF NOT EXISTS freight_amount numeric(14, 2) DEFAULT 0.00;",
        "ALTER TABLE invoice_details ADD COLUMN IF NOT EXISTS discount_amount numeric(14, 2) DEFAULT 0.00;",
        "ALTER TABLE invoice_details ADD COLUMN IF NOT EXISTS reconciliation_status character varying(50) DEFAULT 'PENDING_MATCH';",
        "ALTER TABLE invoice_details ADD COLUMN IF NOT EXISTS tenant_id character varying(64) DEFAULT 'default_tenant';",
        "CREATE INDEX IF NOT EXISTS ix_invoice_details_vendor_id ON invoice_details(vendor_id);",
        "CREATE INDEX IF NOT EXISTS ix_invoice_details_po_reference ON invoice_details(po_reference);",
        "CREATE INDEX IF NOT EXISTS ix_invoice_details_reconciliation_status ON invoice_details(reconciliation_status);",
        # AP columns on invoice_line_items
        "ALTER TABLE invoice_line_items ADD COLUMN IF NOT EXISTS item_code character varying(100);",
        "ALTER TABLE invoice_line_items ADD COLUMN IF NOT EXISTS discount_amount numeric(14, 2) DEFAULT 0.00;",
        "CREATE INDEX IF NOT EXISTS ix_invoice_line_items_item_code ON invoice_line_items(item_code);",
        # Phase 6: Tenancy columns on documents, audit_logs, review_queue
        "ALTER TABLE documents ADD COLUMN IF NOT EXISTS tenant_id character varying(64) DEFAULT 'default_tenant';",
        "CREATE INDEX IF NOT EXISTS ix_documents_tenant_id ON documents(tenant_id);",
        "ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS tenant_id character varying(64) DEFAULT 'default_tenant';",
        "CREATE INDEX IF NOT EXISTS ix_audit_logs_tenant_id ON audit_logs(tenant_id);",
        "ALTER TABLE review_queue ADD COLUMN IF NOT EXISTS tenant_id character varying(64) DEFAULT 'default_tenant';",
        "CREATE INDEX IF NOT EXISTS ix_review_queue_tenant_id ON review_queue(tenant_id);",
    ]
    with engine.begin() as conn:
        for stmt in additive_sqls:
            try:
                conn.execute(text(stmt))
            except Exception as exc:
                logger.warning(f"Additive migration notice for '{stmt}': {exc}")


def init_db() -> None:
    """
    Initializes database schema and baseline data.
    Safe for repeated execution on container startup.
    """
    try:
        logger.info("Verifying database connectivity...")
        wait_for_db()

        logger.info("Creating database tables if not present...")
        Base.metadata.create_all(bind=engine)
        logger.info("Database schema created or verified successfully.")

        logger.info("Applying additive non-destructive migrations...")
        apply_additive_migrations()
        logger.info("Additive migrations verified successfully.")

        db: Session = SessionLocal()
        try:
            seed_initial_data(db)
        finally:
            db.close()
        logger.info("Database initialization complete.")
    except Exception as exc:
        logger.error(f"Failed to initialize database: {exc}", exc_info=True)
        raise


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    init_db()
