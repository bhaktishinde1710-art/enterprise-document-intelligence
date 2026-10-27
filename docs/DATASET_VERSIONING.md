# Dataset Versioning & Governance Guide (DVC)

## 1. Executive Summary

This document defines the architecture, directory conventions, governance policies, and reproducible pipelines for dataset versioning on the Enterprise Document Intelligence Platform. Versioning and lineage tracking are managed through **Data Version Control (DVC v3.67.1)** integrated with Git.

---

## 2. Directory Architecture & Layer Conventions

The platform adopts a multi-tiered data directory layout separating source, intermediate, production, and holdout benchmark datasets:

```
data/
├── raw/                      # Immutable, unprocessed source documents
│   ├── invoices/             # Synthetic raw invoice text documents (.txt)
│   ├── contracts/            # Synthetic raw legal contract agreements (.txt)
│   ├── forms/                # Synthetic raw corporate/government forms (.txt)
│   └── README.md             # Immutability policy & data dictionary
├── interim/                  # Intermediate text normalizations and OCR streams
│   ├── cleaned/              # Whitespace-collapsed and character-normalized texts
│   ├── ocr/                  # Spatial token streams and bounding polygon outputs
│   └── README.md             # Layer guidelines
├── processed/                # Validated, model-ready partitioned datasets
│   ├── classification/       # Document classification datasets & metadata
│   │   ├── train.jsonl               # Training split (70%, 252 samples)
│   │   ├── val.jsonl                 # Validation split (15%, 54 samples)
│   │   ├── test.jsonl                # Holdout test split (15%, 54 samples)
│   │   ├── dataset_manifest.json     # Formal dataset schema & split metrics
│   │   ├── dataset_provenance.json   # Lineage, synthetic source & limitations
│   │   └── validation_report.json    # Automated data quality audit findings
│   ├── extraction/           # Token-level annotation sets for field extraction
│   ├── layout/               # Spatial layout datasets
│   └── README.md             # Governance & schema compliance rules
└── evaluation/               # Independent benchmark & robustness suites
    ├── benchmarks/           # Gold-standard ground truth benchmark datasets
    │   ├── gold_standard_benchmark.jsonl
    │   └── benchmark_manifest.json
    ├── out_of_distribution/  # Perturbed, noisy, and out-of-distribution samples
    │   └── noisy_samples.jsonl
    └── README.md             # Benchmark integrity & zero-leakage guidelines
```

---

## 3. Strict Data Governance & Security Policy

1. **Zero Private Data Guarantee**:
   - The platform strictly enforces a zero private enterprise data policy in code repositories.
   - All documents in `data/raw/`, `data/processed/`, and `data/evaluation/` are synthetically generated or derived from public templates.
   - Zero real-world Personally Identifiable Information (PII) is committed.
2. **Git vs. DVC Boundary**:
   - Raw documents (`data/raw/*`) and evaluation sets (`data/evaluation/*`) are tracked in DVC via `.dvc` tracking files (`data/raw.dvc`, `data/evaluation.dvc`).
   - Processed datasets and models are tracked through pipeline stages defined in `dvc.yaml` and locked in `dvc.lock`.
   - `.gitignore` explicitly prevents raw files, interim representations, and local remote cache (`storage/dvc_remote/`) from leaking into Git history.

---

## 4. Dataset Provenance & Baseline Preservation

### Phase 7 Baseline Dataset Preservation
The 360 synthetic documents originally generated in Phase 7 are preserved in `data/raw/` and form the baseline dataset `v1.0.0-synthetic-base`.

### Dataset Provenance Specification (`dataset_provenance.json`)
```json
{
  "dataset_name": "enterprise-document-classification",
  "version": "v1.0.0-synthetic-base",
  "source": "Synthetic Enterprise Document Generator (ml/classification/generate_dataset.py)",
  "license": "MIT License / Internal Synthetic Enterprise Benchmark",
  "is_production_data": false,
  "preprocessing_pipeline_version": "v1.2.0",
  "created_at": "2026-10-14T06:00:00Z",
  "author": "Enterprise Document Intelligence Platform Team",
  "known_limitations": "Synthetic template generator; lacks scanned OCR noise, handwriting, complex nested tables, and non-English scripts. Not approved as a production dataset."
}
```

> [!CAUTION]
> **Dataset Limitation Disclaimer**: The current dataset is synthetic and template-driven. It MUST NOT be claimed as a production or real customer dataset. It serves exclusively for pipeline testing, unit/integration verification, and baseline regression benchmarking.

---

## 5. Dataset Manifest & Schema Specification

Each processed dataset release includes a machine-readable manifest (`dataset_manifest.json`):

### Record Schema
Every line in `train.jsonl`, `val.jsonl`, `test.jsonl`, and benchmark datasets conforms to the following schema:
```json
{
  "id": "inv_001",
  "label": "INVOICE",
  "text": "Cleaned document text...",
  "source": "data/raw/invoices/inv_001.txt",
  "char_count": 1842,
  "word_count": 278,
  "sha256": "4a7b9c1d..."
}
```

### Partition & Split Distribution
| Split | Ratio | INVOICE | CONTRACT | FORM | Total Samples |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Train** | 70% | 84 | 84 | 84 | **252** |
| **Validation** | 15% | 18 | 18 | 18 | **54** |
| **Test** | 15% | 18 | 18 | 18 | **54** |
| **Total** | 100% | 120 | 120 | 120 | **360** |

