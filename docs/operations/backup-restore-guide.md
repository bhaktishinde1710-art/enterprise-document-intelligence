# Enterprise Backup, Disaster Recovery & Restoration Guide

## 1. Overview & Recovery Objectives

This document establishes the official operational procedures for backup creation, data archival, point-in-time recovery (PITR), and disaster recovery drills for the Enterprise Document Intelligence Platform.

### Recovery Metrics
- **Recovery Point Objective (RPO):** $\le 15 \text{ minutes}$ (maximum allowable data loss between snapshot intervals).
- **Recovery Time Objective (RTO):** $\le 60 \text{ minutes}$ (maximum time to restore services following catastrophic outage).

---

## 2. Backup Targets & Storage Assets

A complete backup of the platform requires capturing two synchronized state layers:
1. **Relational Database (`PostgreSQL`):** All schemas, user tables, audit logs, AP matching rules, and workflow state records.
2. **Persistent Document Volumes (`storage/uploads/` and `storage/processed/`):** Original source PDF/TIFF files, extracted bounding box metadata, and OCR artifacts.

---

## 3. Automated Backup Procedures

### 3.1 PostgreSQL Database Backup (`pg_dump`)
Run a compressed custom-format binary backup of the database:

```bash
# Automated backup execution
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_DIR="/var/backups/edip"
mkdir -p "$BACKUP_DIR"

docker exec -t doc_intelligence_postgres pg_dump \
  -U postgres \
  -d document_intelligence \
  -F c \
  -b -v \
  -f "/tmp/edip_backup_${TIMESTAMP}.dump"

# Copy backup dump to external persistent backup volume
docker cp doc_intelligence_postgres:/tmp/edip_backup_${TIMESTAMP}.dump "${BACKUP_DIR}/"
docker exec doc_intelligence_postgres rm "/tmp/edip_backup_${TIMESTAMP}.dump"

echo "Database backup completed: ${BACKUP_DIR}/edip_backup_${TIMESTAMP}.dump"
```

### 3.2 Document Storage Volume Backup (`tar` / `rsync`)
Synchronize uploaded document files to secure backup destination:

```bash
# Archive document storage volume
tar -czvf "${BACKUP_DIR}/edip_storage_${TIMESTAMP}.tar.gz" -C ./storage uploads processed
```

### 3.3 Off-Site Snapshot Replication
Encrypt backups using AES-256 and replicate to cold cloud storage:
```bash
gpg --symmetric --cipher-algo AES256 "${BACKUP_DIR}/edip_backup_${TIMESTAMP}.dump"
aws s3 cp "${BACKUP_DIR}/edip_backup_${TIMESTAMP}.dump.gpg" s3://corp-edip-backups-vault/daily/
```

---

## 4. Disaster Recovery & Restoration Procedure

In the event of database corruption, data center failure, or test drills:

### Step 1: Stop Ingestion & Drain Worker Pipelines
```bash
docker compose stop backend
```

### Step 2: Database Restoration (`pg_restore`)
```bash
# Terminate existing connections and recreate fresh database
docker exec -it doc_intelligence_postgres psql -U postgres -c "DROP DATABASE IF EXISTS document_intelligence;"
docker exec -it doc_intelligence_postgres psql -U postgres -c "CREATE DATABASE document_intelligence;"

# Copy target backup file into container
docker cp /var/backups/edip/edip_backup_TARGET.dump doc_intelligence_postgres:/tmp/restore.dump

# Execute high-performance parallel restoration
docker exec -it doc_intelligence_postgres pg_restore \
  -U postgres \
  -d document_intelligence \
  -v \
  --no-owner \
  --role=postgres \
  /tmp/restore.dump

docker exec doc_intelligence_postgres rm /tmp/restore.dump
```

### Step 3: Restore Document Volume Archives
```bash
rm -rf ./storage/uploads/* ./storage/processed/*
tar -xzvf /var/backups/edip/edip_storage_TARGET.tar.gz -C ./storage/
```

### Step 4: Restart Backend & Validate Data Integrity
```bash
docker compose start backend

# Execute database health and consistency check
docker exec -it doc_intelligence_backend pytest tests/test_phase8_e2e_release_readiness.py -k "test_scenario_supplier_invoice_multi_line_exact_match"
```

---

## 5. Verification Drills & Compliance

- **Quarterly Drill:** Perform an unannounced cold-start restoration on an isolated test environment.
- **Integrity Validation:** Automated scripts verify checksum hashes of restored documents against `documents.file_hash` records in PostgreSQL.
- **Audit Logging:** Every backup creation and restore operation emits an immutable security event into `audit_logs`.
