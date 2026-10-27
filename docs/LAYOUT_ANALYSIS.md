# Document Layout Analysis Engine (Phase 8)

## 1. Executive Summary

Phase 8 implements the **Document Layout Analysis Engine** for the Enterprise Document Intelligence Platform. Operating directly on the OCR text and bounding boxes produced in Phase 6, this service constructs a structured spatial representation of enterprise documents. It prepares the platform for deterministic field extraction (Invoices, Contracts, Forms) in later phases without modifying existing OCR or classification services.

The layout engine implements:
- **Zero Hallucination / Zero Fake Boxes**: Purely uses actual OCR tokens, confidences, and coordinates.
- **Clear Demarcation**: Explicit distinction between directly detected elements (`DETECTED`) and derived structural/semantic elements (`INFERRED`).
- **Deterministic Geometric Heuristics**: Lightweight, microsecond-latency spatial clustering tailored for Windows CPU enterprise environments without heavyweight GPU dependencies.

---

## 2. Architecture & Service Design

```
+-------------------------------------------------------------+
|                      OCR Document Result                    |
|      (text, bounding boxes [x1,y1,x2,y2], page dimensions)  |
+-------------------------------------------------------------+
                               |
                               v
+-------------------------------------------------------------+
|               Spatial Preprocessing & Normalization         |
|  - Bounding Box Normalization [0.0 - 1.0]                   |
|  - Page Quadrant Mapping (e.g. top-left, bottom-right)      |
|  - Spatial Overlap, IoU, and Center Calculations            |
+-------------------------------------------------------------+
                               |
                               v
+-------------------------------------------------------------+
|            Logical Reading Order Reconstruction             |
|  - Vertical Gutter Multi-Column Detection                   |
|  - Horizontal Line Band Clustering                          |
|  - Top-to-Bottom, Left-to-Right Sequence Sorting            |
+-------------------------------------------------------------+
                               |
                               v
+-------------------------------------------------------------+
|               Element Semantic Classification               |
|  - HEADING, PARAGRAPH, HEADER, FOOTER, LIST_ITEM            |
|  - Font-scale estimation relative to median line height     |
+-------------------------------------------------------------+
         |                                           |
         v                                           v
+-----------------------------+     +-------------------------------+
|   Table Detection Engine    |     |  Key-Value Association Engine |
| - Header keyword matching   |     | - Colon prefix/suffix split   |
| - Column alignment clusters |     | - Horizontal rightward match  |
| - Row, Column & Cell grids  |     | - Vertical downward match     |
+-----------------------------+     +-------------------------------+
                               |
                               v
+-------------------------------------------------------------+
|             Document-Specific Structural Zoning             |
|  - INVOICE: Header, Vendor, Metadata, Line Items, Totals    |
|  - CONTRACT: Title, Parties, Clauses, Signatures            |
|  - FORM: Form Header, Field Grid, Verification/Signature    |
+-------------------------------------------------------------+
                               |
                               v
+-------------------------------------------------------------+
|                     Persistence & Delivery                  |
|  - DB: document_layouts & document_layout_elements          |
|  - Disk: storage/processed/{document_id}_layout.json        |
|  - REST: POST/GET /api/documents/{id}/layout                |
|  - Frontend: Interactive Bounding Box Overlay & Inspect Tabs|
+-------------------------------------------------------------+
```

---

## 3. Spatial Preprocessing & Coordinate Systems

### 3.1 Bounding Box Normalization
OCR engines output bounding boxes in physical image pixel dimensions `[x1, y1, x2, y2]`. To allow resolution-independent rendering, responsive frontend visualization, and scale-invariant extraction:

$$\text{nx}_1 = \frac{x_1}{\text{width}}, \quad \text{ny}_1 = \frac{y_1}{\text{height}}$$
$$\text{nx}_2 = \frac{x_2}{\text{width}}, \quad \text{ny}_2 = \frac{y_2}{\text{height}}$$

All normalized coordinates are bounded strictly in $[0.0, 1.0]$.

### 3.2 Page Quadrant Mapping
Each bounding box is classified into a $3 \times 3$ page quadrant:
- **Vertical position**: `top` ($\text{ny}_2 \le 0.33$), `bottom` ($\text{ny}_1 \ge 0.67$), or `middle`.
- **Horizontal position**: `left` ($\text{nx}_2 \le 0.33$), `right` ($\text{nx}_1 \ge 0.67$), or `center`.
- Combined representation: e.g. `top-left`, `top-right`, `middle-center`, `bottom-right`.

