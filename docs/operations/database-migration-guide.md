# Database Migration & Schema Maintenance Guide

## 1. Overview

The Enterprise Document Intelligence Platform utilizes **SQLAlchemy** ORM paired with **Alembic** to manage structured, reproducible database schema migrations. Schema modifications are versioned, reversible, and designed to support zero-downtime rolling upgrades across both SaaS multi-tenant and private deployments.

---

## 2. Migration Architecture

Migrations reside in `backend/alembic/versions/` and track progressive changes across the database schema, including:
- Document storage and classification metadata (`documents`, `document_extractions`).
- Core AP entities (`vendors`, `purchase_orders`, `purchase_order_lines`, `goods_receipts`, `goods_receipt_lines`).
- Multi-way reconciliation data (`reconciliation_runs`, `reconciliation_findings`).
- Human review and approval workflow (`ap_workflow_cases`, `ap_workflow_events`, `approval_policies`).
- Transactional outbox and webhook dispatching (`workflow_outbox`).
- Idempotency records (`idempotency_keys`).
- Enterprise audit trail and telemetry (`audit_logs`).

---

## 3. Migration Workflow Commands

### Running Pending Migrations
To upgrade the database to the latest available schema head:

```bash
# In containerized environment
docker exec -it doc_intelligence_backend alembic upgrade head

# Or in local Python environment
cd enterprise-document-intelligence/backend
alembic upgrade head
```

### Checking Migration Status
To inspect the current revision of the target database:

```bash
docker exec -it doc_intelligence_backend alembic current
```

To display full revision history and verify branch convergence:

```bash
docker exec -it doc_intelligence_backend alembic history --verbose
```

### Generating a New Migration
When modifying model classes in `backend/app/models/`:

```bash
# Generate autodetected migration script
docker exec -it doc_intelligence_backend alembic revision --autogenerate -m "add_discrepancy_override_metadata"
```

> [!IMPORTANT]
> Always manually inspect the auto-generated migration file in `backend/alembic/versions/` before applying it. Verify that constraint names, non-nullable columns with defaults, and index definitions are correctly generated.

---

## 4. Rollback & Downgrade Procedures

To roll back the most recent migration:

```bash
docker exec -it doc_intelligence_backend alembic downgrade -1
```

To revert to a specific historical revision ID:

```bash
docker exec -it doc_intelligence_backend alembic downgrade <revision_id>
```

---

## 5. High-Availability & Zero-Downtime Migration Guidelines

To maintain uninterrupted service during migrations:
1. **Additive Changes First:** Add new columns as `nullable=True` or provide database-level defaults (`server_default`).
2. **Backfill in Batches:** Populate new columns across historical data in chunked background transactions rather than locking large tables.
3. **Dual Writing:** In Phase 1 of a breaking schema change, application code writes to both old and new schema structures.
4. **Deprecate & Drop:** Remove legacy columns only in a subsequent release after all application instances have transitioned.
5. **Lock Timeout Protection:** All migrations executed in production must specify lock timeouts:
   ```sql
   SET lock_timeout = '5s';
   ```
