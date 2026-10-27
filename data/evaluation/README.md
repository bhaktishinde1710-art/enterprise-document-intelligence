# Evaluation Data Layer (`data/evaluation/`)

## Purpose
The `data/evaluation/` directory holds immutable evaluation benchmarks and stress-test datasets used to assess model generalization, out-of-distribution robustness, and cross-architecture benchmarking.

## Structure
```
data/evaluation/
├── benchmarks/
│   ├── gold_standard_benchmark.jsonl  # Human-verified gold standard benchmark samples
│   ├── benchmark_manifest.json        # Benchmark metadata, class coverage, and baseline metrics
│   └── .gitkeep
├── out_of_distribution/
│   ├── noisy_samples.jsonl            # Synthetic noise, OCR degradation, and edge case test samples
│   └── .gitkeep
└── README.md                          # Layer guidelines
```

## Governance & Integrity Rules
1. **Never Used in Training**: Datasets in `data/evaluation/` are strictly withheld from training and hyperparameter tuning. They serve exclusively as unbiased evaluation suites.
2. **Version Tracking**: Tracked via DVC as an independent data artifact (`data/evaluation.dvc`).
3. **No Private Data**: All samples are synthetic or public domain benchmarks.