---

## 4. Algorithmic Approaches

### 4.1 Logical Reading Order Reconstruction
Standard OCR token outputs do not guarantee correct reading order in documents containing multiple columns or irregular layouts. The engine applies a two-stage reconstruction:

1. **Multi-Column Detection**:
   - Analyzes whether a central vertical whitespace gutter divides page elements (between $35\%$ and $65\%$ of page width).
   - If both left and right sides contain $\ge 3$ elements and spanning elements are minimal ($\le 2$), the layout is segmented into Column 1 and Column 2.
   - Column 1 elements are sorted top-down before Column 2 elements.
2. **Single-Column Line Grouping**:
   - In standard single-column documents, elements are clustered into horizontal line bands based on vertical overlap:
     $$\frac{\text{Vertical Overlap}(A, B)}{\min(\text{height}_A, \text{height}_B)} \ge 0.40$$
   - Lines are sorted top-to-bottom by average vertical center $\bar{y}$.
   - Elements within each line are sorted left-to-right by $x_1$.
   - A deterministic `reading_order` sequence index ($1, 2, 3, \dots, N$) is assigned.

### 4.2 Element Classification (`DETECTED` vs `INFERRED`)
- **`DETECTED`**: The fundamental OCR tokens and bounding coordinates extracted directly by the optical engine.
- **`INFERRED`**: Functional semantic roles deduced via geometry and heuristics:
  - `HEADING`: Font scale $\ge 1.25\times$ median element height, uppercase styling, or keywords (`INVOICE`, `MASTER SERVICES AGREEMENT`, `EMPLOYEE ONBOARDING FORM`, etc.).
  - `HEADER`: Located at page top ($\text{ny}_2 \le 0.08$) containing metadata or letterhead.
  - `FOOTER`: Located at page bottom ($\text{ny}_1 \ge 0.90$) containing page counts or disclaimers.
  - `LIST_ITEM`: Numbered or bulleted prefix (`1.`, `2.`, `•`, `-`, `a)`).
  - `PARAGRAPH`: Multi-word prose sentences ($>40$ chars, terminating punctuation).
  - `TEXT_BLOCK`: Default unstructured text line.

### 4.3 Table Detection Engine
Tables are identified using spatial alignment patterns:
1. Candidate header lines are identified by scanning for known table keywords (`Item`, `Description`, `Qty`, `Rate`, `Amount`, `Price`, `Tax`, `Total`).
2. Subsequent lines below the header are evaluated for column alignment: elements must share horizontal coordinate projections with the header columns within a $40\text{px}$ threshold.
3. Fallback cluster detection: consecutive lines ($\ge 3$) with $\ge 3$ aligned columns form a tabular region even in the absence of explicit header keywords.
4. If fewer than 2 rows or 2 columns exist, table detection returns empty (preventing hallucination).
5. Output encapsulates table boundary, row count, column count, headers, and individual `TableCell(row_idx, col_idx, text, bbox)`.

### 4.4 Key-Value Association Engine
Associates label/key elements with their respective values:
- **Inline**: A single OCR token contains a key and value separated by a colon (e.g. `"Invoice Number: INV-2026-001"`).
- **Horizontal**: Standalone label matched with the closest text element positioned to the right on the same horizontal line ($x_{\text{val}} \ge x_{\text{key}}$, vertical overlap $\ge 35\%$, horizontal gap $< 45\%$ page width).
- **Vertical**: If no horizontal candidate is found, searches for a value directly underneath the label ($y_{\text{val}} \ge y_{\text{key}}$, horizontal overlap $\ge 25\%$, vertical gap $< 2.5\times \text{height}_{\text{key}}$).

### 4.5 Document Structural Zoning
Partitions document pages into functional zones based on document classification:
- **`INVOICE`**:
  - `header_zone`: Top $18\%$ branding.
  - `vendor_zone`: Top-left vendor address and identity.
  - `metadata_zone`: Top-right invoice number, date, payment terms.
  - `line_items_zone`: Middle region containing itemized charges table.
  - `totals_zone`: Bottom-right subtotal, tax, and total amount.
- **`CONTRACT`**:
  - `title_zone`: Top agreement title.
  - `parties_zone`: Preamble introducing contracting parties.
  - `clauses_zone`: Body numbered clauses and legal covenants.
  - `signatures_zone`: Execution section with signatory blocks and dates.
- **`FORM`**:
  - `form_header_zone`: Form title and instructions.
  - `fields_zone`: Core input fields and key-value pairs.
  - `verification_zone`: Bottom certification and signature.

