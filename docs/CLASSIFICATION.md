# Phase 7: AI Document Classification Engine

## 1. Overview & Goal
The AI Document Classification Engine categorizes enterprise documents into three core business document classes:
1. **INVOICE**: Commercial invoices, service bills, purchase orders, freight bills, recurring subscription invoices.
2. **CONTRACT**: Master Services Agreements (MSA), Non-Disclosure Agreements (NDA), Service Level Agreements (SLA), Commercial Leases, Employment Agreements.
3. **FORM**: IRS Form W-9, Form I-9, Expense Reimbursement Claim Forms, Purchase Requisitions, Vendor Accreditation Forms, Incident Reports.

The classifier runs genuine machine learning inference based on OCR text produced in Phase 6, calculating class probabilities, evaluating calibrated model confidence against an enterprise threshold, and automatically flagging uncertain documents for human review.

---

## 2. Dataset Strategy & Class Distribution

### Dataset Origin & Privacy Compliance
To strictly prevent unauthorized exposure of private client records, the development and training dataset was generated with high-variety realistic enterprise document templates simulating standard legal language, commercial line items, tax certifications, and administrative structures.

- **Class Balance**: Perfectly balanced across classes.
- **Total Samples**: 360 documents.
  - **INVOICE**: 120 samples (33.3%)
  - **CONTRACT**: 120 samples (33.3%)
  - **FORM**: 120 samples (33.3%)

### Stratified Splitting Strategy
To prevent data leakage, a stratified split with a fixed random seed (`seed=42`) was conducted:
- **Training Set (70%)**: 252 samples (84 Invoices, 84 Contracts, 84 Forms)
- **Validation Set (15%)**: 54 samples (18 Invoices, 18 Contracts, 18 Forms)
- **Test Set (15%)**: 54 samples (18 Invoices, 18 Contracts, 18 Forms)

### Directory Organization
- Raw text files: `data/raw/invoices/`, `data/raw/contracts/`, `data/raw/forms/`
- Processed JSONL splits:
  - `data/processed/classification/train.jsonl`
  - `data/processed/classification/val.jsonl`
  - `data/processed/classification/test.jsonl`
  - `data/processed/classification/dataset_manifest.json`

---