### Stratified Splitting & Leakage Prevention
1. **Deterministic Random Seed**: `random_seed: 42` configured in `params.yaml`.
2. **Stable Sorting**: Document IDs are sorted prior to shuffling to guarantee identical partitions across operating systems and execution runs.
3. **Zero Content Overlap**: SHA-256 fingerprints are computed for each document's normalized text. The pipeline enforces:
   $$\text{Train} \cap \text{Val} = \emptyset, \quad \text{Train} \cap \text{Test} = \emptyset, \quad \text{Val} \cap \text{Test} = \emptyset$$

---

## 6. Automated Dataset Quality & Integrity Validator

The platform includes a dedicated quality auditor (`ml/preprocessing/validate_dataset.py`) executing automated data checks:

```mermaid
flowchart TD
    Raw[Raw Documents in data/raw/] --> Preprocess[Preprocess & Normalize Text]
    Preprocess --> Split[Stratified Split: 70/15/15]
    Split --> ValCheck{Automated Quality Validator}
    
    ValCheck -->|Check 1| EmptyCheck[Empty Dataset Check: Non-empty files, min 10 samples]
    ValCheck -->|Check 2| SchemaCheck[Schema Integrity Check: JSON parse, required fields]
    ValCheck -->|Check 3| LabelCheck[Label Validity Check: INVOICE, CONTRACT, FORM]
    ValCheck -->|Check 4| DupCheck[Deduplication Check: Zero duplicate IDs or hashes]
    ValCheck -->|Check 5| LeakCheck[Leakage Check: Zero cross-split hash collisions]
    ValCheck -->|Check 6| BalanceCheck[Class Balance Check: Ratio <= 1.25]
    
    EmptyCheck & SchemaCheck & LabelCheck & DupCheck & LeakCheck & BalanceCheck --> Report[Generate validation_report.json]
    Report --> Train[Proceed to Model Training]
```

---

## 7. DVC Pipeline Specification (`dvc.yaml`)

The reproducible pipeline links dataset preparation, automated validation, model training, and holdout evaluation:

```yaml
stages:
  preprocess:
    cmd: python ml/preprocessing/preprocess.py
    deps:
      - data/raw
      - ml/preprocessing/preprocess.py
    params:
      - base
      - data
      - preprocessing
    outs:
      - data/processed/classification/train.jsonl
      - data/processed/classification/val.jsonl
      - data/processed/classification/test.jsonl
      - data/processed/classification/dataset_manifest.json
      - data/processed/classification/dataset_provenance.json

  validate:
    cmd: python ml/preprocessing/validate_dataset.py
    deps:
      - data/processed/classification/train.jsonl
      - data/processed/classification/val.jsonl
      - data/processed/classification/test.jsonl
      - ml/preprocessing/validate_dataset.py
    params:
      - data
    outs:
      - data/processed/classification/validation_report.json

  train_classifier:
    cmd: python ml/training/train_classifier.py
    deps:
      - data/processed/classification/train.jsonl
      - data/processed/classification/val.jsonl
      - ml/training/train_classifier.py
    params:
      - classification
    outs:
      - models/registry/classifier/active
      - models/registry/classifier/v1.0.0/model.joblib
      - models/registry/classifier/v1.0.0/vectorizer.joblib
      - models/registry/classifier/v1.0.0/metadata.json
      - models/registry/classifier/v1.0.0/metrics.json

  evaluate:
    cmd: python ml/evaluation/evaluate_models.py
    deps:
      - models/registry/classifier/active
      - data/processed/classification/test.jsonl
      - ml/evaluation/evaluate_models.py
    outs:
      - models/registry/classifier/v1.0.0/test_evaluation.json
    metrics:
      - metrics/evaluation_metrics.json:
          cache: false
```

---

## 8. DVC Remote Storage Configuration

### Local Storage Remote (Default)
For developer workstations and self-contained environments, DVC is configured with a local file storage remote at `storage/dvc_remote`:

```ini
[core]
    remote = local_storage
['remote "local_storage"']
    url = ../storage/dvc_remote
```

### Production Cloud Remotes (S3, GCS, Azure)
In cloud environments, remotes can be configured without embedding hardcoded secrets:

```bash
# AWS S3 Remote
dvc remote add -d s3_remote s3://my-enterprise-dvc-bucket/datasets
# Credentials passed via standard AWS environment variables:
# AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_DEFAULT_REGION

# Google Cloud Storage Remote
dvc remote add -d gcs_remote gs://my-enterprise-dvc-bucket/datasets
# Credentials via GOOGLE_APPLICATION_CREDENTIALS

# Azure Blob Storage Remote
dvc remote add -d azure_remote azure://my-container/datasets
# Credentials via AZURE_STORAGE_CONNECTION_STRING
```

---

## 9. Developer Command Reference

| Action | Command | Description |
| :--- | :--- | :--- |
| **Reproduce Pipeline** | `dvc repro` | Re-executes modified stages and updates `dvc.lock` |
| **Check Pipeline Status** | `dvc status` | Checks if data, code, or parameters have changed |
| **Push Artifacts** | `dvc push` | Uploads tracked datasets and models to remote storage |
| **Pull Artifacts** | `dvc pull` | Downloads missing cached datasets from remote storage |
| **Checkout Version** | `dvc checkout` | Restores dataset files corresponding to the current `dvc.lock` |
| **Validate Dataset** | `python ml/preprocessing/validate_dataset.py` | Runs the standalone automated quality audit |
