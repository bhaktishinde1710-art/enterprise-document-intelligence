# Dataset Architecture, Provenance & Schema Documentation

## 1. Executive Summary

This document describes the structure, distribution, generation methodology, split strategy, and limitations of the datasets used for training, evaluating, and monitoring machine learning models in the **Enterprise Document Intelligence Platform**.

- **Dataset Identifier**: `v1.0.0-synthetic-base`
- **Total Corpus Size**: 360 synthetic documents
- **License**: MIT License (generated using synthetic data generators; no proprietary or private data)
- **Data Versioning**: DVC (Data Version Control) with manifest tracking in `data/processed/classification/dataset_manifest.json`.

---

## 2. Directory & Storage Convention

The repository adheres to standard data science directory conventions:

```
data/
├── raw/                                 # Raw synthetic text files
│   ├── invoices/                        # 120 raw invoice text files (inv_001.txt - inv_120.txt)
│   ├── contracts/                       # 120 raw contract text files (contract_001.txt - contract_120.txt)
│   └── forms/                           # 120 raw form text files (form_001.txt - form_120.txt)
├── interim/                             # Normalized tokens, OCR spatial representations, intermediate JSON
└── processed/
    └── classification/                  # Stratified train/val/test splits used for model training
        ├── dataset_manifest.json        # DVC & pipeline tracking manifest (hashes, counts, schema)
        ├── dataset_provenance.json      # Origin, generator version, generator seed, license metadata
        ├── validation_report.json       # Pre-flight quality checks report (leakage, duplicates, missing)
        ├── train.jsonl                  # Training split: 252 samples (70%)
        ├── val.jsonl                    # Validation split: 54 samples (15%)
        └── test.jsonl                   # Holdout test split: 54 samples (15%)
```

---

## 3. Dataset Distribution & Split Strategy

The corpus is balanced across 3 core document taxonomies:

| Document Category | Raw Count | Train (70%) | Validation (15%) | Test (15%) | Total Samples |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`INVOICE`** | 120 | 84 | 18 | 18 | 120 |
| **`CONTRACT`** | 120 | 84 | 18 | 18 | 120 |
| **`FORM`** | 120 | 84 | 18 | 18 | 120 |
| **Total** | **360** | **252** | **54** | **54** | **360** |

### Split & Leakage Prevention Strategy
1. **Stratification**: The split preserves exact class balance across all subsets (33.3% per class).
2. **Deterministic Seed**: Random split generated using fixed seed `42` for exact reproducibility.
3. **Zero Split Leakage**: SHA-256 hashes of all sample text are compared across `train`, `val`, and `test` splits. Automated tests verify zero document intersection across splits.

---

## 4. Record Schema Specification

Each record in `train.jsonl`, `val.jsonl`, and `test.jsonl` follows a strict JSON Lines schema:

```json
{
  "id": "inv_042",
  "label": "INVOICE",
  "text": "INVOICE #INV-2024-9042\nVendor: Acme Supplies Ltd\nDate: 2026-05-12\nDue Date: 2026-06-11\n...",
  "word_count": 248,
  "character_count": 1820,
  "language": "en",
  "metadata": {
    "source": "synthetic_generator_v1",
    "seed": 42,
    "license": "MIT"
  }
}
```

---

## 5. Provenance & Generation Methodology

- **Generator Tooling**: Python synthetic generator using Python `Faker`, templated business clauses, line items, and form layouts.
- **Privacy Assurance**: No private enterprise data, personal customer identities, live credit cards, or actual SSNs exist within this dataset. All names, addresses, and phone numbers are randomly synthesized using standard fake data pools.
- **Synthetic Disclaimer**: Evaluated on small synthetic dataset (360 samples, v1.0.0-synthetic-base). Lacks real-world scanned noise and handwriting.

---

## 6. Documented Limitations

1. **Language Scope**: English text only (`en`).
2. **Acoustic / Visual Artifacts**: Lacks real scanning artifacts, skewed scanning angles, paper creases, stamps, and watermarks.
3. **Domain Vocabulary**: Optimized for technology consulting, supply chain, NDAs, MSAs, and employment forms. Medical records or government tax filings outside standard W-4/KYC templates require additional domain datasets.