## 3. Preprocessing Decisions
The preprocessing pipeline ([`ml/classification/preprocessing.py`](file:///d:/EnterpriseDocumentPlatform/enterprise-document-intelligence/ml/classification/preprocessing.py)):
1. **Whitespace & Control Character Normalization**: Translates `\r\n` and `\r` to clean linebreaks; removes unprintable ASCII control characters while preserving tabular whitespace.
2. **Token Integrity**: Strictly preserves currency signs (`$`, `€`, `£`, `¥`), numeric identifiers (e.g., `INV-2026-X`, `PO-9912`), dates (`2026-09-15`), percentages (`8.25%`), legal covenants, and form checkbox structures (`[X]`, `[ ]`).
3. **Length Bounding**: Limits raw input to 50,000 characters to defend against memory exhaustion attacks while ensuring comprehensive coverage for multi-page documents.
4. **Degenerate Input Guard**: Empty or whitespace-only inputs immediately trigger safe fallback routing to `REVIEW_REQUIRED` without crashing inference.

---

## 4. Model Architecture & Hyperparameters

### Model Details
- **Architecture**: Multinomial Logistic Regression trained on TF-IDF word/bi-gram n-gram features.
- **Model Name**: `document-classifier-tfidf-lr`
- **Model Version**: `v1.0.0`
- **Framework**: `scikit-learn` 1.7.2 + `joblib` 1.5.3.

### Hyperparameters
| Parameter | Value | Rationale |
| :--- | :--- | :--- |
| **N-gram Range** | `(1, 2)` | Captures both unigrams and contextual bigrams (e.g., "total amount", "governing law") |
| **Max Features** | `10,000` | Optimal capacity for enterprise vocabulary while maintaining low memory footprint |
| **Sublinear TF** | `True` | Applies logarithmic sublinear scaling $1 + \log(\text{tf})$ to prevent high-frequency term domination |
| **Regularization (C)** | `1.0` | Standard L2 penalty balancing generalization and margin optimization |
| **Solver** | `lbfgs` | Fast quasi-Newton optimization suited for multinomial objective |
| **Class Weight** | `balanced` | Guarantees equitable loss penalties across classes |
| **Random Seed** | `42` | Complete training reproducibility |

---

## 5. Evaluation Results

### Test Set Metrics (Independent Evaluation on 54 Test Documents)
- **Test Accuracy**: `100.00%`
- **Macro Precision**: `1.0000`
- **Macro Recall**: `1.0000`
- **Macro F1**: `1.0000`
- **Weighted F1**: `1.0000`
- **Average Inference Latency**: `0.613 ms` per document

### Per-Class Performance
| Class | Precision | Recall | F1-Score | Support |
| :--- | :---: | :---: | :---: | :---: |
| **INVOICE** | 1.0000 | 1.0000 | 1.0000 | 18 |
| **CONTRACT** | 1.0000 | 1.0000 | 1.0000 | 18 |
| **FORM** | 1.0000 | 1.0000 | 1.0000 | 18 |

### Confusion Matrix
```
Predicted ->   INVOICE  CONTRACT      FORM
Actual INVOICE  [   18         0         0]
Actual CONTRACT [    0        18         0]
Actual FORM     [    0         0        18]
```

---

## 6. Confidence Scoring & Low-Confidence Gating

Every prediction emits:
- `predicted_class`: `INVOICE`, `CONTRACT`, `FORM`, or `UNKNOWN`
- `confidence`: Maximum softmax probability $\max(P(y=c|x))$
- `probabilities`: Calibrated probability distribution across all three classes:
  ```json
  {
    "INVOICE": 0.9654,
    "CONTRACT": 0.0211,
    "FORM": 0.0135
  }
  ```
- **Enterprise Confidence Threshold**: Configured at `0.70` via `CLASSIFICATION_CONFIDENCE_THRESHOLD`.
- **Low-Confidence Routing**: If $\text{confidence} < 0.70$, the document status is automatically set to `CLASSIFICATION_REVIEW_REQUIRED` (and result status `REVIEW_REQUIRED`), preventing uncertain predictions from proceeding through automated processing.

---

## 7. REST API Endpoints

### 1. Trigger Classification
- **Endpoint**: `POST /api/documents/{id}/classify` (or `/api/v1/documents/{id}/classify`)
- **Authorization**: Required (`ADMIN`, `REVIEWER`, `AUDITOR`, or document uploader `EMPLOYEE`).
- **Prerequisites**: Document must have completed OCR.
- **Response**:
  ```json
  {
    "id": 1,
    "document_id": 4,
    "predicted_class": "INVOICE",
    "predicted_type": "invoice",
    "confidence": 0.9821,
    "probabilities": {
      "INVOICE": 0.9821,
      "CONTRACT": 0.0112,
      "FORM": 0.0067
    },
    "model_name": "document-classifier-tfidf-lr",
    "model_version": "v1.0.0",
    "status": "CLASSIFIED",
    "inference_time_ms": 0.54,
    "created_at": "2026-09-28T16:00:00Z"
  }
  ```

### 2. Retrieve Stored Classification
- **Endpoint**: `GET /api/documents/{id}/classification` (or `/api/v1/documents/{id}/classification`)
- **Authorization**: Required.
- **Response**: Returns stored `ClassificationResponse` with full probabilities and audit metadata.

---

## 8. How to Retrain the Classifier

To retrain the model with new data:
```powershell
# 1. (Optional) Generate or add new raw data
cd d:\EnterpriseDocumentPlatform\enterprise-document-intelligence
$env:PYTHONPATH="."
python ml/classification/generate_dataset.py

# 2. Run the training pipeline
python ml/classification/train.py

# 3. Evaluate on the independent test set
python ml/classification/evaluate.py
```
Trained artifacts will be saved to `models/registry/classifier/v1.0.0/` and copied to `models/registry/classifier/active/` for immediate production inference.

---

## 9. Known Limitations & Extensibility
1. **Visual/Spatial Tokens**: The current baseline utilizes OCR text representation. Multimodal features (bounding boxes, layout tokens) will be integrated in Phase 8 (Layout Analysis) to differentiate graphically distinct documents that share sparse vocabulary.
2. **Language Scope**: Optimized for English enterprise business documents. Multi-language tokenization can be introduced by enabling multilingual stopword dictionaries or fine-tuning XLM-RoBERTa / LayoutLMv3 in future MLOps retraining cycles.
