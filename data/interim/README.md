# Interim Data Layer (`data/interim/`)

## Purpose
The `data/interim/` directory houses intermediate representations generated during preprocessing transformations between the raw source documents and the final model-ready datasets.

## Structure
```
data/interim/
├── cleaned/    # Text-normalized documents (whitespace collapsed, control chars stripped)
├── ocr/        # Intermediate OCR token streams and bounding box polygons
└── README.md   # Layer guidelines
```

## Governance & Lifecycle Rules
1. **Regenerable Artifacts**: Any file in `data/interim/` can be deleted and deterministically recomputed from `data/raw/` via `python ml/preprocessing/preprocess.py`.
2. **Intermediate Validation**: Token normalization and encoding checks are performed at this layer before splitting into production sets.
3. **Storage Exclusion**: Interim files are excluded from Git version control. DVC or temporary cache may retain them during active pipeline execution.
