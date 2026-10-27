# System Capabilities & Known Limitations

## 1. Overview

This document provides transparent documentation of known architectural, statistical, operational, and data-specific limitations of the **Enterprise Document Intelligence Platform**.

---

## 2. Machine Learning & Dataset Limitations

### Synthetic Training Data Scope
- **Training Baseline**: The current document classification baseline was trained on a synthetic dataset of 360 documents (120 invoices, 120 contracts, 120 forms) split 70% train, 15% validation, and 15% test.
- **Language**: English only (`en`). Multilingual contracts, foreign language invoices, and multi-script forms are not currently supported.
- **Visual Artifacts**: Synthetic documents lack authentic physical scanning artifacts such as heavy skew, paper folds, coffee stains, carbon copy degradation, and thermal receipt fading.
- **Handwriting**: Handwritten cursive notes, margin annotations, and freeform signatures are detected as layout blocks or PII regions, but accurate character-level transcription requires a dedicated handwriting/HTR model.

### Minimum Sample Thresholds for Retraining
- Retraining pre-flight checks enforce a minimum dataset size ($N \ge 30$ samples) with a minimum of 5 samples per class.
- Retraining jobs triggered with fewer samples will be rejected with `DATA_VALIDATION_FAILED` to prevent model collapse.

---

## 3. OCR & Layout Analysis Limitations

### Orientation & Resolution Dependencies
- Tesseract OCR operates reliably on scans of at least 150 DPI with less than 5 degrees of rotational skew.
- Inverted documents (180 degrees) or scans below 100 DPI will experience substantial OCR confidence degradation ($<0.70$), automatically triggering the `REVIEW_REQUIRED` workflow.

### Complex Multi-Column and Nested Tables
- While standard invoice line-item grids and two-column contracts are segmented accurately, deeply nested tables without visible borderlines or complex financial prospectuses may require human reviewer alignment.

---

## 4. Statistical Drift Monitoring

### Minimum Window Sample Size
- The Population Stability Index (PSI) and Kolmogorov-Smirnov (KS) distribution tests require a minimum reference sample ($N \ge 30$) and current inference window ($N \ge 20$) before computing statistical distance.
- Windows with fewer inference records report status `INSUFFICIENT_DATA`. The system intentionally refuses to report statistical drift conclusions when sample sizes are inadequate.

---

## 5. Architectural & Scalability Limitations

### Single-Host Concurrency
- In the current Docker Compose deployment:
  - Document processing is executed asynchronously in the backend process thread pool.
  - Model retraining enforces a singleton concurrency lock (`threading.Lock` + active database job status check). Concurrent retraining triggers are rejected with HTTP 409 Conflict.
- For high-throughput enterprise production (>100,000 documents/day), the architecture should be extended to:
  - Distributed task workers using Celery / Redis / RabbitMQ.
  - S3 / MinIO compatible object storage replacing local persistent volumes.
  - Kubernetes / Helm deployment with horizontal pod autoscaling.

---

## 6. Security & Governance Boundaries

### Strict Non-Auto-Deploy Policy
- Retrained model candidates are **never automatically deployed to production**, regardless of metric performance.
- An explicit administrative decision (`POST /api/v1/retraining/jobs/{id}/approve` or `reject`) is mandatory.

### Windows Docker Desktop Daemon Dependency
- On Windows development workstations, the Docker Desktop application must be running in the background for Docker daemon named pipe connections (`//./pipe/dockerDesktopLinuxEngine`). If Docker Desktop is stopped, `docker compose config` will validate the configuration, but container startup (`docker compose up`) requires starting Docker Desktop.
