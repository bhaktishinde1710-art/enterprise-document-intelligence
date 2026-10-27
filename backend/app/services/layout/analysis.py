import re
import time
from typing import Any, Dict, List, Optional, Tuple

from app.services.ocr.models import OCRDocumentResult, OCRPageResult, OCRTextElement
from app.services.layout.base import BaseLayoutAnalyzer
from app.services.layout.models import (
    DetectionType,
    DocumentLayoutResult,
    DocumentZoning,
    ElementType,
    KeyValuePair,
    LayoutElement,
    PageLayout,
    TableCell,
    TableRegion,
    TableRow,
)
from app.services.layout.preprocessing import (
    horizontal_overlap,
    merge_bboxes,
    normalize_bbox,
    vertical_overlap,
)

# Common enterprise table header tokens
TABLE_HEADER_KEYWORDS = {
    "item", "description", "qty", "quantity", "rate", "price", "unit price",
    "amount", "total", "tax", "gst", "vat", "s.no", "sr no", "sl no", "no.",
    "particulars", "fee", "cost", "hours", "units", "discount", "net amount",
}

# Common enterprise key-value labels
KNOWN_KEY_PATTERNS = [
    r"^invoice\s*(?:number|no|#)?\b",
    r"^inv\s*(?:no|#)\b",
    r"^invoice\s*date\b",
    r"^due\s*date\b",
    r"^issued\b",
    r"^issue\s*date\b",
    r"^payment\s*due\b",
    r"^payment\s*reference\b",
    r"^terms\b",
    r"^total\s*payable\b",
    r"^freight\b",
    r"^rounding\b",
    r"^order\s*(?:number|no|#|date)\b",
    r"^p\.?o\.?\s*(?:number|no|#)?\b",
    r"^bill\s*to\b",
    r"^ship\s*to\b",
    r"^payment\s*terms\b",
    r"^s?ubtotal\b",
    r"^total\s*(?:amount|due)?\b",
    r"^tax\s*(?:amount|rate)?\b",
    r"^gst\s*(?:no|number|amount)?\b",
    r"^vat\s*(?:no|number|amount)?\b",
    r"^vendor\s*(?:name|id)?\b",
    r"^client\s*(?:name|id)?\b",
    r"^agreement\s*date\b",
    r"^effective\s*date\b",
    r"^expiration\s*date\b",
    r"^governing\s*law\b",
    r"^jurisdiction\b",
    r"^party\s*[ab12]\b",
    r"^contract\s*(?:id|number|no|title)\b",
    r"^full\s*name\b",
    r"^employee\s*(?:name|id)\b",
    r"^date\s*of\s*birth\b",
    r"^dob\b",
    r"^contact\s*(?:number|no)?\b",
    r"^phone\s*(?:number|no)?\b",
    r"^email\s*(?:address)?\b",
    r"^address\b",
    r"^department\b",
    r"^designation\b",
    r"^signature\b",
    r"^date\b",
]


