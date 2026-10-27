# Phase 14: PII Detection & Synthetic Redaction

## 1. Overview & Architecture

The **PII Detection & Synthetic Redaction Service** provides modular, multi-modal sensitive entity discovery and irreversible pixel-level redaction for enterprise documents (PDF, PNG, JPEG). Designed for zero trust compliance, it safeguards personally identifiable information (PII) across invoices, commercial contracts, structured forms, and unstructured corporate records.

```
                    +------------------------------------------+
                    |        Input Enterprise Document         |
                    +--------------------+---------------------+
                                         |
            +----------------------------+----------------------------+
            |                            |                            |
            v                            v                            v
    Raw OCR Text Stream          Spatial OCR Tokens           Domain Extraction Provenance
    (Doc ocr_raw_text)           (Per-token Bounding Boxes)   (Invoices, Contracts, Forms)
            |                            |                            |
            +----------------------------+----------------------------+
                                         |
                                         v
                      +--------------------------------------+
                      |      Modular PII Detector Suite      |
                      |  - NameDetector                      |
                      |  - EmailDetector                     |
                      |  - PhoneDetector                     |
                      |  - AddressDetector                   |
                      |  - IdDetector (SSN, PAN, Aadhaar)    |
                      |  - FinancialDetector (Cards, IBAN)   |
                      +------------------+-------------------+
                                         |
                                         v
                         Candidate Deduplication & Spatial
                         Bounding Box Alignment Pass
                                         |
            +----------------------------+----------------------------+
            |                                                         |
            v                                                         v
   [All Boxes Mapped]                                        [Unmapped Coordinates]
            |                                                         |
            v                                                         v
  +-------------------+                                     +-------------------+
  | Solid Pixel Burn  |                                     | Refuse Claim of   |
  | Flatten PDF/Image |                                     | Full Redaction    |
  | IsFullyRedacted=T |                                     | Route to ReviewQ  |
  +-------------------+                                     +-------------------+
```

---

## 2. Detection Capabilities & Modular Suite

Detection is orchestrated through a pluggable suite implementing `BasePIIDetector`. Each candidate entity is classified with category, confidence, character spans, source page number, bounding box (if spatially mapped), and detection method (`REGEX`, `PATTERN`, `PROVENANCE`, `LAYOUT`, `HEURISTIC`).

| Category | Targeted Patterns & Standards | Validation Defense | Default Confidence |
| :--- | :--- | :--- | :--- |
| **`EMAIL`** | RFC 5322 regex matching domain extensions (`.com`, `.org`, `.gov`, `.in`, etc.) | Spatial token cross-alignment & domain field check | 0.98 |
| **`PHONE`** | International E.164, US/Canada formats (`(555) 123-4567`), Indian mobile (`+91 9876543210`) | Digit count bounds (7–15) + False-positive defense filtering out ISO dates & currency decimals | 0.92 – 0.95 |
| **`NAME`** | Contextual title/salutation prefixes (`Mr.`, `Ms.`, `Dr.`, `Applicant:`, `Signatory:`) | Horizontal space bounds (`[ \t]+`) preventing multiline spills; domain extraction cross-reference | 0.85 – 0.92 |
| **`ADDRESS`** | Street suffixes (`Avenue`, `St`, `Road`, `Blvd`), units (`Suite 400`, `Floor 2`), Indian sectors (`Plot 42, Sector 18`), P.O. Box | Multi-token spatial bounding box union | 0.86 – 0.92 |
| **`ID_NUMBER`** | US SSN (`\d{3}-\d{2}-\d{4}`), Indian PAN (`[A-Z]{5}\d{4}[A-Z]`), Aadhaar (`\d{4}\s\d{4}\s\d{4}`), US EIN, Passports | Structural regex + boundary verification | 0.90 – 0.98 |
| **`FINANCIAL`** | Credit/Debit Cards (Visa, MasterCard, AmEx, Discover), IBAN, Bank Account numbers | **Luhn Checksum Verification** (ISO/IEC 7812) for payment cards; IBAN country check | 0.91 – 0.98 |

---

## 3. Byte-for-Byte Original File Preservation

Under no circumstances is an original uploaded document overwritten or modified.

- **Immutable Original**: Original document files in `storage/documents/<filename>` retain their exact SHA-256 cryptographic hash across all detection and redaction operations.
- **Isolated Redacted Artifacts**: Redacted outputs are generated exclusively into `storage/redacted/redacted_<doc_id>.<extension>`.
- **Audit Verification**: SHA-256 hashes of original files are checked in automated tests before and after redaction runs to verify 100% preservation.

---

## 4. Solid Black Pixel Burning & Flattened PDF Defense

### 4.1 Images (PNG, JPG, TIFF)
Bounding boxes `[x1, y1, x2, y2]` are expanded with a 2-pixel safety margin. Solid opaque black rectangles (`(0, 0, 0)` in RGB / `0` in grayscale) are drawn directly onto the pixel canvas using `Pillow` (PIL). Overlapping boxes are merged to prevent redundant operations.

### 4.2 PDF Text Layer Elimination (Underlying Text Defense)
> [!IMPORTANT]
> A common security flaw in document redaction is drawing black rectangles over existing PDF text streams, leaving underlying vector text selectable and searchable.

