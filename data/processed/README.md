# Processed Data Layer (`data/processed/`)

## Purpose
The `data/processed/` directory contains final, validated, model-ready datasets partitioned into clean, leak-free splits for model training, validation, and testing.

## Structure
```
data/processed/
├── classification/
│   ├── train.jsonl               # Training split (70%)
│   ├── val.jsonl                 # Validation split (15%)
│   ├── test.jsonl                # Test holdout split (15%)
│   ├── dataset_manifest.json     # Split ratios, sample counts, schema & version metadata
│   ├── dataset_provenance.json   # Lineage, synthetic origin, license & limitations
│   └── validation_report.json    # Automated data quality audit findings
├── extraction/                   # Token-level annotation sets for field extraction
├── layout/                       # Spatial bounding-box coordinate datasets
└── README.md                     # Layer guidelines
```

## Governance & Quality Requirements
1. **Schema Compliance**: Every record in `.jsonl` files must conform to the defined schema:
   `{"id": str, "label": str, "text": str, "source": str, "sha256": str}`.
2. **Zero Split Leakage**: No sample ID or identical text hash may cross train, validation, and test split boundaries.
3. **Imbalance Constraints**: Class distribution must remain balanced ($\text{ratio} \le 1.25$ per split).
4. **Automated Pipeline Output**: Processed datasets are tracked as pipeline outputs in `dvc.yaml` and recorded in `dvc.lock`.