class SpatialLayoutAnalyzer(BaseLayoutAnalyzer):
    """
    High-performance, deterministic spatial-geometric layout analyzer.
    Analyzes OCR text elements and pixel bounding boxes to reconstruct:
    - Logical reading order (top-to-bottom, multi-column aware)
    - Structural elements (Headings, Paragraphs, Headers, Footers, List items)
    - Tabular regions (rows, columns, cells, headers)
    - Key-Value associations (horizontal, vertical, and inline proximity)
    - Document-specific structural zoning (Invoice, Contract, Form)
    """

    def __init__(self):
        self.approach_name = "spatial_geometric_heuristics"
        self.approach_version = "v1.0.0"

    def get_approach_name(self) -> str:
        return self.approach_name

    def get_approach_version(self) -> str:
        return self.approach_version

    def analyze_document(
        self,
        ocr_result: OCRDocumentResult,
        doc_type: Optional[str] = None,
    ) -> DocumentLayoutResult:
        """Processes entire OCR document extraction into a structured layout representation."""
        start_time = time.perf_counter()

        pages_layout: List[PageLayout] = []
        total_elements = 0
        total_tables = 0
        total_key_values = 0

        for page_ocr in ocr_result.pages:
            p_layout = self.analyze_page(
                page_elements=page_ocr.elements,
                page_width=page_ocr.width,
                page_height=page_ocr.height,
                page_number=page_ocr.page_number,
                doc_type=doc_type,
            )
            pages_layout.append(p_layout)
            total_elements += len(p_layout.elements)
            total_tables += len(p_layout.tables)
            total_key_values += len(p_layout.key_values)

        elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

        # Detect primary reading order strategy across pages
        reading_strategy = "top_to_bottom_multi_column" if any(
            p.elements and any(e.metadata.get("column", 1) > 1 for e in p.elements)
            for p in pages_layout
        ) else "top_to_bottom_single_column"

        # Construct high-level summary
        element_counts: Dict[str, int] = {}
        for p in pages_layout:
            for el in p.elements:
                element_counts[el.element_type] = element_counts.get(el.element_type, 0) + 1

        summary = {
            "total_elements": total_elements,
            "total_tables": total_tables,
            "total_key_values": total_key_values,
            "element_breakdown": element_counts,
            "document_type_hint": doc_type or "UNKNOWN",
            "reading_order_strategy": reading_strategy,
            "pages_processed": len(pages_layout),
        }

        return DocumentLayoutResult(
            document_id=ocr_result.document_id,
            status="LAYOUT_COMPLETED",
            page_count=len(pages_layout) if pages_layout else ocr_result.page_count,
            total_elements=total_elements,
            total_tables=total_tables,
            total_key_values=total_key_values,
            reading_order_strategy=reading_strategy,
            layout_approach=self.approach_name,
            processing_time_ms=elapsed_ms,
            pages=pages_layout,
            summary=summary,
        )

    def analyze_page(
        self,
        page_elements: List[OCRTextElement],
        page_width: int,
        page_height: int,
        page_number: int,
        doc_type: Optional[str] = None,
    ) -> PageLayout:
        """Analyzes spatial layout for a single page of OCR elements."""
        if not page_elements:
            return PageLayout(
                page_number=page_number,
                width=page_width,
                height=page_height,
                elements=[],
                reading_order_elements=[],
                tables=[],
                key_values=[],
                zoning=None,
            )

        # 1. Normalize and wrap initial elements
        raw_elements: List[LayoutElement] = []
        for idx, ocr_el in enumerate(page_elements):
            norm_box = normalize_bbox(ocr_el.bbox, page_width, page_height)
            elem = LayoutElement(
                id=f"elem_{page_number}_{idx + 1}",
                page_number=page_number,
                element_type=ElementType.TEXT_BLOCK.value,
                detection_type=DetectionType.DETECTED.value,
                text=ocr_el.text.strip(),
                confidence=round(ocr_el.confidence, 4),
                bbox=ocr_el.bbox,
                normalized_bbox=norm_box,
                reading_order=idx + 1,
                metadata={},
            )
            raw_elements.append(elem)

        # 2. Multi-column and reading order reconstruction
        ordered_elements, is_multi_col = self._reconstruct_reading_order(
            raw_elements, page_width, page_height
        )

        # 3. Semantic element classification (Headings, Paragraphs, Headers, Footers)
        classified_elements = self._classify_elements(ordered_elements, page_width, page_height)

        # 4. Table detection (spatial tabular heuristics)
        detected_tables = self._detect_tables(classified_elements, page_width, page_height, page_number)

        # 5. Key-Value relationship detection (spatial proximity)
        detected_kvs = self._detect_key_value_pairs(classified_elements, page_width, page_height, page_number)

        # 6. Document-specific structural zoning
        zoning = self._apply_document_zoning(classified_elements, detected_tables, detected_kvs, doc_type)

        return PageLayout(
            page_number=page_number,
            width=page_width,
            height=page_height,
            elements=classified_elements,
            reading_order_elements=ordered_elements,
            tables=detected_tables,
            key_values=detected_kvs,
            zoning=zoning,
        )

    # -------------------------------------------------------------------------
    # READING ORDER RECONSTRUCTION
    # -------------------------------------------------------------------------
    def _reconstruct_reading_order(
        self,
        elements: List[LayoutElement],
        page_width: int,
        page_height: int,
    ) -> Tuple[List[LayoutElement], bool]:
        """
        Reconstructs the logical reading order of elements.
        Detects multi-column vertical gutters when present; otherwise executes
        horizontal line clustering with top-to-bottom and left-to-right sorting.
        """
        if len(elements) <= 1:
            return elements, False

        pw = float(page_width) if page_width > 0 else 1000.0

        # Check for multi-column layout
        mid_x = pw / 2.0
        gutter_width = pw * 0.08
        gutter_left = mid_x - (gutter_width / 2.0)
        gutter_right = mid_x + (gutter_width / 2.0)

        col1_candidates = []
        col2_candidates = []
        spanning_candidates = []

        for el in elements:
            if el.bbox[2] < gutter_left:
                col1_candidates.append(el)
            elif el.bbox[0] > gutter_right:
                col2_candidates.append(el)
            else:
                spanning_candidates.append(el)

        # Multi-column if both sides have at least 3 elements and very few spanning elements
        is_multi_col = (
            len(col1_candidates) >= 3
            and len(col2_candidates) >= 3
            and len(spanning_candidates) <= 2
        )

        if is_multi_col:
            # Sort Col 1, then Col 2, placing spanning headers at the top
            top_spanning = [e for e in spanning_candidates if e.normalized_bbox.ny1 <= 0.20]
            bottom_spanning = [e for e in spanning_candidates if e.normalized_bbox.ny1 > 0.20]

            col1_sorted = self._sort_lines_top_down(col1_candidates)
            for e in col1_sorted:
                e.metadata["column"] = 1

            col2_sorted = self._sort_lines_top_down(col2_candidates)
            for e in col2_sorted:
                e.metadata["column"] = 2

            final_order = (
                self._sort_lines_top_down(top_spanning)
                + col1_sorted
                + col2_sorted
                + self._sort_lines_top_down(bottom_spanning)
            )
        else:
            final_order = self._sort_lines_top_down(elements)
            for e in final_order:
                e.metadata["column"] = 1

        # Reassign sequence numbers
        for idx, el in enumerate(final_order):
            el.reading_order = idx + 1

        return final_order, is_multi_col

    def _sort_lines_top_down(self, elements: List[LayoutElement]) -> List[LayoutElement]:
        """Groups elements into horizontal line bands, sorts lines top-down, and elements left-to-right."""
        if not elements:
            return []

        # Sort roughly by top Y first
        sorted_by_y = sorted(elements, key=lambda e: e.bbox[1])

        lines: List[List[LayoutElement]] = []
        for el in sorted_by_y:
            placed = False
            el_h = max(8.0, el.bbox[3] - el.bbox[1])

            for line in lines:
                # Compare with elements in this line
                ref = line[0]
                ref_h = max(8.0, ref.bbox[3] - ref.bbox[1])
                vert_ov = vertical_overlap(el.bbox, ref.bbox)
                min_h = min(el_h, ref_h)

                # If overlap exceeds 40% of height, they belong to the same reading line
                if vert_ov / min_h >= 0.40 or abs(el.normalized_bbox.center_y - ref.normalized_bbox.center_y) < 12.0:
                    line.append(el)
                    placed = True
                    break

            if not placed:
                lines.append([el])

        # Sort lines top-to-bottom by average Y center
        lines.sort(key=lambda line: sum(e.normalized_bbox.center_y for e in line) / len(line))

        # Sort elements within each line left-to-right by X1
        ordered: List[LayoutElement] = []
        for line in lines:
            line.sort(key=lambda e: e.bbox[0])
            ordered.extend(line)

        return ordered

    # -------------------------------------------------------------------------
    # ELEMENT CLASSIFICATION
    # -------------------------------------------------------------------------
    def _classify_elements(
        self,
        elements: List[LayoutElement],
        page_width: int,
        page_height: int,
    ) -> List[LayoutElement]:
        """Classifies text elements into functional layout types with DETECTED vs INFERRED distinction."""
        if not elements:
            return []

        # Calculate median element height for font-scale estimation
        heights = [e.bbox[3] - e.bbox[1] for e in elements if (e.bbox[3] - e.bbox[1]) > 5.0]
        median_height = sorted(heights)[len(heights) // 2] if heights else 14.0

        heading_keywords = [
            "invoice", "tax invoice", "bill", "contract", "agreement",
            "master services agreement", "non-disclosure agreement", "form",
            "employee onboarding form", "application form", "terms and conditions",
            "section", "article", "statement", "payment receipt", "statement of work",
            "purchase order", "scope of work",
        ]

        for el in elements:
            text = el.text.strip()
            text_lower = text.lower()
            h = el.bbox[3] - el.bbox[1]
            ny1 = el.normalized_bbox.ny1
            ny2 = el.normalized_bbox.ny2
            font_scale = round(h / median_height, 2)
            el.metadata["font_scale"] = font_scale

            # 1. Header (top edge of page, non-title)
            if ny2 <= 0.08 and len(text) < 50 and not any(kw in text_lower for kw in ["invoice", "contract", "agreement"]):
                el.element_type = ElementType.HEADER.value
                el.detection_type = DetectionType.INFERRED.value

            # 2. Footer (bottom edge of page, e.g. page numbers, confidential notes)
            elif ny1 >= 0.92 or (ny1 >= 0.88 and any(kw in text_lower for kw in ["page ", "confidential", "all rights reserved", "printed"])):
                el.element_type = ElementType.FOOTER.value
                el.detection_type = DetectionType.INFERRED.value

            # 3. Headings (prominent size, uppercase, or section title keywords)
            elif (
                (font_scale >= 1.25 and len(text) < 70)
                or any(kw == text_lower or text_lower.startswith(f"{kw} ") or text_lower.endswith(f" {kw}") for kw in heading_keywords)
                or (text.isupper() and len(text) > 4 and len(text) < 50 and font_scale >= 1.05)
            ):
                el.element_type = ElementType.HEADING.value
                el.detection_type = DetectionType.INFERRED.value

            # 4. List items (bullets, numbering)
            elif re.match(r"^(\d+[\.\)]|\([a-zA-Z\d]+\)|[\u2022\u2023\u25E6\-\*])\s+", text):
                el.element_type = ElementType.LIST_ITEM.value
                el.detection_type = DetectionType.INFERRED.value

            # 5. Paragraphs (prose sentences with terminal punctuation or longer text)
            elif len(text) > 40 and not text.endswith(":"):
                el.element_type = ElementType.PARAGRAPH.value
                el.detection_type = DetectionType.INFERRED.value

            # 6. Default Text Block
            else:
                el.element_type = ElementType.TEXT_BLOCK.value
                el.detection_type = DetectionType.DETECTED.value

        return elements

    # -------------------------------------------------------------------------
    # TABLE DETECTION (Spatial-Geometric Heuristics)
    # -------------------------------------------------------------------------
    def _detect_tables(
        self,
        elements: List[LayoutElement],
        page_width: int,
        page_height: int,
        page_number: int,
    ) -> List[TableRegion]:
        """
        Detects table regions by locating rows of horizontally aligned columns
        or explicit table header keyword rows followed by data rows.
        Guaranteed not to fabricate tables when evidence is lacking.
        """
        # Filter out obvious headers, footers
        body_elements = [
            e for e in elements
            if e.element_type not in (ElementType.HEADER.value, ElementType.FOOTER.value)
        ]
        if len(body_elements) < 4:
            return []

        # Group elements into lines
        lines: List[List[LayoutElement]] = []
        for el in sorted(body_elements, key=lambda e: e.bbox[1]):
            placed = False
            for line in lines:
                ref = line[0]
                if vertical_overlap(el.bbox, ref.bbox) / max(1.0, min(el.bbox[3] - el.bbox[1], ref.bbox[3] - ref.bbox[1])) >= 0.40:
                    line.append(el)
                    placed = True
                    break
            if not placed:
                lines.append([el])

        # Sort line contents left-to-right
        for line in lines:
            line.sort(key=lambda e: e.bbox[0])

        # Find candidate header rows containing known table keywords
        table_regions: List[TableRegion] = []
        used_line_indices = set()

        for line_idx, line in enumerate(lines):
            if line_idx in used_line_indices or len(line) < 2:
                continue

            # Check if this line looks like a table header
            matches_kw = sum(
                1 for el in line
                if any(kw in el.text.lower() for kw in TABLE_HEADER_KEYWORDS)
            )

            is_header_row = matches_kw >= 2 or (len(line) >= 3 and matches_kw >= 1)

            if is_header_row:
                # Gather subsequent rows that align with this header's columns
                header_line = line
                header_xs = [el.bbox[0] for el in header_line]
                table_lines = [header_line]
                used_line_indices.add(line_idx)

                for next_idx in range(line_idx + 1, len(lines)):
                    next_line = lines[next_idx]
                    if len(next_line) < 2:
                        break

                    # Check for summary totals / end of table keywords
                    line_text = " ".join(e.text.lower() for e in next_line)
                    if any(kw in line_text for kw in [
                        "subtotal", "sub total", "total due", "grand total", "total amount",
                        "shipping", "tax (", "payment details", "notes", "thank you"
                    ]):
                        break

                    # Check vertical gap
                    prev_y2 = max(e.bbox[3] for e in table_lines[-1])
                    curr_y1 = min(e.bbox[1] for e in next_line)
                    if (curr_y1 - prev_y2) > 45.0:
                        break

                    # Check column overlap/alignment with header or previous data row
                    matched_cols = 0
                    for el in next_line:
                        for ref_line in (header_line, table_lines[-1]):
                            aligned = False
                            for ref_el in ref_line:
                                h_ov = horizontal_overlap(el.bbox, ref_el.bbox)
                                c_dist = abs((el.bbox[0] + el.bbox[2]) / 2.0 - (ref_el.bbox[0] + ref_el.bbox[2]) / 2.0)
                                l_dist = abs(el.bbox[0] - ref_el.bbox[0])
                                r_dist = abs(el.bbox[2] - ref_el.bbox[2])
                                if h_ov > 0 or c_dist < 70.0 or l_dist < 70.0 or r_dist < 70.0:
                                    aligned = True
                                    break
                            if aligned:
                                matched_cols += 1
                                break

                    if matched_cols >= 2 or (len(next_line) == len(header_line) and matched_cols >= 1):
                        table_lines.append(next_line)
                        used_line_indices.add(next_idx)
                    else:
                        # Stop if row does not align with table columns
                        break

                if len(table_lines) >= 2:
                    # Construct TableRegion
                    t_region = self._build_table_region(
                        table_lines=table_lines,
                        page_width=page_width,
                        page_height=page_height,
                        page_number=page_number,
                        table_idx=len(table_regions) + 1,
                    )
                    table_regions.append(t_region)

        # Fallback: Look for cluster of 3+ consecutive lines with 3+ aligned columns if no header keywords found
        if not table_regions:
            candidate_block: List[List[LayoutElement]] = []
            for line_idx, line in enumerate(lines):
                if len(line) >= 3:
                    if not candidate_block:
                        candidate_block.append(line)
                    else:
                        prev_y2 = max(e.bbox[3] for e in candidate_block[-1])
                        curr_y1 = min(e.bbox[1] for e in line)
                        if (curr_y1 - prev_y2) <= 35.0:
                            candidate_block.append(line)
                        else:
                            if len(candidate_block) >= 3:
                                t_region = self._build_table_region(
                                    table_lines=candidate_block,
                                    page_width=page_width,
                                    page_height=page_height,
                                    page_number=page_number,
                                    table_idx=len(table_regions) + 1,
                                )
                                table_regions.append(t_region)
                            candidate_block = [line]
                else:
                    if len(candidate_block) >= 3:
                        t_region = self._build_table_region(
                            table_lines=candidate_block,
                            page_width=page_width,
                            page_height=page_height,
                            page_number=page_number,
                            table_idx=len(table_regions) + 1,
                        )
                        table_regions.append(t_region)
                    candidate_block = []

            if len(candidate_block) >= 3:
                t_region = self._build_table_region(
                    table_lines=candidate_block,
                    page_width=page_width,
                    page_height=page_height,
                    page_number=page_number,
                    table_idx=len(table_regions) + 1,
                )
                table_regions.append(t_region)

        return table_regions

    def _build_table_region(
        self,
        table_lines: List[List[LayoutElement]],
        page_width: int,
        page_height: int,
        page_number: int,
        table_idx: int,
    ) -> TableRegion:
        """Assembles rows, columns, headers, and bounding box for a detected table region."""
        all_boxes = [e.bbox for line in table_lines for e in line]
        t_bbox = merge_bboxes(all_boxes)
        norm_t_box = normalize_bbox(t_bbox, page_width, page_height)

        max_cols_row = max(table_lines, key=len)
        num_cols = len(max_cols_row)
        col_refs = sorted(max_cols_row, key=lambda e: e.bbox[0])

        header_line = table_lines[0]
        # Check if first line actually contains table header keywords or is a data row
        matches_kw = sum(
            1 for el in header_line
            if any(kw in el.text.lower() for kw in TABLE_HEADER_KEYWORDS)
        )
        has_header_row = matches_kw >= 2 or (len(header_line) >= 3 and matches_kw >= 1)

        headers = [""] * num_cols
        if has_header_row:
            for h_el in header_line:
                best_col = None
                best_score = float("inf")
                for c_idx, ref_el in enumerate(col_refs):
                    dist = abs((h_el.bbox[0] + h_el.bbox[2]) / 2.0 - (ref_el.bbox[0] + ref_el.bbox[2]) / 2.0)
                    if dist < best_score:
                        best_score = dist
                        best_col = c_idx
                if best_col is not None and best_score < 120.0:
                    headers[best_col] = h_el.text.strip()

            if not headers[0] and num_cols >= 2:
                headers[0] = "Description"

            for i in range(num_cols):
                if not headers[i]:
                    headers[i] = f"Column_{i+1}"
        else:
            headers = [f"Column_{i+1}" for i in range(num_cols)]

        rows: List[TableRow] = []
        total_conf = 0.0
        cell_count = 0

        for r_idx, line in enumerate(table_lines):
            row_boxes = [e.bbox for e in line]
            r_bbox = merge_bboxes(row_boxes)
            cells: List[TableCell] = []

            for el in line:
                best_col = 0
                best_score = float("inf")
                for c_idx, ref_el in enumerate(col_refs):
                    dist = abs((el.bbox[0] + el.bbox[2]) / 2.0 - (ref_el.bbox[0] + ref_el.bbox[2]) / 2.0)
                    if dist < best_score:
                        best_score = dist
                        best_col = c_idx
                cells.append(
                    TableCell(
                        row_index=r_idx,
                        col_index=best_col,
                        text=el.text.strip(),
                        bbox=el.bbox,
                        confidence=el.confidence,
                    )
                )
                total_conf += el.confidence
                cell_count += 1

            cells.sort(key=lambda c: c.col_index)
            rows.append(TableRow(row_index=r_idx, cells=cells, bbox=r_bbox))

        avg_conf = round(total_conf / max(1, cell_count), 4)

        return TableRegion(
            id=f"table_{page_number}_{table_idx}",
            page_number=page_number,
            bbox=t_bbox,
            normalized_bbox=norm_t_box,
            rows_count=len(rows),
            cols_count=num_cols,
            headers=headers,
            rows=rows,
            confidence=avg_conf,
            detection_type=DetectionType.INFERRED.value,
        )

    # -------------------------------------------------------------------------
    # KEY-VALUE DETECTION (Spatial Proximity)
    # -------------------------------------------------------------------------
    def _detect_key_value_pairs(
        self,
        elements: List[LayoutElement],
        page_width: int,
        page_height: int,
        page_number: int,
    ) -> List[KeyValuePair]:
        """
        Detects key-value relationships by identifying label tokens and resolving
        their corresponding values via horizontal or vertical spatial proximity.
        """
        pairs: List[KeyValuePair] = []
        assigned_val_ids = set()
        pw = float(page_width) if page_width > 0 else 1000.0

        for el in elements:
            text = el.text.strip()
            is_key = False
            label_text = text
            inline_val_text = None

            # Case A: Explicit colon inside element (e.g. "Invoice Number: INV-001" or "Date:")
            if ":" in text:
                parts = text.split(":", 1)
                prefix = parts[0].strip()
                suffix = parts[1].strip()

                if len(prefix) > 0 and len(prefix) < 40:
                    if len(suffix) > 0:
                        # Inline key-value pair!
                        k_box = [el.bbox[0], el.bbox[1], el.bbox[0] + (el.bbox[2] - el.bbox[0]) * 0.45, el.bbox[3]]
                        v_box = [el.bbox[0] + (el.bbox[2] - el.bbox[0]) * 0.50, el.bbox[1], el.bbox[2], el.bbox[3]]
                        pairs.append(
                            KeyValuePair(
                                id=f"kv_{page_number}_{len(pairs) + 1}",
                                page_number=page_number,
                                key_text=prefix,
                                value_text=suffix,
                                key_bbox=k_box,
                                value_bbox=v_box,
                                combined_bbox=el.bbox,
                                confidence=el.confidence,
                                direction="INLINE",
                                detection_type=DetectionType.INFERRED.value,
                            )
                        )
                        continue
                    else:
                        is_key = True
                        label_text = prefix

            # Case B: Known regex label pattern
            if not is_key:
                for pat in KNOWN_KEY_PATTERNS:
                    if re.search(pat, text.lower()):
                        is_key = True
                        label_text = text
                        break

            if not is_key or el.id in assigned_val_ids:
                continue

            # Find matching value element spatially
            key_x1, key_y1, key_x2, key_y2 = el.bbox
            key_h = max(8.0, key_y2 - key_y1)

            # Option 1: Horizontal match to the right on the same line
            best_horiz: Optional[LayoutElement] = None
            min_h_gap = float("inf")

            for cand in elements:
                if cand.id == el.id or cand.id in assigned_val_ids:
                    continue
                c_clean = cand.text.strip().lower()
                # Skip candidates that are themselves known keys, block labels, or address headers
                if cand.text.strip().upper() in ("BILL TO", "SHIP TO", "TERMS", "CUSTOMER", "INVOICE", "TOTAL", "REMITTANCE DETAILS", "ITEMIZED SUPPLY DETAILS"):
                    continue
                if any(re.search(pat, c_clean) for pat in KNOWN_KEY_PATTERNS):
                    continue
                if ":" in cand.text and len(cand.text.split(":", 1)[0].strip()) < 30 and not cand.text.startswith("http"):
                    continue
                c_x1, c_y1, c_x2, c_y2 = cand.bbox

                # Must be to the right
                if c_x1 >= key_x2 - 5.0 and (c_x1 - key_x2) < pw * 0.45:
                    # Must overlap vertically or have similar center
                    vert_ov = vertical_overlap(el.bbox, cand.bbox)
                    same_line = (vert_ov / min(key_h, max(8.0, c_y2 - c_y1))) >= 0.35 or abs(
                        el.normalized_bbox.center_y - cand.normalized_bbox.center_y
                    ) < 14.0

                    if same_line:
                        gap = c_x1 - key_x2
                        if gap < min_h_gap:
                            min_h_gap = gap
                            best_horiz = cand

            if best_horiz is not None:
                assigned_val_ids.add(best_horiz.id)
                comb = merge_bboxes([el.bbox, best_horiz.bbox])
                avg_c = round((el.confidence + best_horiz.confidence) / 2.0, 4)
                pairs.append(
                    KeyValuePair(
                        id=f"kv_{page_number}_{len(pairs) + 1}",
                        page_number=page_number,
                        key_text=label_text,
                        value_text=best_horiz.text,
                        key_bbox=el.bbox,
                        value_bbox=best_horiz.bbox,
                        combined_bbox=comb,
                        confidence=avg_c,
                        direction="HORIZONTAL",
                        detection_type=DetectionType.INFERRED.value,
                    )
                )
                continue

            # Option 2: Vertical match directly underneath
            best_vert: Optional[LayoutElement] = None
            min_v_gap = float("inf")

            for cand in elements:
                if cand.id == el.id or cand.id in assigned_val_ids:
                    continue
                c_clean = cand.text.strip().lower()
                # Skip candidates that are themselves known key labels
                if cand.text.strip().upper() in ("BILL TO", "SHIP TO", "TERMS", "CUSTOMER", "INVOICE", "TOTAL", "REMITTANCE DETAILS", "ITEMIZED SUPPLY DETAILS"):
                    continue
                if any(re.search(pat, c_clean) for pat in KNOWN_KEY_PATTERNS) and (cand.bbox[3] - cand.bbox[1]) < 30.0:
                    continue
                c_x1, c_y1, c_x2, c_y2 = cand.bbox

                # Must be underneath within reasonable vertical spacing
                if c_y1 >= key_y2 - 3.0 and (c_y1 - key_y2) < max(45.0, key_h * 3.0):
                    # Must overlap horizontally
                    horiz_ov = horizontal_overlap(el.bbox, cand.bbox)
                    align_x = horiz_ov > 0.25 * min(el.bbox[2] - el.bbox[0], c_x2 - c_x1) or abs(c_x1 - key_x1) < 45.0
                    if align_x:
                        gap = c_y1 - key_y2
                        if gap < min_v_gap:
                            min_v_gap = gap
                            best_vert = cand

            if best_vert is not None:
                assigned_val_ids.add(best_vert.id)
                comb = merge_bboxes([el.bbox, best_vert.bbox])
                avg_c = round((el.confidence + best_vert.confidence) / 2.0, 4)
                pairs.append(
                    KeyValuePair(
                        id=f"kv_{page_number}_{len(pairs) + 1}",
                        page_number=page_number,
                        key_text=label_text,
                        value_text=best_vert.text,
                        key_bbox=el.bbox,
                        value_bbox=best_vert.bbox,
                        combined_bbox=comb,
                        confidence=avg_c,
                        direction="VERTICAL",
                        detection_type=DetectionType.INFERRED.value,
                    )
                )

        return pairs

    # -------------------------------------------------------------------------
    # DOCUMENT STRUCTURAL ZONING
    # -------------------------------------------------------------------------
    def _apply_document_zoning(
        self,
        elements: List[LayoutElement],
        tables: List[TableRegion],
        key_values: List[KeyValuePair],
        doc_type: Optional[str] = None,
    ) -> Optional[DocumentZoning]:
        """Partitions document page into functional zones according to document classification."""
        clean_type = (doc_type or "").upper()
        zones: Dict[str, List[str]] = {}

        if "INVOICE" in clean_type:
            desc = "Invoice layout partitioning: Header, Vendor, Metadata, Line Items, and Totals zones."
            zones["header_zone"] = [e.id for e in elements if e.normalized_bbox.ny2 <= 0.18]
            zones["vendor_zone"] = [
                e.id for e in elements
                if e.normalized_bbox.nx2 <= 0.50 and 0.08 <= e.normalized_bbox.ny1 <= 0.35
            ]
            zones["metadata_zone"] = [
                e.id for e in elements
                if e.normalized_bbox.nx1 >= 0.45 and e.normalized_bbox.ny1 <= 0.35
            ]
            # Line items zone contains table elements or middle body
            table_elem_ids = []
            if tables:
                for t in tables:
                    for el in elements:
                        if horizontal_overlap(el.bbox, t.bbox) > 5 and vertical_overlap(el.bbox, t.bbox) > 5:
                            table_elem_ids.append(el.id)
            zones["line_items_zone"] = table_elem_ids or [
                e.id for e in elements if 0.30 <= e.normalized_bbox.ny1 <= 0.75
            ]
            zones["totals_zone"] = [
                e.id for e in elements
                if e.normalized_bbox.nx1 >= 0.35 and e.normalized_bbox.ny1 >= 0.68
            ]

        elif "CONTRACT" in clean_type:
            desc = "Contract layout partitioning: Title, Parties, Clauses, and Execution/Signatures zones."
            zones["title_zone"] = [e.id for e in elements if e.normalized_bbox.ny2 <= 0.18]
            zones["parties_zone"] = [
                e.id for e in elements if 0.12 <= e.normalized_bbox.ny1 <= 0.32
            ]
            zones["clauses_zone"] = [
                e.id for e in elements if 0.25 <= e.normalized_bbox.ny1 <= 0.82
            ]
            zones["signatures_zone"] = [
                e.id for e in elements if e.normalized_bbox.ny1 >= 0.78
            ]

        elif "FORM" in clean_type:
            desc = "Form layout partitioning: Header/Title, Form Fields, and Verification/Signatures zones."
            zones["form_header_zone"] = [e.id for e in elements if e.normalized_bbox.ny2 <= 0.18]
            zones["fields_zone"] = [
                e.id for e in elements if 0.15 <= e.normalized_bbox.ny1 <= 0.85
            ]
            zones["verification_zone"] = [
                e.id for e in elements if e.normalized_bbox.ny1 >= 0.80
            ]

        else:
            desc = "General layout partitioning: Top Header, Main Body, and Bottom Footer zones."
            zones["top_zone"] = [e.id for e in elements if e.normalized_bbox.ny2 <= 0.20]
            zones["body_zone"] = [
                e.id for e in elements if 0.20 < e.normalized_bbox.ny1 < 0.80
            ]
            zones["bottom_zone"] = [e.id for e in elements if e.normalized_bbox.ny1 >= 0.80]

        return DocumentZoning(
            document_type=clean_type or "GENERAL",
            zones=zones,
            description=desc,
        )


# Singleton instance
default_spatial_analyzer = SpatialLayoutAnalyzer()


def get_layout_analyzer() -> BaseLayoutAnalyzer:
    """Returns the singleton spatial layout analyzer instance."""
    return default_spatial_analyzer
