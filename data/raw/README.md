# Raw Data Layer (`data/raw/`)

## Purpose
The `data/raw/` directory contains immutable, unprocessed source documents used for training, fine-tuning, and evaluating document intelligence models.

## Structure
```
data/raw/
├── invoices/     # Raw synthetic/benchmark invoice documents (.txt, .pdf)
├── contracts/    # Raw synthetic/benchmark legal contract agreements (.txt, .pdf)
├── forms/        # Raw synthetic/benchmark corporate & government forms (.txt, .pdf)
└── README.md     # Directory documentation and compliance policy
```

## Compliance & Governance Rules
1. **Immutability**: Files in `data/raw/` are treated as read-only source of truth. They must never be edited, normalized, or overwritten in place.
2. **Zero Private Data Policy**: Never commit private enterprise documents, confidential customer files, credentials, or actual PII to this repository. All documents must be synthetic, public domain, or legally approved benchmark data.
3. **DVC Versioning**: The contents of `data/raw/` are tracked and versioned using Data Version Control (DVC) via `data/raw.dvc`. The underlying data files are excluded from Git via `.gitignore`.
4. **Phase 7 Baseline Preservation**: The 360 synthetic documents generated during Phase 7 (`inv_*.txt`, `contract_*.txt`, `form_*.txt`) are preserved in this directory as the v1.0.0 benchmark baseline.