---

## 5. Database Architecture

### `document_layouts`
| Column | Type | Description |
| :--- | :--- | :--- |
| `id` | Integer (PK) | Auto-increment primary key |
| `document_id` | Integer (FK) | Unique foreign key to `documents.id` (CASCADE) |
| `page_count` | Integer | Total pages analyzed |
| `total_elements` | Integer | Total layout elements extracted |
| `total_tables` | Integer | Count of detected tables |
| `total_key_values` | Integer | Count of detected key-value pairs |
| `reading_order_strategy` | String | e.g. `top_to_bottom_single_column` or `top_to_bottom_multi_column` |
| `layout_approach` | String | `spatial_geometric_heuristics` |
| `processing_time_ms` | Float | Analysis execution duration |
| `layout_data` | Text | Full JSON structured payload |
| `created_at` | DateTime | Timestamp of layout analysis |

### `document_layout_elements`
| Column | Type | Description |
| :--- | :--- | :--- |
| `id` | Integer (PK) | Auto-increment primary key |
| `document_id` | Integer (FK) | Foreign key to `documents.id` (CASCADE) |
| `page_number` | Integer | 1-indexed page number |
| `element_type` | String | `HEADING`, `PARAGRAPH`, `TABLE`, `KEY_VALUE`, etc. |
| `detection_type` | String | `DETECTED` vs `INFERRED` |
| `text` | Text | Extracted token text |
| `confidence` | Float | OCR confidence score |
| `bounding_box` | Text | JSON `[x1, y1, x2, y2]` in pixels |
| `normalized_coordinates` | Text | JSON `[nx1, ny1, nx2, ny2]` in $[0, 1]$ |
| `reading_order_index` | Integer | Logical reading sequence order |
| `relationships` | Text | JSON structural metadata (parent ID, font scale, column) |
| `created_at` | DateTime | Timestamp of creation |

---

## 6. REST API Specification

### 1. Execute Layout Analysis
`POST /api/documents/{id}/layout`
- **Authorization**: Required (`DOCUMENT_VIEW` permission; role-scoped for `EMPLOYEE`).
- **Prerequisites**: Document must have completed OCR. Returns `400 Bad Request` if OCR has not been executed.
- **Response**: `DocumentLayoutResponse` with page breakdowns, tables, key-values, and reading order.
- **Audit Event**: Emits `LAYOUT_ANALYZED` or `LAYOUT_FAILED`.

### 2. Retrieve Layout Analysis
`GET /api/documents/{id}/layout`
- **Authorization**: Required.
- **Response**: Stored structured layout results.
- **Audit Event**: Emits `LAYOUT_VIEWED`.

---

## 7. Verification Results

### Unit Test Suite
- **Location**: `backend/tests/test_layout.py`
- **Tests**: 13 / 13 passed in 0.40s.
- **Total Backend Tests**: 77 / 77 passed in 39.65s (0 failures).

### End-to-End Pipeline Verification
- **Location**: `backend/tests/verify_phase8_e2e.py`
- **Covered Scenarios**:
  1. Operator authentication & JWT issuance.
  2. Commercial Invoice OCR $\rightarrow$ Layout Analysis: Bounding box normalization, Table detection (Item, Description, Qty, Rate, Amount), Key-Value pairs (Invoice Number, Date, Total), and invoice zoning.
  3. Contract Agreement OCR $\rightarrow$ Layout Analysis: Headings, numbered clause elements, parties zone, and signature blocks.
  4. Onboarding Form OCR $\rightarrow$ Layout Analysis: Multi-field key-value associations and form zoning.
  5. Unprocessed Document Defense: Correctly rejected layout call prior to OCR ($400$ Bad Request).
  6. Database Persistence: Verified SQL queryability in `document_layouts` and `document_layout_elements`.
- **E2E Result**: $100\%$ passed.

---

## 8. Known Limitations & Future Roadmap

1. **OCR Token Granularity**: Layout analysis relies on PaddleOCR's text line segmenter. Merged text lines in low-DPI or cursive scans are resolved at the line level rather than word token level.
2. **Column Gutter Assumption**: Multi-column detection assumes vertical rectangular gutters. Complex newspaper-style text wraps around embedded images will be enhanced with multimodal vision-language models in later phases.
3. **Table Grid Alignment**: Designed for clean grid-style and line-item tables with aligned columns; borderless freeform tables with varying multi-line cell descriptions are captured as aligned rows.