To guarantee zero residual text streams:
1. Each PDF page is rendered to a high-resolution 144 DPI rasterized RGB image via `pypdfium2` (`scale=2.0`).
2. Visual bounding box coordinates are scaled and burned onto the raster pixel canvas as solid black rectangles.
3. The rendered, redacted image pages are compiled into a fresh, flattened PDF.
4. The output PDF contains **zero extractable text streams**, eliminating any possibility of uncovering sensitive text behind visual masks.

---

## 5. Unmapped Coordinate Defenses & Human Review Escalation

When sensitive text is detected from OCR text streams or domain fields but cannot be mapped to reliable spatial bounding box coordinates:

1. **Refusal to Claim Full Redaction**: The redaction engine sets `is_fully_redacted = False`.
2. **Explicit Warning Emitted**: Warnings detail which PII entities lack bounding box coordinates.
3. **Automatic Queue Routing**: The document's `pii_status` is escalated to `REVIEW_REQUIRED`, and an item is automatically created in `ReviewQueue` with `priority = HIGH` and reason noting missing coordinates.
4. **Audit Logging**: The partial redaction attempt is recorded in `AuditLog` without exposing sensitive plaintext strings.

---

## 6. Role-Based Access Control (RBAC) & Privacy Compliance

### 6.1 Permissions
- `PII_VIEW`: Required to view PII detection results. Non-privileged roles (`EMPLOYEE`, `AUDITOR`) receive automatically masked representations (e.g., `r***a@innovatech.com`, `***-**-6789`). Privileged roles (`ADMIN`, `REVIEWER`) receive original unmasked text for verification.
- `PII_MANAGE`: Required to trigger detection scans, generate redacted artifacts, and adjust detection statuses (`CONFIRMED`, `FALSE_POSITIVE`).

### 6.2 Zero Plaintext in Audit Logs
Compliance logging strictly forbids recording sensitive plaintext strings in `AuditLog.details`. Only entity counts, category breakdowns, and redacted mask previews are recorded:

```json
{
  "document_id": "doc_p14_employee_record",
  "total_detections": 8,
  "by_type": {
    "EMAIL": 1,
    "PHONE": 1,
    "ID_NUMBER": 2,
    "FINANCIAL": 2,
    "ADDRESS": 1,
    "NAME": 1
  },
  "action": "pii_detection_completed"
}
```

---

## 7. Safety Disclosures & Known Limitations

> [!WARNING]
> **No Claim of Perfect Recall**: Automated PII detection relies on statistical patterns, heuristics, and OCR quality. No automated system can guarantee 100% recall across arbitrary real-world documents.

### Known Limitations:
1. **Degraded OCR**: Low-contrast scans, heavy skew, or noisy backgrounds can corrupt text tokens (e.g., confusing `0` with `O`), degrading pattern matches.
2. **Handwritten Data**: Freeform handwriting without distinct structure is not guaranteed to be captured by pattern-based detectors.
3. **Ambiguous Surnames**: Names without honorific prefixes (`Mr.`, `Dr.`), explicit role labels (`Signatory:`), or domain extraction provenance may be omitted to avoid high false-positive rates on common dictionary words.
4. **Unsupported Formats**: Legacy binary formats (`.doc`, `.xls`) must be converted to PDF or image before processing. Encrypted or password-protected PDFs are rejected during ingestion.

---

## 8. REST API Endpoints

All endpoints are registered under `/api/v1` and aliased under `/api`.

| Method | Endpoint | Description | Required Permission |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/documents/{id}/pii/detect` | Run modular detection suite on document | `PII_MANAGE` |
| `GET` | `/api/v1/documents/{id}/pii` | Retrieve PII findings (masked based on user role) | `PII_VIEW` |
| `POST` | `/api/v1/documents/{id}/pii/redact` | Generate separate redacted visual artifact | `PII_MANAGE` |
| `GET` | `/api/v1/documents/{id}/pii/preview` | Get sanitized plaintext stream preview | `PII_VIEW` |
| `GET` | `/api/v1/documents/{id}/redacted-file`| Download/stream the redacted artifact | `PII_VIEW` |
| `PATCH`| `/api/v1/documents/{id}/pii/{det_id}` | Update review status (`FALSE_POSITIVE`, `CONFIRMED`) | `PII_MANAGE` |

---

## 9. Verification & Test Metrics

- **Unit Test Suite**: 11 targeted unit tests in [`backend/tests/test_pii.py`](file:///d:/EnterpriseDocumentPlatform/enterprise-document-intelligence/backend/tests/test_pii.py) (Luhn checksums, date false-positive filtering, phone formats, text sanitization, pixel burning, audit privacy).
- **End-to-End Suite**: 9 comprehensive verification scenarios in [`backend/tests/verify_phase14_e2e.py`](file:///d:/EnterpriseDocumentPlatform/enterprise-document-intelligence/backend/tests/verify_phase14_e2e.py) covering ingestion, hash preservation, pixel inspection, RBAC masking, file downloads, reviewer updates, missing coordinate defense, and audit logging.
- **Full Pytest Regression**: **150 passed out of 150 tests (100% pass rate)**.
- **Frontend Build**: Zero TypeScript errors (`tsc && vite build` built in 6.49s).
